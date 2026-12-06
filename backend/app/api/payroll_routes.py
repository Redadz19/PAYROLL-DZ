from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.api.auth_dependencies import get_current_active_user, require_permissions
from app.db.models import AuditLog, Employee, EmployeePayComponent, Organization, PayComponent, PayrollRuleSetRecord, User
from app.db.session import get_db
from app.schemas.payroll import (
    EmployeePayComponentCreate, EmployeePayComponentRead, PayComponentCreate,
    PayComponentRead, PayrollRuleSetCreate, PayrollRuleSetRead, PayrollRuleValidation,
)
from app.services.payroll_engine import PayrollRuleSet, TaxBracket

router = APIRouter(prefix="/payroll", tags=["payroll"])


def _build_engine_rules(config: dict, code: str, version: str, start, end):
    required = {
        "employee_social_rate", "employer_social_rate", "tax_brackets"
    }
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
        for item in config["tax_brackets"]
    )
    return PayrollRuleSet(
        code=code,
        version=version,
        effective_from=start,
        effective_to=end,
        employee_social_rate=dec(config["employee_social_rate"]),
        employer_social_rate=dec(config["employer_social_rate"]),
        social_security_ceiling=dec(config["social_security_ceiling"]) if config.get("social_security_ceiling") is not None else None,
        tax_brackets=brackets,
        deduct_employee_social_from_tax_base=bool(config.get("deduct_employee_social_from_tax_base", True)),
        taxable_base_deduction=dec(config.get("taxable_base_deduction", 0)),
        tax_relief_percent=dec(config.get("tax_relief_percent", 0)),
        tax_relief_cap=dec(config["tax_relief_cap"]) if config.get("tax_relief_cap") is not None else None,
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
    db.flush()
    db.add(AuditLog(
        user_id=current_user.id,
        organization_id=organization.id,
        action="create",
        entity_type="pay_component",
        entity_id=str(component.id),
        details=f"إنشاء عنصر أجر {component.code} من النوع {component.kind}",
    ))
    try:
        db.commit()
    except Exception as exc:
        db.rollback()
        if "UNIQUE constraint failed" in str(exc) or "uq_pay_component_org_code" in str(exc):
            raise HTTPException(status_code=409, detail="رمز عنصر الأجر مستخدم داخل المؤسسة") from exc
        raise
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
