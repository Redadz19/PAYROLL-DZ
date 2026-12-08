"""Monthly payroll periods, runs and immutable payslip snapshots."""
import calendar
import csv
import io
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.api.auth_dependencies import require_permissions
from app.api.payroll_routes import _build_engine_rules, _calculate_overtime_payment, _validate_cycle_config
from app.db.models import (
    AttendanceRecord, AuditLog, Employee, EmployeePayComponent, LeaveRequest, Organization, PayComponent, WorkCalendarException,
    PayrollPeriod, PayrollRuleSetRecord, PayrollRun, Payslip, PayslipLine,
    Permission, RolePermission, User, UserRole,
)
from app.db.session import get_db
from app.schemas.payroll import (
    PayrollPeriodCreate, PayrollPeriodRead, PayrollRunCreate, PayrollRunRead,
    PayslipRead,
)
from app.services.payroll_engine import PayrollInput, PayItem, calculate_payroll

router = APIRouter(prefix="/payroll", tags=["payroll-cycles"])

TOTAL_FIELDS = (
    "gross_earnings", "taxable_earnings", "social_security_base",
    "employee_social_contribution", "employer_social_contribution",
    "taxable_base", "income_tax_before_relief", "income_tax_relief",
    "income_tax", "other_employee_deductions", "employer_extra_charges",
    "net_payable", "total_employer_cost",
)


def _org_access(user: User, organization_id: int) -> None:
    if not user.is_superuser and user.organization_id != organization_id:
        raise HTTPException(status_code=403, detail="لا يمكنك الوصول إلى بيانات مؤسسة أخرى")


def _approval_access(user: User, db: Session) -> None:
    if user.is_superuser:
        return
    allowed = db.scalar(
        select(Permission.id)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(UserRole, UserRole.role_id == RolePermission.role_id)
        .where(UserRole.user_id == user.id, Permission.code == "payroll:approve")
        .limit(1)
    )
    if allowed is None:
        raise HTTPException(status_code=403, detail="اعتماد وإقفال الرواتب يتطلب صلاحية payroll:approve")


def _audit(db: Session, user: User, org_id: int, action: str, entity: str, entity_id: int, details: str) -> None:
    db.add(AuditLog(
        user_id=user.id, organization_id=org_id, action=action,
        entity_type=entity, entity_id=str(entity_id), details=details,
    ))


def _scheduled_days(start, end, rest_weekdays, holiday_dates=(), working_overrides=()):
    rest = set(rest_weekdays)
    holidays = set(holiday_dates)
    overrides = set(working_overrides)
    if any(not isinstance(day, int) or day < 0 or day > 6 for day in rest):
        raise ValueError("weekly_rest_days يجب أن يحتوي أرقام أيام الأسبوع من 0 إلى 6")
    return sum(1 for offset in range((end - start).days + 1)
               if ((start + timedelta(days=offset)).weekday() not in rest and (start + timedelta(days=offset)) not in holidays) or (start + timedelta(days=offset)) in overrides)


def _proration_factor(start, end, period_start, period_end, method, rest_weekdays, holiday_dates=(), working_overrides=()):
    overlap_start = max(start, period_start)
    overlap_end = min(end, period_end)
    if overlap_end < overlap_start:
        return Decimal("0")
    full_coverage = overlap_start == period_start and overlap_end == period_end
    if full_coverage:
        return Decimal("1")
    if method == "none":
        if not full_coverage:
            raise ValueError("يوجد عنصر أجر لا يغطي الشهر كاملاً؛ اختر طريقة تناسب زمني معتمدة في مجموعة القواعد")
        return Decimal("1")
    if method == "calendar_days":
        denominator = Decimal((period_end - period_start).days + 1)
        numerator = Decimal((overlap_end - overlap_start).days + 1)
    elif method == "fixed_30":
        numerator = Decimal((overlap_end - overlap_start).days + 1)
        denominator = Decimal("30")
    elif method == "scheduled_workdays":
        denominator = Decimal(_scheduled_days(period_start, period_end, rest_weekdays, holiday_dates, working_overrides))
        numerator = Decimal(_scheduled_days(overlap_start, overlap_end, rest_weekdays, holiday_dates, working_overrides))
    else:
        raise ValueError("proration_method يجب أن يكون none أو calendar_days أو fixed_30 أو scheduled_workdays")
    if denominator <= 0:
        raise ValueError("لا توجد أيام احتساب صالحة في فترة الراتب")
    return numerator / denominator




@router.post("/periods", response_model=PayrollPeriodRead, status_code=status.HTTP_201_CREATED)
def create_payroll_period(
    payload: PayrollPeriodCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    _org_access(current_user, payload.organization_id)
    if db.get(Organization, payload.organization_id) is None:
        raise HTTPException(status_code=404, detail="المؤسسة غير موجودة")
    start = datetime(payload.year, payload.month, 1).date()
    end = datetime(payload.year, payload.month, calendar.monthrange(payload.year, payload.month)[1]).date()
    period = PayrollPeriod(
        organization_id=payload.organization_id, year=payload.year, month=payload.month,
        period_start=start, period_end=end, status="open", created_by_user_id=current_user.id,
    )
    db.add(period)
    try:
        db.flush()
    except Exception as exc:
        db.rollback()
        if "UNIQUE" in str(exc).upper() or "unique" in str(exc).lower():
            raise HTTPException(status_code=409, detail="دورة هذا الشهر موجودة مسبقاً للمؤسسة") from exc
        raise
    _audit(db, current_user, payload.organization_id, "create", "payroll_period", period.id, f"إنشاء دورة أجور {payload.year}-{payload.month:02d}")
    db.commit()
    db.refresh(period)
    return period


@router.get("/periods", response_model=list[PayrollPeriodRead])
def list_payroll_periods(
    organization_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:read")),
):
    _org_access(current_user, organization_id)
    return db.scalars(
        select(PayrollPeriod).where(PayrollPeriod.organization_id == organization_id)
        .order_by(PayrollPeriod.year.desc(), PayrollPeriod.month.desc()).limit(120)
    ).all()


@router.post("/periods/{period_id}/runs", response_model=PayrollRunRead, status_code=status.HTTP_201_CREATED)
def create_payroll_run(
    period_id: int,
    payload: PayrollRunCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    period = db.get(PayrollPeriod, period_id)
    if period is None:
        raise HTTPException(status_code=404, detail="دورة الأجور غير موجودة")
    _org_access(current_user, period.organization_id)
    if period.status != "open":
        raise HTTPException(status_code=409, detail="لا يمكن إنشاء تشغيل لدورة مقفلة")
    rules = db.get(PayrollRuleSetRecord, payload.rule_set_id)
    if rules is None or rules.status != "validated":
        raise HTTPException(status_code=422, detail="يجب اختيار مجموعة قواعد أجور معتمدة")
    if rules.organization_id not in (None, period.organization_id):
        raise HTTPException(status_code=403, detail="مجموعة القواعد لا تخص مؤسسة الدورة")
    if rules.effective_from > period.period_start or (
        rules.effective_to is not None and rules.effective_to < period.period_end
    ):
        raise HTTPException(status_code=422, detail="مجموعة القواعد لا تغطي الشهر كاملاً")
    finalized_run = db.scalar(
        select(PayrollRun.id).where(
            PayrollRun.period_id == period.id,
            PayrollRun.status.in_({"approved", "closed"}),
        ).limit(1)
    )
    if finalized_run is not None:
        raise HTTPException(status_code=409, detail="توجد نسخة معتمدة للدورة؛ لا يمكن إنشاء تشغيل إضافي")
    sequence = (db.scalar(
        select(func.max(PayrollRun.sequence)).where(PayrollRun.period_id == period.id)
    ) or 0) + 1
    snapshot = {
        "rule_set_id": rules.id, "code": rules.code, "version": rules.version,
        "name_ar": rules.name_ar, "currency": rules.currency,
        "effective_from": rules.effective_from.isoformat(),
        "effective_to": rules.effective_to.isoformat() if rules.effective_to else None,
        "calculation_config": rules.calculation_config,
        "legal_sources": rules.legal_sources,
        "verification_note": rules.verification_note,
    }
    run = PayrollRun(
        period_id=period.id, rule_set_id=rules.id, sequence=sequence,
        status="draft", rule_snapshot=snapshot, totals_snapshot={},
        created_by_user_id=current_user.id,
    )
    db.add(run)
    db.flush()
    _audit(db, current_user, period.organization_id, "create", "payroll_run", run.id, f"إنشاء تشغيل مسودة رقم {sequence} للدورة {period.year}-{period.month:02d}")
    db.commit()
    db.refresh(run)
    return run


@router.get("/runs/{run_id}", response_model=PayrollRunRead)
def get_payroll_run(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:read")),
):
    run = db.get(PayrollRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="تشغيل الأجور غير موجود")
    period = db.get(PayrollPeriod, run.period_id)
    _org_access(current_user, period.organization_id)
    return run


@router.get("/periods/{period_id}/runs", response_model=list[PayrollRunRead])
def list_payroll_runs(
    period_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:read")),
):
    period = db.get(PayrollPeriod, period_id)
    if period is None:
        raise HTTPException(status_code=404, detail="دورة الأجور غير موجودة")
    _org_access(current_user, period.organization_id)
    return db.scalars(
        select(PayrollRun).where(PayrollRun.period_id == period.id)
        .order_by(PayrollRun.sequence.desc())
    ).all()


@router.post("/runs/{run_id}/calculate", response_model=PayrollRunRead)
def calculate_payroll_run(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    run = db.get(PayrollRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="تشغيل الأجور غير موجود")
    period = db.get(PayrollPeriod, run.period_id)
    _org_access(current_user, period.organization_id)
    if period.status != "open" or run.status not in {"draft", "calculated"}:
        raise HTTPException(status_code=409, detail="لا يمكن إعادة الحساب بعد اعتماد التشغيل أو إقفال الدورة")
    try:
        config = run.rule_snapshot["calculation_config"]
        _validate_cycle_config(config)
        engine_rules = _build_engine_rules(
            config, run.rule_snapshot["code"], run.rule_snapshot["version"],
            datetime.fromisoformat(run.rule_snapshot["effective_from"]).date(),
            datetime.fromisoformat(run.rule_snapshot["effective_to"]).date()
            if run.rule_snapshot.get("effective_to") else None,
        )
        employees = db.scalars(
            select(Employee).where(
                Employee.organization_id == period.organization_id,
                ((Employee.employment_status == "active") | (
                    Employee.employment_status.in_({"terminated", "retired"})
                    & Employee.employment_end_date.is_not(None)
                    & (Employee.employment_end_date >= period.period_start)
                )),
                (Employee.hire_date.is_(None)) | (Employee.hire_date <= period.period_end),
            ).order_by(Employee.employee_code)
        ).all()
        if not employees:
            raise ValueError("لا يوجد موظفون نشطون مستحقون للدورة")

        # Replace only the draft calculation's rows; the transaction rolls back as a unit on failure.
        old_slip_ids = select(Payslip.id).where(Payslip.payroll_run_id == run.id)
        db.execute(delete(PayslipLine).where(PayslipLine.payslip_id.in_(old_slip_ids)))
        db.execute(delete(Payslip).where(Payslip.payroll_run_id == run.id))

        totals = {field: Decimal("0.00") for field in TOTAL_FIELDS}
        config = run.rule_snapshot["calculation_config"]
        proration_method = config.get("proration_method", "none")
        rest_weekdays = config.get("weekly_rest_days", [])
        calendar_records = db.scalars(select(WorkCalendarException).where(
            WorkCalendarException.exception_date >= period.period_start,
            WorkCalendarException.exception_date <= period.period_end,
            (WorkCalendarException.organization_id == period.organization_id) |
            (WorkCalendarException.organization_id.is_(None)),
        ).order_by(WorkCalendarException.exception_date)).all()
        calendar_by_date = {}
        for calendar_record in calendar_records:
            # Organization-specific records override national defaults on the same date.
            if calendar_record.exception_date not in calendar_by_date or calendar_record.organization_id == period.organization_id:
                calendar_by_date[calendar_record.exception_date] = calendar_record
        holiday_dates = {
            day for day, record in calendar_by_date.items() if record.day_type == "holiday"
        }
        working_overrides = {
            day for day, record in calendar_by_date.items() if record.day_type == "working_day"
        }
        absence_code = config.get("absence_deduction_component_code")
        absence_divisor_method = config.get("absence_deduction_divisor", "calendar_days")
        if absence_code and not str(absence_code).strip():
            raise ValueError("رمز عنصر اقتطاع الغياب غير صالح")
        for employee in employees:
            assigned = db.execute(
                select(EmployeePayComponent, PayComponent)
                .join(PayComponent, PayComponent.id == EmployeePayComponent.pay_component_id)
                .where(
                    EmployeePayComponent.employee_id == employee.id,
                    EmployeePayComponent.effective_from <= period.period_end,
                    (EmployeePayComponent.effective_to.is_(None)) |
                    (EmployeePayComponent.effective_to >= period.period_start),
                ).order_by(EmployeePayComponent.id)
            ).all()
            if not assigned:
                raise ValueError(f"الموظف {employee.employee_code} لا يملك عناصر أجر مسندة")

            pay_items = []
            line_rows = []
            prorated_by_code = {}
            components_by_code = {}
            for assignment, component in assigned:
                overlap_start = max(assignment.effective_from, period.period_start, employee.hire_date or period.period_start)
                overlap_end = min(
                    assignment.effective_to or period.period_end,
                    period.period_end,
                    employee.employment_end_date or period.period_end,
                )
                factor = _proration_factor(
                    overlap_start, overlap_end, period.period_start, period.period_end,
                    proration_method, rest_weekdays, holiday_dates, working_overrides,
                )
                amount = (assignment.amount * factor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                if amount == 0:
                    continue
                pay_items.append(PayItem(
                    code=component.code, label=component.name_ar, amount=amount,
                    kind=component.kind, taxable_for_irg=component.taxable_for_irg,
                    subject_to_social_security=component.subject_to_social_security,
                ))
                line_rows.append((
                    component.code, component.name_ar, component.kind, amount,
                    component.taxable_for_irg, component.subject_to_social_security,
                ))
                prorated_by_code[component.code] = prorated_by_code.get(component.code, Decimal("0")) + amount
                components_by_code[component.code] = component

            attendance = db.scalars(select(AttendanceRecord).where(
                AttendanceRecord.employee_id == employee.id,
                AttendanceRecord.work_date >= period.period_start,
                AttendanceRecord.work_date <= period.period_end,
            ).order_by(AttendanceRecord.work_date)).all()
            overtime_item, overtime_details = _calculate_overtime_payment(config, attendance, prorated_by_code, components_by_code, employee.organization_id, db, absence_code)
            if overtime_item is not None:
                pay_items.append(overtime_item)
                line_rows.append((overtime_item.code, overtime_item.label, overtime_item.kind, overtime_item.amount, overtime_item.taxable_for_irg, overtime_item.subject_to_social_security))
            approved_leaves = db.scalars(select(LeaveRequest).where(
                LeaveRequest.employee_id == employee.id,
                LeaveRequest.status == "approved",
                LeaveRequest.start_date <= period.period_end,
                LeaveRequest.end_date >= period.period_start,
            ).order_by(LeaveRequest.start_date, LeaveRequest.id)).all()
            unpaid_leaves = [leave for leave in approved_leaves if not leave.is_paid]
            if any(leave.start_date < period.period_start or leave.end_date > period.period_end for leave in unpaid_leaves):
                raise ValueError("طلب رخصة غير مدفوعة يتجاوز حدود فترة الأجر؛ قسّم الطلب عند حد الفترة لتجنب احتساب الأيام مرتين")
            attendance_unpaid_days = sum(
                (record.absence_days for record in attendance if not record.is_paid_absence),
                Decimal("0"),
            )
            # Approved unpaid leave replaces overlapping manual unpaid-absence entries,
            # preventing the same dates from being deducted twice.
            covered_attendance_days = sum(
                (record.absence_days for record in attendance
                 if not record.is_paid_absence and any(
                     leave.start_date <= record.work_date <= leave.end_date
                     for leave in unpaid_leaves
                 )),
                Decimal("0"),
            )
            unpaid_leave_days = sum(
                (leave.requested_days for leave in unpaid_leaves),
                Decimal("0"),
            )
            unpaid_absence_days = attendance_unpaid_days - covered_attendance_days + unpaid_leave_days
            if unpaid_absence_days and not absence_code:
                raise ValueError("توجد أيام غياب غير مدفوعة لكن مجموعة القواعد لا تحدد عنصر اقتطاع الغياب")
            if unpaid_absence_days and absence_code:
                base_code = config.get("absence_deduction_basis_component_code")
                if absence_code in prorated_by_code:
                    raise ValueError("رمز عنصر اقتطاع الغياب يتعارض مع عنصر أجر مسند")
                if not base_code or base_code not in prorated_by_code:
                    raise ValueError(
                        f"لا يوجد عنصر أساس صالح لاقتطاع الغياب للموظف {employee.employee_code}"
                    )
                if absence_divisor_method == "calendar_days":
                    divisor = Decimal((period.period_end - period.period_start).days + 1)
                elif absence_divisor_method == "fixed_30":
                    divisor = Decimal("30")
                elif absence_divisor_method == "scheduled_workdays":
                    divisor = Decimal(_scheduled_days(period.period_start, period.period_end, rest_weekdays, holiday_dates, working_overrides))
                else:
                    raise ValueError("absence_deduction_divisor غير صالح")
                if divisor <= 0 or unpaid_absence_days > divisor:
                    raise ValueError(f"عدد أيام الغياب غير متوافق مع أساس الاقتطاع للموظف {employee.employee_code}")
                deduction_amount = (
                    prorated_by_code[base_code] * unpaid_absence_days / divisor
                ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                if deduction_amount:
                    deduction_label = config.get("absence_deduction_component_name", "اقتطاع الغياب غير المدفوع")
                    pay_items.append(PayItem(
                        code=absence_code, label=deduction_label, amount=deduction_amount,
                        kind="employee_deduction",
                    ))
                    line_rows.append((
                        absence_code, deduction_label, "employee_deduction",
                        deduction_amount, False, False,
                    ))

            if not pay_items:
                raise ValueError(f"لا توجد عناصر أجر مستحقة للموظف {employee.employee_code}")
            result = calculate_payroll(
                PayrollInput(employee_id=employee.id, period_start=period.period_start,
                             period_end=period.period_end, items=tuple(pay_items)),
                engine_rules,
            )
            result_snapshot = {
                field: str(getattr(result, field)) for field in TOTAL_FIELDS
            }
            for field in TOTAL_FIELDS:
                totals[field] += getattr(result, field)
            attendance_snapshot = [{
                "record_type": "attendance",
                "work_date": record.work_date.isoformat(),
                "status": record.status,
                "check_in_time": record.check_in_time.isoformat() if record.check_in_time else None,
                "check_out_time": record.check_out_time.isoformat() if record.check_out_time else None,
                "late_minutes": record.late_minutes,
                "early_leave_minutes": record.early_leave_minutes,
                "worked_hours": str(record.worked_hours),
                "overtime_hours": str(record.overtime_hours),
                "overtime_approved": record.overtime_approved,
                "overtime_approved_by_user_id": record.overtime_approved_by_user_id,
                "overtime_approved_at": record.overtime_approved_at.isoformat() if record.overtime_approved_at else None,
                "absence_days": str(record.absence_days),
                "is_paid_absence": record.is_paid_absence,
            } for record in attendance]
            if overtime_details is not None:
                attendance_snapshot.append({"record_type": "overtime_calculation", **overtime_details})
            attendance_snapshot.extend({
                "record_type": "approved_leave",
                "leave_request_id": leave.id,
                "leave_type": leave.leave_type,
                "start_date": leave.start_date.isoformat(),
                "end_date": leave.end_date.isoformat(),
                "requested_days": str(leave.requested_days),
                "is_paid": leave.is_paid,
                "reason": leave.reason,
            } for leave in approved_leaves)
            slip = Payslip(
                payroll_run_id=run.id, employee_id=employee.id,
                employee_code_snapshot=employee.employee_code,
                employee_name_snapshot=f"{employee.first_name_ar} {employee.last_name_ar}",
                period_start=period.period_start, period_end=period.period_end,
                currency=run.rule_snapshot["currency"],
                rules_code_snapshot=run.rule_snapshot["code"],
                rules_version_snapshot=run.rule_snapshot["version"],
                calculation_snapshot=run.rule_snapshot,
                attendance_snapshot=attendance_snapshot,
                calendar_snapshot=[{
                    "date": day.isoformat(), "day_type": record.day_type,
                    "name_ar": record.name_ar, "source_reference": record.source_reference,
                    "organization_id": record.organization_id,
                } for day, record in sorted(calendar_by_date.items())],
                totals_snapshot=result_snapshot,
            )
            db.add(slip)
            db.flush()
            for code, label, kind, amount, taxable, social in line_rows:
                db.add(PayslipLine(
                    payslip_id=slip.id,
                    component_code_snapshot=code,
                    component_name_snapshot=label,
                    kind_snapshot=kind,
                    amount_snapshot=amount,
                    taxable_for_irg_snapshot=taxable,
                    subject_to_social_security_snapshot=social,
                ))
        run.status = "calculated"
        run.calculated_at = datetime.now(timezone.utc)
        run.totals_snapshot = {key: str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)) for key, value in totals.items()}
        _audit(db, current_user, period.organization_id, "calculate", "payroll_run", run.id, f"حساب {len(employees)} كشف راتب مع حفظ نسخة القواعد والعناصر")
        db.commit()
    except (ValueError, KeyError, TypeError) as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=f"تعذر حساب دورة الأجور: {exc}") from exc
    db.refresh(run)
    return run


@router.get("/runs/{run_id}/payslips", response_model=list[PayslipRead])
def list_run_payslips(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:read")),
):
    run = db.get(PayrollRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="تشغيل الأجور غير موجود")
    period = db.get(PayrollPeriod, run.period_id)
    _org_access(current_user, period.organization_id)
    slips = db.scalars(select(Payslip).where(Payslip.payroll_run_id == run.id).order_by(Payslip.employee_code_snapshot)).all()
    return [{
        **{column: getattr(slip, column) for column in (
            "id", "payroll_run_id", "employee_id", "employee_code_snapshot",
            "employee_name_snapshot", "period_start", "period_end", "currency",
            "rules_code_snapshot", "rules_version_snapshot", "calculation_snapshot",
            "attendance_snapshot", "totals_snapshot",
        )},
        "lines": [{
            "component_code_snapshot": line.component_code_snapshot,
            "component_name_snapshot": line.component_name_snapshot,
            "kind_snapshot": line.kind_snapshot,
            "amount_snapshot": line.amount_snapshot,
            "taxable_for_irg_snapshot": line.taxable_for_irg_snapshot,
            "subject_to_social_security_snapshot": line.subject_to_social_security_snapshot,
        } for line in db.scalars(select(PayslipLine).where(PayslipLine.payslip_id == slip.id)).all()],
    } for slip in slips]


@router.get("/payslips/{payslip_id}", response_model=PayslipRead)
def get_payslip(
    payslip_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:read")),
):
    slip = db.get(Payslip, payslip_id)
    if slip is None:
        raise HTTPException(status_code=404, detail="كشف الراتب غير موجود")
    run = db.get(PayrollRun, slip.payroll_run_id)
    period = db.get(PayrollPeriod, run.period_id)
    _org_access(current_user, period.organization_id)
    lines = db.scalars(select(PayslipLine).where(PayslipLine.payslip_id == slip.id)).all()
    return {
        **{column: getattr(slip, column) for column in (
            "id", "payroll_run_id", "employee_id", "employee_code_snapshot",
            "employee_name_snapshot", "period_start", "period_end", "currency",
            "rules_code_snapshot", "rules_version_snapshot", "calculation_snapshot",
            "attendance_snapshot", "totals_snapshot",
        )},
        "lines": [{
            "component_code_snapshot": line.component_code_snapshot,
            "component_name_snapshot": line.component_name_snapshot,
            "kind_snapshot": line.kind_snapshot,
            "amount_snapshot": line.amount_snapshot,
            "taxable_for_irg_snapshot": line.taxable_for_irg_snapshot,
            "subject_to_social_security_snapshot": line.subject_to_social_security_snapshot,
        } for line in lines],
    }


@router.post("/runs/{run_id}/approve", response_model=PayrollRunRead)
def approve_payroll_run(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    run = db.get(PayrollRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="تشغيل الأجور غير موجود")
    period = db.get(PayrollPeriod, run.period_id)
    _org_access(current_user, period.organization_id)
    _approval_access(current_user, db)
    if period.status != "open" or run.status != "calculated":
        raise HTTPException(status_code=409, detail="يجب أن يكون التشغيل محسوباً والدورة مفتوحة قبل الاعتماد")
    run.status = "approved"
    run.approved_by_user_id = current_user.id
    run.approved_at = datetime.now(timezone.utc)
    _audit(db, current_user, period.organization_id, "approve", "payroll_run", run.id, "اعتماد تشغيل الأجور")
    db.commit()
    db.refresh(run)
    return run


@router.post("/runs/{run_id}/close", response_model=PayrollRunRead)
def close_payroll_run(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    run = db.get(PayrollRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="تشغيل الأجور غير موجود")
    period = db.get(PayrollPeriod, run.period_id)
    _org_access(current_user, period.organization_id)
    _approval_access(current_user, db)
    if period.status != "open" or run.status != "approved":
        raise HTTPException(status_code=409, detail="يجب اعتماد التشغيل قبل الإقفال")
    now = datetime.now(timezone.utc)
    # Freeze the selected final run and mark unused alternatives as superseded.
    alternatives = db.scalars(select(PayrollRun).where(
        PayrollRun.period_id == period.id, PayrollRun.id != run.id,
        PayrollRun.status.in_({"draft", "calculated"}),
    )).all()
    for alternative in alternatives:
        alternative.status = "superseded"
    run.status = "closed"
    run.closed_by_user_id = current_user.id
    run.closed_at = now
    period.status = "closed"
    period.closed_by_user_id = current_user.id
    period.closed_at = now
    _audit(db, current_user, period.organization_id, "close", "payroll_run", run.id, "إقفال نهائي لدورة الأجور؛ التعديل والحساب مجدداً ممنوعان")
    db.commit()
    db.refresh(run)
    return run


def _declaration_run_context(run_id: int, db: Session, current_user: User):
    run = db.get(PayrollRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="تشغيل الأجور غير موجود")
    period = db.get(PayrollPeriod, run.period_id)
    _org_access(current_user, period.organization_id)
    if run.status not in {"approved", "closed"}:
        raise HTTPException(status_code=409, detail="إعداد التصريحات متاح بعد اعتماد تشغيل الأجور")
    slips = db.scalars(
        select(Payslip).where(Payslip.payroll_run_id == run.id)
        .order_by(Payslip.employee_code_snapshot)
    ).all()
    if not slips:
        raise HTTPException(status_code=409, detail="لا توجد كشوف رواتب في التشغيل المعتمد")
    return run, period, slips


@router.get("/runs/{run_id}/declarations/social-security")
def get_social_security_declaration(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:read")),
):
    """Reconciliation worksheet; it is not a statutory CNAS filing form."""
    run, period, slips = _declaration_run_context(run_id, db, current_user)
    if run.rule_snapshot.get("calculation_config", {}).get("enable_social_security", True) is False:
        raise HTTPException(status_code=409, detail="ميزة الضمان الاجتماعي معطلة في نسخة قواعد الأجور المستخدمة لهذا التشغيل")
    rows = []
    totals = {
        "social_security_base": Decimal("0.00"),
        "employee_social_contribution": Decimal("0.00"),
        "employer_social_contribution": Decimal("0.00"),
    }
    for slip in slips:
        snapshot = slip.totals_snapshot or {}
        row = {
            "employee_id": slip.employee_id,
            "employee_code": slip.employee_code_snapshot,
            "employee_name": slip.employee_name_snapshot,
            **{key: Decimal(str(snapshot.get(key, "0.00"))) for key in totals},
        }
        for key in totals:
            totals[key] += row[key]
        rows.append(row)
    return {
        "declaration_type": "social_security_reconciliation",
        "document_status": "preparation",
        "is_official_filing": False,
        "payroll_run_id": run.id,
        "run_sequence": run.sequence,
        "run_status": run.status,
        "organization_id": period.organization_id,
        "period": {"year": period.year, "month": period.month,
                   "start": period.period_start, "end": period.period_end},
        "currency": slips[0].currency,
        "employee_count": len(rows),
        "totals": totals,
        "employees": rows,
        "notes": ["تقرير مطابقة مستخرج من كشوف الرواتب المعتمدة؛ لا يمثل تصريحاً رسمياً جاهزاً للإيداع."],
    }


@router.get("/runs/{run_id}/declarations/income-tax")
def get_income_tax_declaration(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:read")),
):
    """IRG withholding reconciliation; legal filing layout remains configurable."""
    run, period, slips = _declaration_run_context(run_id, db, current_user)
    if run.rule_snapshot.get("calculation_config", {}).get("enable_income_tax", True) is False:
        raise HTTPException(status_code=409, detail="ميزة ضريبة الدخل IRG معطلة في نسخة قواعد الأجور المستخدمة لهذا التشغيل")
    rows = []
    totals = {
        "taxable_base": Decimal("0.00"),
        "income_tax_before_relief": Decimal("0.00"),
        "income_tax_relief": Decimal("0.00"),
        "income_tax": Decimal("0.00"),
    }
    for slip in slips:
        snapshot = slip.totals_snapshot or {}
        row = {
            "employee_id": slip.employee_id,
            "employee_code": slip.employee_code_snapshot,
            "employee_name": slip.employee_name_snapshot,
            **{key: Decimal(str(snapshot.get(key, "0.00"))) for key in totals},
        }
        for key in totals:
            totals[key] += row[key]
        rows.append(row)
    return {
        "declaration_type": "income_tax_withholding_reconciliation",
        "document_status": "preparation",
        "is_official_filing": False,
        "payroll_run_id": run.id,
        "run_sequence": run.sequence,
        "run_status": run.status,
        "organization_id": period.organization_id,
        "period": {"year": period.year, "month": period.month,
                   "start": period.period_start, "end": period.period_end},
        "currency": slips[0].currency,
        "employee_count": len(rows),
        "totals": totals,
        "employees": rows,
        "notes": ["تقرير مطابقة اقتطاع الضريبة على الدخل الإجمالي من كشوف الرواتب؛ يجب مطابقته مع متطلبات الإدارة الجبائية قبل الإيداع."],
    }



DECLARATION_EXPORTS = {
    "social-security": {
        "title": "مطابقة اشتراكات الضمان الاجتماعي",
        "endpoint": get_social_security_declaration,
        "fields": [
            ("employee_code", "رقم الموظف"),
            ("employee_name", "اسم الموظف"),
            ("social_security_base", "وعاء الضمان الاجتماعي"),
            ("employee_social_contribution", "حصة العامل"),
            ("employer_social_contribution", "حصة المستخدم"),
        ],
        "totals": [
            ("social_security_base", "مجموع وعاء الضمان الاجتماعي"),
            ("employee_social_contribution", "مجموع حصة العامل"),
            ("employer_social_contribution", "مجموع حصة المستخدم"),
        ],
    },
    "income-tax": {
        "title": "مطابقة اقتطاعات الضريبة على الدخل الإجمالي",
        "endpoint": get_income_tax_declaration,
        "fields": [
            ("employee_code", "رقم الموظف"),
            ("employee_name", "اسم الموظف"),
            ("taxable_base", "الوعاء الضريبي"),
            ("income_tax_before_relief", "الضريبة قبل التخفيض"),
            ("income_tax_relief", "التخفيض"),
            ("income_tax", "الضريبة المقتطعة"),
        ],
        "totals": [
            ("taxable_base", "مجموع الوعاء الضريبي"),
            ("income_tax_before_relief", "مجموع الضريبة قبل التخفيض"),
            ("income_tax_relief", "مجموع التخفيضات"),
            ("income_tax", "مجموع الضريبة المقتطعة"),
        ],
    },
}


def _declaration_export_cell(value):
    if value is None:
        return ""
    if isinstance(value, Decimal):
        return format(value, "f")
    text = str(value)
    if text.startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


@router.get("/runs/{run_id}/declarations/{declaration_type}/export")
def export_payroll_declaration(
    run_id: int,
    declaration_type: str,
    format: str = "xlsx",
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:read")),
):
    """Export a review worksheet from the approved run snapshot; never an official filing form."""
    definition = DECLARATION_EXPORTS.get(declaration_type)
    if definition is None:
        raise HTTPException(status_code=404, detail="نوع التصريح غير معروف")
    export_format = format.lower().strip()
    if export_format not in {"csv", "xlsx"}:
        raise HTTPException(status_code=422, detail="صيغة التصدير يجب أن تكون csv أو xlsx")

    report = definition["endpoint"](run_id, db, current_user)
    rows = report["employees"]
    fields = definition["fields"]
    period = report["period"]
    period_label = f'{period["year"]}-{period["month"]:02d}'
    base_name = f"payroll-{declaration_type}-{period_label}-run-{run_id}"

    if export_format == "csv":
        output = io.StringIO(newline="")
        writer = csv.writer(output, delimiter=";", lineterminator="\r\n")
        writer.writerow(["PAYROLL-DZ", definition["title"]])
        writer.writerow(["الفترة", period_label, "رقم التشغيل", run_id, "الحالة", "تحضيري - غير رسمي"])
        writer.writerow([])
        writer.writerow([label for _, label in fields])
        for row in rows:
            writer.writerow([_declaration_export_cell(row.get(key)) for key, _ in fields])
        writer.writerow([])
        writer.writerow(["الإجماليات"])
        for key, label in definition["totals"]:
            writer.writerow([label, _declaration_export_cell(report["totals"].get(key))])
        writer.writerow(["عدد الموظفين", report["employee_count"]])
        payload = output.getvalue().encode("utf-8-sig")
        media_type = "text/csv; charset=utf-8"
        filename = f"{base_name}.csv"
    else:
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Declaration"
        sheet.sheet_view.rightToLeft = True
        sheet.freeze_panes = "A5"
        sheet.append(["PAYROLL-DZ", definition["title"]])
        sheet.append(["الفترة", period_label, "رقم التشغيل", run_id, "الحالة", "تحضيري - غير رسمي"])
        sheet.append([])
        sheet.append([label for _, label in fields])
        for row in rows:
            sheet.append([_declaration_export_cell(row.get(key)) for key, _ in fields])
        sheet.append([])
        sheet.append(["الإجماليات"])
        for key, label in definition["totals"]:
            sheet.append([label, _declaration_export_cell(report["totals"].get(key))])
        sheet.append(["عدد الموظفين", report["employee_count"]])
        for column in sheet.columns:
            values = [len(str(cell.value or "")) for cell in column]
            width = min(max(max(values, default=10) + 3, 14), 42)
            sheet.column_dimensions[column[0].column_letter].width = width
        sheet.auto_filter.ref = f"A4:{sheet.cell(row=4, column=len(fields)).column_letter}{3 + len(rows)}"
        stream = io.BytesIO()
        workbook.save(stream)
        payload = stream.getvalue()
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename = f"{base_name}.xlsx"

    run = db.get(PayrollRun, run_id)
    period_record = db.get(PayrollPeriod, run.period_id)
    db.add(AuditLog(
        user_id=current_user.id,
        organization_id=period_record.organization_id,
        action="export",
        entity_type="payroll_declaration",
        entity_id=str(run_id),
        details=json.dumps({
            "declaration_type": declaration_type,
            "format": export_format,
            "employee_count": report["employee_count"],
            "period": period_label,
            "rule_set_id": run.rule_snapshot.get("rule_set_id"),
            "rule_version": run.rule_snapshot.get("version"),
            "official_filing": False,
        }, ensure_ascii=False),
    ))
    db.commit()
    return StreamingResponse(
        iter([payload]),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/runs/{run_id}/declarations/exports")
def list_payroll_declaration_exports(
    run_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:read")),
):
    """List audited declaration export events for this organization-scoped run."""
    run = db.get(PayrollRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="تشغيل الأجور غير موجود")
    period = db.get(PayrollPeriod, run.period_id)
    _org_access(current_user, period.organization_id)
    events = db.scalars(
        select(AuditLog).where(
            AuditLog.organization_id == period.organization_id,
            AuditLog.entity_type == "payroll_declaration",
            AuditLog.entity_id == str(run_id),
            AuditLog.action == "export",
        ).order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(100)
    ).all()
    result = []
    for event in events:
        try:
            details = json.loads(event.details or "{}")
        except (TypeError, ValueError):
            details = {}
        result.append({
            "id": event.id,
            "user_id": event.user_id,
            "created_at": event.created_at,
            "declaration_type": details.get("declaration_type"),
            "format": details.get("format"),
            "employee_count": details.get("employee_count"),
            "period": details.get("period"),
            "rule_version": details.get("rule_version"),
            "official_filing": details.get("official_filing", False),
        })
    return {"payroll_run_id": run_id, "exports": result, "count": len(result)}
