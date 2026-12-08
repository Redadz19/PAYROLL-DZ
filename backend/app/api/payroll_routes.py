from datetime import date as date_type, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.auth_dependencies import get_current_active_user, require_permissions
from app.db.models import AttendanceRecord, AuditLog, Employee, EmployeePayComponent, LeaveRequest, Organization, PayComponent, PayrollRuleSetRecord, PayrollRun, User, WorkCalendarException
from app.db.session import get_db
from app.schemas.payroll import (
    EmployeePayComponentCreate, EmployeePayComponentRead, EmployeePayComponentClose, PayComponentCreate,
    PayComponentRead, PayrollPreviewRead, PayrollRuleSetCreate, PayrollRuleSetRead, PayrollRuleSetModuleClone, PayrollRuleValidation,
)
from app.services.payroll_engine import PayrollInput, PayrollRuleSet, PayItem, TaxBracket, calculate_payroll

router = APIRouter(prefix="/payroll", tags=["payroll"])


def _validate_cycle_config(config: dict) -> None:
    for flag in ("enable_social_security", "enable_income_tax"):
        if flag in config and not isinstance(config[flag], bool):
            raise ValueError(f"{flag} يجب أن تكون قيمة منطقية true أو false")
    if config.get("enable_social_security", True):
        required_social = {"employee_social_rate", "employer_social_rate"}
        missing_social = required_social.difference(config)
        if missing_social:
            raise ValueError("حقول الضمان الاجتماعي الناقصة: " + ", ".join(sorted(missing_social)))
    if config.get("enable_income_tax", True) and "tax_brackets" not in config:
        raise ValueError("يجب تحديد شرائح ضريبة الدخل عند تفعيل IRG")
    proration_method = config.get("proration_method", "none")
    if proration_method not in {"none", "calendar_days", "fixed_30", "scheduled_workdays"}:
        raise ValueError("proration_method غير مدعوم")
    rest_days = config.get("weekly_rest_days", [])
    if not isinstance(rest_days, list) or any(
        not isinstance(day, int) or isinstance(day, bool) or day < 0 or day > 6
        for day in rest_days
    ) or len(set(rest_days)) != len(rest_days):
        raise ValueError("weekly_rest_days يجب أن تكون قائمة أيام أسبوع فريدة من 0 إلى 6")
    if proration_method == "scheduled_workdays" and "weekly_rest_days" not in config:
        raise ValueError("حدد weekly_rest_days قبل اعتماد التناسب بأيام العمل")

    absence_code = config.get("absence_deduction_component_code")
    absence_fields = {
        "absence_deduction_component_name",
        "absence_deduction_basis_component_code",
        "absence_deduction_divisor",
    }
    if absence_code:
        if not config.get("absence_deduction_basis_component_code"):
            raise ValueError("حدد عنصر أساس اقتطاع الغياب")
        divisor = config.get("absence_deduction_divisor", "calendar_days")
        if divisor not in {"calendar_days", "fixed_30", "scheduled_workdays"}:
            raise ValueError("absence_deduction_divisor غير مدعوم")
        if divisor == "scheduled_workdays" and "weekly_rest_days" not in config:
            raise ValueError("حدد weekly_rest_days لاحتساب اقتطاع الغياب بأيام العمل")
    elif any(key in config for key in absence_fields):
        raise ValueError("إعدادات اقتطاع الغياب تتطلب absence_deduction_component_code")


    overtime_code = config.get("overtime_payment_component_code")
    overtime_fields = {"overtime_payment_component_name", "overtime_basis_component_code", "overtime_hourly_divisor", "overtime_multiplier"}
    if overtime_code:
        if not isinstance(overtime_code, str) or not overtime_code.strip():
            raise ValueError("overtime_payment_component_code غير صالح")
        if not isinstance(config.get("overtime_payment_component_name"), str) or not config["overtime_payment_component_name"].strip():
            raise ValueError("حدد اسم عنصر دفع الساعات الإضافية")
        if not isinstance(config.get("overtime_basis_component_code"), str) or not config["overtime_basis_component_code"].strip():
            raise ValueError("حدد عنصر أساس حساب الساعة الإضافية")
        for key in ("overtime_hourly_divisor", "overtime_multiplier"):
            try:
                value = Decimal(str(config[key]))
            except (KeyError, InvalidOperation, ValueError, TypeError) as exc:
                raise ValueError(f"{key} يجب أن يكون رقماً موجباً") from exc
            if not value.is_finite() or value <= 0:
                raise ValueError(f"{key} يجب أن يكون رقماً موجباً")
    elif any(key in config for key in overtime_fields):
        raise ValueError("إعدادات الساعات الإضافية تتطلب overtime_payment_component_code")


def _calculate_overtime_payment(
    config, attendance, prorated_by_code, components_by_code,
    organization_id, db, absence_code=None, pay_assignments=(),
):
    approved_records = [record for record in attendance if record.overtime_approved and record.overtime_hours > 0]
    if not approved_records:
        return None, None
    payment_code = config.get("overtime_payment_component_code")
    if not payment_code:
        raise ValueError("توجد ساعات إضافية معتمدة لكن قواعد الأجور لا تحدد عنصر دفعها")
    basis_code = config["overtime_basis_component_code"]
    payment_component = db.scalar(select(PayComponent).where(PayComponent.organization_id == organization_id, PayComponent.code == payment_code))
    if payment_component is None or not payment_component.is_active or payment_component.kind != "earning":
        raise ValueError("عنصر دفع الساعات الإضافية غير موجود أو غير نشط أو ليس من نوع استحقاق")
    basis_component = components_by_code.get(basis_code)
    basis_assignments = [assignment for assignment, component in pay_assignments if component.code == basis_code and component.kind == "earning"]
    if basis_component is None or not basis_assignments:
        raise ValueError("عنصر أساس حساب الساعة الإضافية غير مسند للموظف كاستحقاق")
    if payment_code in prorated_by_code or payment_code == absence_code:
        raise ValueError("رمز عنصر دفع الساعات الإضافية يتعارض مع عنصر أجر آخر")
    divisor = Decimal(str(config["overtime_hourly_divisor"]))
    multiplier = Decimal(str(config["overtime_multiplier"]))
    label = config["overtime_payment_component_name"]
    record_details = []
    amount = Decimal("0.00")
    for record in approved_records:
        active_assignments = [assignment for assignment in basis_assignments
                              if assignment.effective_from <= record.work_date
                              and (assignment.effective_to is None or assignment.effective_to >= record.work_date)]
        if len(active_assignments) != 1:
            raise ValueError(
                f"تعذر تحديد عنصر أساس واحد وساري لحساب الساعات الإضافية بتاريخ {record.work_date.isoformat()}"
            )
        monthly_basis = Decimal(str(active_assignments[0].amount))
        record_amount = (record.overtime_hours * (monthly_basis / divisor) * multiplier).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        amount += record_amount
        record_details.append({
            "record_id": record.id, "work_date": record.work_date.isoformat(),
            "hours": str(record.overtime_hours), "basis_amount": str(monthly_basis),
            "amount": str(record_amount),
        })
    amount = amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    total_hours = sum((record.overtime_hours for record in approved_records), Decimal("0"))
    distinct_bases = {entry["basis_amount"] for entry in record_details}
    item = PayItem(code=payment_component.code, label=label, amount=amount, kind="earning", taxable_for_irg=payment_component.taxable_for_irg, subject_to_social_security=payment_component.subject_to_social_security)
    details = {
        "record_ids": [record.id for record in approved_records], "hours": str(total_hours),
        "payment_component_code": payment_component.code, "payment_component_name": label,
        "basis_component_code": basis_code,
        "basis_amount": next(iter(distinct_bases)) if len(distinct_bases) == 1 else None,
        "hourly_divisor": str(divisor), "multiplier": str(multiplier), "amount": str(amount),
        "records": record_details,
    }
    return item, details


def _build_engine_rules(config: dict, code: str, version: str, start, end):
    enable_social_security = config.get("enable_social_security", True)
    enable_income_tax = config.get("enable_income_tax", True)
    _validate_cycle_config(config)
    required = set()
    if enable_social_security:
        required.update({"employee_social_rate", "employer_social_rate"})
    if enable_income_tax:
        required.add("tax_brackets")
    missing = required.difference(config)
    if missing:
        raise ValueError("حقول إعداد الحساب الناقصة: " + ", ".join(sorted(missing)))

    def dec(value):
        try:
            return Decimal(str(value))
        except (InvalidOperation, ValueError, TypeError) as exc:
            raise ValueError("توجد قيمة رقمية غير صالحة في إعدادات الحساب") from exc

    brackets = tuple(
        TaxBracket(
            lower=dec(item["lower"]),
            upper=dec(item["upper"]) if item.get("upper") is not None else None,
            rate_percent=dec(item["rate_percent"]),
        )
        for item in (config.get("tax_brackets", []) if enable_income_tax else [])
    )
    if not enable_income_tax:
        brackets = (TaxBracket(lower=Decimal("0"), upper=None, rate_percent=Decimal("0")),)
    return PayrollRuleSet(
        code=code,
        version=version,
        effective_from=start,
        effective_to=end,
        employee_social_rate=dec(config.get("employee_social_rate", 0)) if enable_social_security else Decimal("0"),
        employer_social_rate=dec(config.get("employer_social_rate", 0)) if enable_social_security else Decimal("0"),
        social_security_ceiling=dec(config["social_security_ceiling"]) if enable_social_security and config.get("social_security_ceiling") is not None else None,
        tax_brackets=brackets,
        deduct_employee_social_from_tax_base=bool(config.get("deduct_employee_social_from_tax_base", True)),
        taxable_base_deduction=dec(config.get("taxable_base_deduction", 0)) if enable_income_tax else Decimal("0"),
        tax_relief_percent=dec(config.get("tax_relief_percent", 0)) if enable_income_tax else Decimal("0"),
        tax_relief_cap=dec(config["tax_relief_cap"]) if enable_income_tax and config.get("tax_relief_cap") is not None else None,
        enable_social_security=enable_social_security,
        enable_income_tax=enable_income_tax,
    )


@router.get("/rules", response_model=list[PayrollRuleSetRead])
def list_payroll_rule_sets(
    organization_id: int | None = None,
    include_drafts: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:read")),
):
    query = select(PayrollRuleSetRecord)
    if current_user.is_superuser:
        if organization_id is not None:
            query = query.where(
                or_(
                    PayrollRuleSetRecord.organization_id == organization_id,
                    PayrollRuleSetRecord.organization_id.is_(None),
                )
            )
    else:
        if current_user.organization_id is None:
            raise HTTPException(status_code=403, detail="الحساب غير مرتبط بمؤسسة")
        if organization_id is not None and organization_id != current_user.organization_id:
            raise HTTPException(status_code=403, detail="لا يمكنك الوصول إلى قواعد مؤسسة أخرى")
        query = query.where(
            or_(
                PayrollRuleSetRecord.organization_id == current_user.organization_id,
                PayrollRuleSetRecord.organization_id.is_(None),
            )
        )
    if not include_drafts:
        query = query.where(PayrollRuleSetRecord.status == "validated")
    return db.scalars(query.order_by(PayrollRuleSetRecord.effective_from.desc()).limit(500)).all()


@router.post("/rules", response_model=PayrollRuleSetRead, status_code=status.HTTP_201_CREATED)
def create_payroll_rule_set(
    payload: PayrollRuleSetCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    if payload.organization_id is None and not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="إنشاء قواعد عامة متاح للمشرف الأعلى فقط")
    if payload.organization_id is not None:
        organization = db.get(Organization, payload.organization_id)
        if organization is None:
            raise HTTPException(status_code=404, detail="المؤسسة غير موجودة")
        if not current_user.is_superuser and current_user.organization_id != payload.organization_id:
            raise HTTPException(status_code=403, detail="لا يمكنك إنشاء قواعد لمؤسسة أخرى")

    record = PayrollRuleSetRecord(
        **payload.model_dump(exclude={"legal_sources"}),
        legal_sources=[source.model_dump(mode="json") for source in payload.legal_sources],
        status="draft",
        created_by_user_id=current_user.id,
    )
    db.add(record)
    db.flush()
    db.add(AuditLog(
        user_id=current_user.id,
        organization_id=payload.organization_id,
        action="create",
        entity_type="payroll_rule_set",
        entity_id=str(record.id),
        details=f"إنشاء مسودة قواعد أجور {record.code} الإصدار {record.version}",
    ))
    db.commit()
    db.refresh(record)
    return record


@router.get("/rules/{rule_set_id}", response_model=PayrollRuleSetRead)
def get_payroll_rule_set(
    rule_set_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:read")),
):
    record = db.get(PayrollRuleSetRecord, rule_set_id)
    if record is None:
        raise HTTPException(status_code=404, detail="مجموعة قواعد الأجور غير موجودة")
    if not current_user.is_superuser and record.organization_id not in (None, current_user.organization_id):
        raise HTTPException(status_code=403, detail="لا يمكنك الوصول إلى قواعد مؤسسة أخرى")
    if record.status != "validated" and not current_user.is_superuser:
        raise HTTPException(status_code=404, detail="مجموعة قواعد الأجور غير موجودة")
    return record



@router.patch("/rules/{rule_set_id}", response_model=PayrollRuleSetRead)
def update_payroll_rule_draft(
    rule_set_id: int,
    payload: PayrollRuleSetCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    record = db.get(PayrollRuleSetRecord, rule_set_id)
    if record is None:
        raise HTTPException(status_code=404, detail="مجموعة قواعد الأجور غير موجودة")
    if record.status != "draft":
        raise HTTPException(status_code=409, detail="لا يمكن تعديل مجموعة معتمدة؛ أنشئ إصداراً جديداً")
    if payload.organization_id != record.organization_id:
        raise HTTPException(status_code=422, detail="لا يمكن نقل مجموعة القواعد إلى مؤسسة أخرى")
    if not current_user.is_superuser and record.organization_id != current_user.organization_id:
        raise HTTPException(status_code=403, detail="لا يمكنك تعديل قواعد مؤسسة أخرى")

    for field in ("code", "version", "name_ar", "effective_from", "effective_to",
                  "currency", "calculation_config"):
        setattr(record, field, getattr(payload, field))
    record.legal_sources = [source.model_dump(mode="json") for source in payload.legal_sources]
    db.add(AuditLog(
        user_id=current_user.id,
        organization_id=record.organization_id,
        action="update_draft",
        entity_type="payroll_rule_set",
        entity_id=str(record.id),
        details=f"تعديل مسودة قواعد الأجور {record.code} الإصدار {record.version}",
    ))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="رمز المجموعة وإصدارها مستخدمان مسبقاً") from exc
    db.refresh(record)
    return record


@router.delete("/rules/{rule_set_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_unused_payroll_rule_set(
    rule_set_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    """Delete a ruleset only when no payroll run has ever referenced it."""
    record = db.scalar(
        select(PayrollRuleSetRecord).where(
            PayrollRuleSetRecord.id == rule_set_id
        ).with_for_update()
    )
    if record is None:
        raise HTTPException(status_code=404, detail="مجموعة قواعد الأجور غير موجودة")
    if record.organization_id is None and not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="حذف مجموعات القواعد العامة متاح للمشرف الأعلى فقط")
    if not current_user.is_superuser and record.organization_id != current_user.organization_id:
        raise HTTPException(status_code=403, detail="لا يمكنك حذف قواعد مؤسسة أخرى")

    used_run_id = db.scalar(
        select(PayrollRun.id).where(PayrollRun.rule_set_id == record.id).limit(1)
    )
    if used_run_id is not None:
        raise HTTPException(
            status_code=409,
            detail="لا يمكن حذف مجموعة القواعد لأنها مرتبطة بتشغيل رواتب. احتفظ بها للسجل التاريخي.",
        )

    rule_label = f"{record.code} الإصدار {record.version}"
    db.delete(record)
    db.add(AuditLog(
        user_id=current_user.id,
        organization_id=record.organization_id,
        action="delete",
        entity_type="payroll_rule_set",
        entity_id=str(rule_set_id),
        details=f"حذف مجموعة قواعد غير مستخدمة: {rule_label}",
    ))
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="تعذر الحذف لأن مجموعة القواعد أصبحت مرتبطة ببيانات رواتب؛ لم تُحذف.",
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/rules/{rule_set_id}/clone-modules", response_model=PayrollRuleSetRead, status_code=status.HTTP_201_CREATED)
def clone_payroll_rule_modules(
    rule_set_id: int,
    payload: PayrollRuleSetModuleClone,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    source = db.get(PayrollRuleSetRecord, rule_set_id)
    if source is None or source.status != "validated":
        raise HTTPException(status_code=404, detail="يمكن نسخ إصدار قواعد معتمد فقط")
    if not current_user.is_superuser and source.organization_id not in (None, current_user.organization_id):
        raise HTTPException(status_code=403, detail="لا يمكنك نسخ قواعد مؤسسة أخرى")
    if payload.effective_from < source.effective_from or (
        source.effective_to is not None and
        (payload.effective_to is None or payload.effective_to > source.effective_to)
    ):
        raise HTTPException(status_code=422, detail="يجب أن تقع فترة الإصدار الجديد داخل فترة سريان الإصدار المصدر")
    config = dict(source.calculation_config or {})
    config["enable_social_security"] = payload.enable_social_security
    config["enable_income_tax"] = payload.enable_income_tax
    try:
        _validate_cycle_config(config)
        _build_engine_rules(config, source.code, payload.version, payload.effective_from, payload.effective_to)
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=f"إعدادات الوحدات غير صالحة: {exc}") from exc
    record = PayrollRuleSetRecord(
        organization_id=source.organization_id,
        code=source.code,
        version=payload.version,
        name_ar=source.name_ar,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        currency=source.currency,
        calculation_config=config,
        legal_sources=list(source.legal_sources or []),
        status="draft",
        created_by_user_id=current_user.id,
    )
    db.add(record)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="إصدار مجموعة القواعد موجود مسبقاً") from exc
    db.add(AuditLog(
        user_id=current_user.id,
        organization_id=source.organization_id,
        action="clone_modules",
        entity_type="payroll_rule_set",
        entity_id=str(record.id),
        details=f"نسخ إصدار {source.version} إلى {payload.version} مع الضمان الاجتماعي={'مفعل' if payload.enable_social_security else 'معطل'} وIRG={'مفعل' if payload.enable_income_tax else 'معطل'}",
    ))
    db.commit()
    db.refresh(record)
    return record


@router.post("/rules/{rule_set_id}/validate", response_model=PayrollRuleSetRead)
def validate_payroll_rule_set(
    rule_set_id: int,
    payload: PayrollRuleValidation,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    if not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="اعتماد قواعد الأجور يتطلب صلاحية المشرف الأعلى")
    record = db.get(PayrollRuleSetRecord, rule_set_id)
    if record is None:
        raise HTTPException(status_code=404, detail="مجموعة قواعد الأجور غير موجودة")
    if record.status != "draft":
        raise HTTPException(status_code=409, detail="لا يمكن اعتماد إلا مجموعة قواعد في حالة مسودة")
    if not record.legal_sources:
        raise HTTPException(status_code=400, detail="أضف مرجعاً قانونياً واحداً على الأقل قبل الاعتماد")
    if not any(
        source.get("effective_date") and source["effective_date"] <= record.effective_from.isoformat()
        for source in record.legal_sources
    ):
        raise HTTPException(status_code=400, detail="يجب أن يتضمن أحد المراجع تاريخ سريان لا يتجاوز بداية سريان القواعد")

    try:
        _validate_cycle_config(record.calculation_config)
        _build_engine_rules(
            record.calculation_config, record.code, record.version,
            record.effective_from, record.effective_to,
        )
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=f"إعدادات محرك الأجور غير صالحة: {exc}") from exc

    overlap_query = select(PayrollRuleSetRecord).where(
        PayrollRuleSetRecord.code == record.code,
        PayrollRuleSetRecord.status == "validated",
        PayrollRuleSetRecord.id != record.id,
    )
    if record.organization_id is None:
        overlap_query = overlap_query.where(PayrollRuleSetRecord.organization_id.is_(None))
    else:
        overlap_query = overlap_query.where(PayrollRuleSetRecord.organization_id == record.organization_id)
    for other in db.scalars(overlap_query).all():
        other_end = other.effective_to
        if (record.effective_to is None or other.effective_from <= record.effective_to) and (
            other_end is None or record.effective_from <= other_end
        ):
            raise HTTPException(status_code=409, detail="تتداخل فترة السريان مع إصدار معتمد آخر من مجموعة القواعد نفسها")

    record.status = "validated"
    record.verification_note = payload.verification_note
    record.validated_by_user_id = current_user.id
    record.validated_at = datetime.now(timezone.utc)
    db.add(AuditLog(
        user_id=current_user.id,
        organization_id=record.organization_id,
        action="validate",
        entity_type="payroll_rule_set",
        entity_id=str(record.id),
        details=f"اعتماد إداري لمجموعة القواعد {record.code} الإصدار {record.version}. لا يمثل ذلك تحققاً آلياً من صحة المرجع القانوني.",
    ))
    db.commit()
    db.refresh(record)
    return record



def _ensure_org_access(current_user: User, organization_id: int) -> None:
    if not current_user.is_superuser and current_user.organization_id != organization_id:
        raise HTTPException(status_code=403, detail="لا يمكنك الوصول إلى بيانات مؤسسة أخرى")


@router.post("/components", response_model=PayComponentRead, status_code=status.HTTP_201_CREATED)
def create_pay_component(
    payload: PayComponentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    organization = db.get(Organization, payload.organization_id)
    if organization is None:
        raise HTTPException(status_code=404, detail="المؤسسة غير موجودة")
    _ensure_org_access(current_user, organization.id)
    component = PayComponent(**payload.model_dump())
    db.add(component)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="رمز عنصر الأجر مستخدم داخل المؤسسة") from exc
    db.add(AuditLog(
        user_id=current_user.id,
        organization_id=organization.id,
        action="create",
        entity_type="pay_component",
        entity_id=str(component.id),
        details=f"إنشاء عنصر أجر {component.code} من النوع {component.kind}",
    ))
    db.commit()
    db.refresh(component)
    return component


@router.get("/components", response_model=list[PayComponentRead])
def list_pay_components(
    organization_id: int,
    include_inactive: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:read")),
):
    _ensure_org_access(current_user, organization_id)
    query = select(PayComponent).where(PayComponent.organization_id == organization_id)
    if not include_inactive:
        query = query.where(PayComponent.is_active.is_(True))
    return db.scalars(query.order_by(PayComponent.code).limit(500)).all()


@router.patch("/components/{component_id}/archive", response_model=PayComponentRead)
def archive_pay_component(
    component_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    component = db.get(PayComponent, component_id)
    if component is None:
        raise HTTPException(status_code=404, detail="عنصر الأجر غير موجود")
    _ensure_org_access(current_user, component.organization_id)
    component.is_active = False
    db.add(AuditLog(
        user_id=current_user.id,
        organization_id=component.organization_id,
        action="archive",
        entity_type="pay_component",
        entity_id=str(component.id),
        details=f"أرشفة عنصر الأجر {component.code}",
    ))
    db.commit()
    db.refresh(component)
    return component


@router.post(
    "/employees/{employee_id}/components",
    response_model=EmployeePayComponentRead,
    status_code=status.HTTP_201_CREATED,
)
def assign_employee_pay_component(
    employee_id: int,
    payload: EmployeePayComponentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="الموظف غير موجود")
    _ensure_org_access(current_user, employee.organization_id)

    component = db.get(PayComponent, payload.pay_component_id)
    if component is None or component.organization_id != employee.organization_id:
        raise HTTPException(status_code=404, detail="عنصر الأجر غير موجود ضمن مؤسسة الموظف")
    if not component.is_active:
        raise HTTPException(status_code=409, detail="لا يمكن إسناد عنصر أجر مؤرشف")

    overlap_query = select(EmployeePayComponent).where(
        EmployeePayComponent.employee_id == employee_id,
        EmployeePayComponent.pay_component_id == component.id,
        or_(
            EmployeePayComponent.effective_to.is_(None),
            EmployeePayComponent.effective_to >= payload.effective_from,
        ),
    )
    if payload.effective_to is not None:
        overlap_query = overlap_query.where(
            EmployeePayComponent.effective_from <= payload.effective_to
        )
    if db.scalar(overlap_query.limit(1)) is not None:
        raise HTTPException(status_code=409, detail="تتداخل فترة عنصر الأجر مع إسناد سابق للموظف")

    assignment = EmployeePayComponent(
        employee_id=employee_id,
        **payload.model_dump(),
    )
    db.add(assignment)
    db.flush()
    db.add(AuditLog(
        user_id=current_user.id,
        organization_id=employee.organization_id,
        action="assign",
        entity_type="employee_pay_component",
        entity_id=str(assignment.id),
        details=f"إسناد عنصر الأجر {component.code} للموظف {employee.employee_code}",
    ))
    db.commit()
    db.refresh(assignment)
    return assignment


@router.post(
    "/employees/{employee_id}/components/replace",
    response_model=EmployeePayComponentRead,
    status_code=status.HTTP_201_CREATED,
)
def replace_employee_pay_component(
    employee_id: int,
    payload: EmployeePayComponentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    """Atomically close overlapping earlier assignments and create the replacement."""
    employee = db.scalar(
        select(Employee).where(Employee.id == employee_id).with_for_update()
    )
    if employee is None:
        raise HTTPException(status_code=404, detail="الموظف غير موجود")
    _ensure_org_access(current_user, employee.organization_id)

    component = db.get(PayComponent, payload.pay_component_id)
    if component is None or component.organization_id != employee.organization_id:
        raise HTTPException(status_code=404, detail="عنصر الأجر غير موجود ضمن مؤسسة الموظف")
    if not component.is_active:
        raise HTTPException(status_code=409, detail="لا يمكن إسناد عنصر أجر مؤرشف")

    overlap_query = select(EmployeePayComponent).where(
        EmployeePayComponent.employee_id == employee_id,
        EmployeePayComponent.pay_component_id == component.id,
        or_(
            EmployeePayComponent.effective_to.is_(None),
            EmployeePayComponent.effective_to >= payload.effective_from,
        ),
    )
    if payload.effective_to is not None:
        overlap_query = overlap_query.where(
            EmployeePayComponent.effective_from <= payload.effective_to
        )
    overlapping = db.scalars(
        overlap_query.order_by(EmployeePayComponent.effective_from).with_for_update()
    ).all()

    # Never silently truncate a later-dated assignment: that requires an explicit correction.
    if any(item.effective_from >= payload.effective_from for item in overlapping):
        raise HTTPException(
            status_code=409,
            detail="يوجد إسناد يبدأ في تاريخ التغيير أو بعده. راجع التسلسل الزمني قبل الاستبدال.",
        )

    previous_end = payload.effective_from - timedelta(days=1)
    for previous in overlapping:
        previous.effective_to = previous_end
        db.add(AuditLog(
            user_id=current_user.id,
            organization_id=employee.organization_id,
            action="close",
            entity_type="employee_pay_component",
            entity_id=str(previous.id),
            details=f"إنهاء إسناد {component.code} آلياً ضمن استبدال ذري اعتباراً من {payload.effective_from.isoformat()}",
        ))

    assignment = EmployeePayComponent(employee_id=employee_id, **payload.model_dump())
    db.add(assignment)
    db.flush()
    db.add(AuditLog(
        user_id=current_user.id,
        organization_id=employee.organization_id,
        action="replace" if overlapping else "assign",
        entity_type="employee_pay_component",
        entity_id=str(assignment.id),
        details=f"إسناد {component.code} للموظف {employee.employee_code} اعتباراً من {payload.effective_from.isoformat()}",
    ))
    db.commit()
    db.refresh(assignment)
    return assignment


@router.patch(
    "/employees/{employee_id}/components/{assignment_id}/close",
    response_model=EmployeePayComponentRead,
)
def close_employee_pay_component(
    employee_id: int,
    assignment_id: int,
    payload: EmployeePayComponentClose,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="الموظف غير موجود")
    _ensure_org_access(current_user, employee.organization_id)
    assignment = db.get(EmployeePayComponent, assignment_id)
    if assignment is None or assignment.employee_id != employee_id:
        raise HTTPException(status_code=404, detail="إسناد عنصر الأجر غير موجود")
    if payload.effective_to < assignment.effective_from:
        raise HTTPException(status_code=422, detail="تاريخ نهاية الإسناد يسبق تاريخ بدايته")
    if assignment.effective_to is not None and payload.effective_to > assignment.effective_to:
        raise HTTPException(status_code=422, detail="لا يمكن تمديد إسناد مغلق من هذه العملية")
    assignment.effective_to = payload.effective_to
    db.add(AuditLog(
        user_id=current_user.id,
        organization_id=employee.organization_id,
        action="close",
        entity_type="employee_pay_component",
        entity_id=str(assignment.id),
        details=f"إنهاء إسناد عنصر الأجر للموظف {employee.employee_code} بتاريخ {payload.effective_to.isoformat()}",
    ))
    db.commit()
    db.refresh(assignment)
    return assignment


@router.get(
    "/employees/{employee_id}/components",
    response_model=list[EmployeePayComponentRead],
)
def list_employee_pay_components(
    employee_id: int,
    on_date: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:read")),
):
    from datetime import date as date_type
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="الموظف غير موجود")
    _ensure_org_access(current_user, employee.organization_id)
    query = select(EmployeePayComponent).where(
        EmployeePayComponent.employee_id == employee_id
    )
    if on_date is not None:
        try:
            target_date = date_type.fromisoformat(on_date)
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail="صيغة التاريخ يجب أن تكون YYYY-MM-DD") from exc
        query = query.where(
            EmployeePayComponent.effective_from <= target_date,
            or_(
                EmployeePayComponent.effective_to.is_(None),
                EmployeePayComponent.effective_to >= target_date,
            ),
        )
    return db.scalars(
        query.order_by(EmployeePayComponent.effective_from.desc()).limit(500)
    ).all()





def _scheduled_workdays(start, end, rest_weekdays, holiday_dates=(), working_overrides=()):
    rest = set(rest_weekdays)
    holidays = set(holiday_dates)
    overrides = set(working_overrides)
    if any(not isinstance(day, int) or isinstance(day, bool) or day < 0 or day > 6 for day in rest):
        raise ValueError("weekly_rest_days يجب أن يحتوي أرقام أيام الأسبوع من 0 إلى 6")
    return sum(
        1 for offset in range((end - start).days + 1)
        if (((start + timedelta(days=offset)).weekday() not in rest
             and (start + timedelta(days=offset)) not in holidays)
            or (start + timedelta(days=offset)) in overrides)
    )


def _proration_factor(start, end, period_start, period_end, method, rest_weekdays, holiday_dates=(), working_overrides=()):
    if end < start:
        return Decimal("0")
    full_coverage = start == period_start and end == period_end
    if full_coverage:
        return Decimal("1")
    if method == "none":
        if start != period_start or end != period_end:
            raise ValueError("يوجد عنصر أجر لا يغطي فترة الراتب كاملة")
        return Decimal("1")
    if method == "calendar_days":
        denominator = Decimal((period_end - period_start).days + 1)
        numerator = Decimal((end - start).days + 1)
    elif method == "fixed_30":
        numerator = Decimal((end - start).days + 1)
        denominator = Decimal("30")
    elif method == "scheduled_workdays":
        denominator = Decimal(_scheduled_workdays(period_start, period_end, rest_weekdays, holiday_dates, working_overrides))
        numerator = Decimal(_scheduled_workdays(start, end, rest_weekdays, holiday_dates, working_overrides))
    else:
        raise ValueError("طريقة التناسب الزمني غير صالحة")
    if denominator <= 0:
        raise ValueError("لا توجد أيام احتساب صالحة في فترة الراتب")
    return numerator / denominator


def _absence_deduction_divisor(
    period_start, period_end, employment_start, employment_end,
    method, rest_weekdays, holiday_dates=(), working_overrides=(),
):
    """Return the employee's payable-day divisor, not the whole month's divisor.

    The base amount has already been prorated for hiring/termination dates.
    Using the full-month divisor again would under-deduct absences for partial
    employment periods (for example, a half-month hire).
    """
    start = max(period_start, employment_start)
    end = min(period_end, employment_end)
    if end < start:
        return Decimal("0")
    calendar_days = Decimal((period_end - period_start).days + 1)
    eligible_calendar_days = Decimal((end - start).days + 1)
    if method == "calendar_days":
        return eligible_calendar_days
    if method == "fixed_30":
        return Decimal("30") * eligible_calendar_days / calendar_days
    if method == "scheduled_workdays":
        return Decimal(_scheduled_workdays(start, end, rest_weekdays, holiday_dates, working_overrides))
    raise ValueError("طريقة قاسم اقتطاع الغياب غير صالحة")


@router.get(
    "/employees/{employee_id}/preview",
    response_model=PayrollPreviewRead,
)
def preview_employee_payroll(
    employee_id: int,
    rule_set_id: int,
    period_start: date_type,
    period_end: date_type,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:read")),
):
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="الموظف غير موجود")
    _ensure_org_access(current_user, employee.organization_id)
    if period_start > period_end:
        raise HTTPException(status_code=422, detail="بداية فترة الأجر يجب ألا تتجاوز نهايتها")

    rules_record = db.get(PayrollRuleSetRecord, rule_set_id)
    if rules_record is None or rules_record.status != "validated":
        raise HTTPException(status_code=404, detail="مجموعة قواعد الأجور المعتمدة غير موجودة")
    if rules_record.organization_id not in (None, employee.organization_id):
        raise HTTPException(status_code=403, detail="مجموعة القواعد لا تخص مؤسسة الموظف")
    if period_start < rules_record.effective_from or (
        rules_record.effective_to is not None and period_end > rules_record.effective_to
    ):
        raise HTTPException(status_code=422, detail="مجموعة القواعد لا تغطي فترة كشف الراتب كاملة")

    config = rules_record.calculation_config
    try:
        _validate_cycle_config(config)
        engine_rules = _build_engine_rules(
            config, rules_record.code, rules_record.version,
            rules_record.effective_from, rules_record.effective_to,
        )
        proration_method = config.get("proration_method", "none")
        rest_weekdays = config.get("weekly_rest_days", [])
        calendar_records = db.scalars(select(WorkCalendarException).where(
            WorkCalendarException.exception_date >= period_start,
            WorkCalendarException.exception_date <= period_end,
            (WorkCalendarException.organization_id == employee.organization_id) |
            (WorkCalendarException.organization_id.is_(None)),
        ).order_by(WorkCalendarException.exception_date)).all()
        calendar_by_date = {}
        for calendar_record in calendar_records:
            if calendar_record.exception_date not in calendar_by_date or calendar_record.organization_id == employee.organization_id:
                calendar_by_date[calendar_record.exception_date] = calendar_record
        holiday_dates = {day for day, record in calendar_by_date.items() if record.day_type == "holiday"}
        working_overrides = {day for day, record in calendar_by_date.items() if record.day_type == "working_day"}
        assignments = db.execute(
            select(EmployeePayComponent, PayComponent)
            .join(PayComponent, PayComponent.id == EmployeePayComponent.pay_component_id)
            .where(
                EmployeePayComponent.employee_id == employee_id,
                EmployeePayComponent.effective_from <= period_end,
                or_(
                    EmployeePayComponent.effective_to.is_(None),
                    EmployeePayComponent.effective_to >= period_start,
                ),
            ).order_by(EmployeePayComponent.id)
        ).all()
        pay_items = []
        preview_items = []
        prorated_by_code = {}
        components_by_code = {}
        for assignment, component in assignments:
            if component.organization_id != employee.organization_id:
                raise ValueError("تعذر التحقق من عنصر أجر نشط تابع لمؤسسة الموظف")
            overlap_start = max(assignment.effective_from, period_start, employee.hire_date or period_start)
            overlap_end = min(
                assignment.effective_to or period_end,
                period_end,
                employee.employment_end_date or period_end,
            )
            factor = _proration_factor(
                overlap_start, overlap_end, period_start, period_end,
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
            preview_items.append({
                "component_code": component.code, "component_name": component.name_ar,
                "kind": component.kind, "amount": amount,
                "taxable_for_irg": component.taxable_for_irg,
                "subject_to_social_security": component.subject_to_social_security,
            })
            prorated_by_code[component.code] = prorated_by_code.get(component.code, Decimal("0")) + amount
            components_by_code[component.code] = component

        attendance = db.scalars(select(AttendanceRecord).where(
            AttendanceRecord.employee_id == employee_id,
            AttendanceRecord.work_date >= period_start,
            AttendanceRecord.work_date <= period_end,
        ).order_by(AttendanceRecord.work_date)).all()
        overtime_item, overtime_details = _calculate_overtime_payment(config, attendance, prorated_by_code, components_by_code, employee.organization_id, db, config.get("absence_deduction_component_code"), assignments)
        if overtime_item is not None:
            pay_items.append(overtime_item)
            preview_items.append({"component_code": overtime_item.code, "component_name": overtime_item.label, "kind": overtime_item.kind, "amount": overtime_item.amount, "taxable_for_irg": overtime_item.taxable_for_irg, "subject_to_social_security": overtime_item.subject_to_social_security})
        approved_leaves = db.scalars(select(LeaveRequest).where(
            LeaveRequest.employee_id == employee_id,
            LeaveRequest.status == "approved",
            LeaveRequest.start_date <= period_end,
            LeaveRequest.end_date >= period_start,
        ).order_by(LeaveRequest.start_date, LeaveRequest.id)).all()
        unpaid_leaves = [leave for leave in approved_leaves if not leave.is_paid]
        if any(leave.start_date < period_start or leave.end_date > period_end for leave in unpaid_leaves):
            raise ValueError("طلب رخصة غير مدفوعة يتجاوز حدود فترة الأجر؛ قسّم الطلب عند حد الفترة لتجنب احتساب الأيام مرتين")
        attendance_unpaid_days = sum(
            (record.absence_days for record in attendance if not record.is_paid_absence),
            Decimal("0"),
        )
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
        absence_code = config.get("absence_deduction_component_code")
        if unpaid_absence_days and not absence_code:
            raise ValueError("توجد أيام غياب غير مدفوعة لكن مجموعة القواعد لا تحدد عنصر اقتطاع الغياب")
        if unpaid_absence_days and absence_code:
            base_code = config.get("absence_deduction_basis_component_code")
            if not base_code or base_code not in prorated_by_code:
                raise ValueError("لا يوجد عنصر أساس صالح لاقتطاع الغياب")
            if absence_code in prorated_by_code:
                raise ValueError("رمز عنصر اقتطاع الغياب يتعارض مع عنصر أجر مسند")
            divisor_method = config.get("absence_deduction_divisor", "calendar_days")
            divisor = _absence_deduction_divisor(
                period_start, period_end,
                employee.hire_date or period_start,
                employee.employment_end_date or period_end,
                divisor_method, rest_weekdays, holiday_dates, working_overrides,
            )
            if divisor <= 0 or unpaid_absence_days > divisor:
                raise ValueError("عدد أيام الغياب غير متوافق مع أساس الاقتطاع")
            amount = (prorated_by_code[base_code] * unpaid_absence_days / divisor).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if amount:
                label = config.get("absence_deduction_component_name", "اقتطاع الغياب غير المدفوع")
                pay_items.append(PayItem(
                    code=absence_code, label=label, amount=amount, kind="employee_deduction",
                ))
                preview_items.append({
                    "component_code": absence_code, "component_name": label,
                    "kind": "employee_deduction", "amount": amount,
                    "taxable_for_irg": False, "subject_to_social_security": False,
                })

        if not pay_items:
            raise ValueError("لا توجد عناصر أجر مستحقة للموظف في هذه الفترة")
        result = calculate_payroll(
            PayrollInput(
                employee_id=employee.id, period_start=period_start,
                period_end=period_end, items=tuple(pay_items),
            ),
            engine_rules,
        )
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=f"تعذر حساب الراتب: {exc}") from exc

    attendance_summary = {
        "records_count": len(attendance),
        "worked_hours": sum((record.worked_hours for record in attendance), Decimal("0")),
        "approved_overtime_hours": sum((record.overtime_hours for record in attendance if record.overtime_approved), Decimal("0")),
        "pending_overtime_hours": sum((record.overtime_hours for record in attendance if not record.overtime_approved), Decimal("0")),
        "late_minutes": sum(record.late_minutes for record in attendance),
        "early_leave_minutes": sum(record.early_leave_minutes for record in attendance),
        "paid_absence_days": sum((record.absence_days for record in attendance if record.is_paid_absence), Decimal("0")),
        "unpaid_absence_days": unpaid_absence_days,
        "approved_paid_leaves_count": sum(1 for leave in approved_leaves if leave.is_paid),
        "approved_unpaid_leaves_count": len(unpaid_leaves),
    }

    return {
        "employee_id": employee.id,
        "employee_code": employee.employee_code,
        "employee_name": f"{employee.first_name_ar} {employee.last_name_ar}",
        "period_start": period_start,
        "period_end": period_end,
        "rule_set_id": rules_record.id,
        "rules_code": result.rules_code,
        "rules_version": result.rules_version,
        "currency": rules_record.currency,
        "items": preview_items,
        "attendance_summary": attendance_summary,
        **{
            field: getattr(result, field)
            for field in (
                "gross_earnings", "taxable_earnings", "social_security_base",
                "employee_social_contribution", "employer_social_contribution",
                "taxable_base", "income_tax_before_relief", "income_tax_relief",
                "income_tax", "other_employee_deductions", "employer_extra_charges",
                "net_payable", "total_employer_cost",
            )
        },
    }
