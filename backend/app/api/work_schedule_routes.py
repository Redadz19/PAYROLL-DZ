"""Weekly work schedule administration with organization isolation."""
from datetime import date
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.auth_dependencies import require_permissions
from app.db.models import AuditLog, Employee, Organization, User, WorkSchedule
from app.db.session import get_db
from app.schemas.attendance import WorkScheduleCreate, WorkScheduleRead, WorkScheduleUpdate

router = APIRouter(prefix="/work-schedules", tags=["work-schedules"])


def _scope(user: User, organization_id: int):
    if not user.is_superuser and user.organization_id != organization_id:
        raise HTTPException(status_code=403, detail="لا يمكنك الوصول إلى إعدادات مؤسسة أخرى")


@router.post("", response_model=WorkScheduleRead, status_code=status.HTTP_201_CREATED)
def create_work_schedule(
    payload: WorkScheduleCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    _scope(current_user, payload.organization_id)
    if db.get(Organization, payload.organization_id) is None:
        raise HTTPException(status_code=404, detail="المؤسسة غير موجودة")
    if payload.employee_id is not None:
        employee = db.get(Employee, payload.employee_id)
        if employee is None or employee.organization_id != payload.organization_id:
            raise HTTPException(status_code=404, detail="الموظف غير موجود ضمن المؤسسة المحددة")
    scope_filter = WorkSchedule.employee_id.is_(None) if payload.employee_id is None else WorkSchedule.employee_id == payload.employee_id
    overlap = db.scalar(select(WorkSchedule.id).where(
        WorkSchedule.organization_id == payload.organization_id,
        scope_filter,
        WorkSchedule.weekday == payload.weekday,
        WorkSchedule.is_active.is_(True),
        WorkSchedule.effective_from <= (payload.effective_to or date.max),
        (WorkSchedule.effective_to.is_(None) | (WorkSchedule.effective_to >= payload.effective_from)),
    ).limit(1))
    if overlap is not None:
        raise HTTPException(status_code=409, detail="يوجد جدول دوام نشط متداخل لنفس اليوم ونطاق الموظف")
    record = WorkSchedule(**payload.model_dump())
    db.add(record)
    db.flush()
    db.add(AuditLog(
        user_id=current_user.id, organization_id=record.organization_id,
        action="create", entity_type="work_schedule", entity_id=str(record.id),
        details=f"weekday={record.weekday} | {record.start_time}-{record.end_time} | employee={record.employee_id or 'organization'}",
    ))
    db.commit()
    db.refresh(record)
    return record


@router.get("", response_model=list[WorkScheduleRead])
def list_work_schedules(
    organization_id: int,
    employee_id: int | None = None,
    include_inactive: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:read")),
):
    _scope(current_user, organization_id)
    query = select(WorkSchedule).where(WorkSchedule.organization_id == organization_id)
    if employee_id is not None:
        query = query.where((WorkSchedule.employee_id == employee_id) | WorkSchedule.employee_id.is_(None))
    if not include_inactive:
        query = query.where(WorkSchedule.is_active.is_(True))
    return db.scalars(query.order_by(WorkSchedule.employee_id, WorkSchedule.weekday, WorkSchedule.effective_from.desc())).all()



def _validate_schedule_overlap(db: Session, record: WorkSchedule, values: dict) -> None:
    employee_id = values.get("employee_id", record.employee_id)
    weekday = values.get("weekday", record.weekday)
    effective_from = values.get("effective_from", record.effective_from)
    effective_to = values.get("effective_to", record.effective_to)
    if effective_to is not None and effective_to < effective_from:
        raise HTTPException(status_code=422, detail="تاريخ نهاية سريان الجدول يسبق بدايته")
    scope_filter = WorkSchedule.employee_id.is_(None) if employee_id is None else WorkSchedule.employee_id == employee_id
    overlap = db.scalar(select(WorkSchedule.id).where(
        WorkSchedule.id != record.id,
        WorkSchedule.organization_id == record.organization_id,
        scope_filter,
        WorkSchedule.weekday == weekday,
        WorkSchedule.is_active.is_(True),
        WorkSchedule.effective_from <= (effective_to or date.max),
        (WorkSchedule.effective_to.is_(None) | (WorkSchedule.effective_to >= effective_from)),
    ).limit(1))
    if overlap is not None:
        raise HTTPException(status_code=409, detail="يتداخل هذا التعديل مع جدول دوام نشط آخر لنفس اليوم والنطاق")


@router.patch("/{schedule_id}", response_model=WorkScheduleRead)
def update_work_schedule(
    schedule_id: int,
    payload: WorkScheduleUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    record = db.get(WorkSchedule, schedule_id)
    if record is None:
        raise HTTPException(status_code=404, detail="جدول الدوام غير موجود")
    _scope(current_user, record.organization_id)
    if not record.is_active:
        raise HTTPException(status_code=409, detail="لا يمكن تعديل جدول دوام متوقف")
    values = payload.model_dump(exclude_unset=True)
    employee_id = values.get("employee_id", record.employee_id)
    if employee_id is not None:
        employee = db.get(Employee, employee_id)
        if employee is None or employee.organization_id != record.organization_id:
            raise HTTPException(status_code=404, detail="الموظف غير موجود ضمن المؤسسة المحددة")
    _validate_schedule_overlap(db, record, values)
    merged_start = values.get("start_time", record.start_time)
    merged_end = values.get("end_time", record.end_time)
    if merged_end <= merged_start:
        raise HTTPException(status_code=422, detail="وقت نهاية الدوام يجب أن يكون بعد بدايته")
    for key, value in values.items():
        setattr(record, key, value)
    db.add(AuditLog(
        user_id=current_user.id, organization_id=record.organization_id,
        action="update", entity_type="work_schedule", entity_id=str(record.id),
        details=f"weekday={record.weekday} | {record.start_time}-{record.end_time} | employee={record.employee_id or 'organization'}",
    ))
    db.commit()
    db.refresh(record)
    return record


@router.delete("/{schedule_id}", response_model=WorkScheduleRead)
def deactivate_work_schedule(
    schedule_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    record = db.get(WorkSchedule, schedule_id)
    if record is None:
        raise HTTPException(status_code=404, detail="جدول الدوام غير موجود")
    _scope(current_user, record.organization_id)
    if record.is_active:
        record.is_active = False
        db.add(AuditLog(
            user_id=current_user.id, organization_id=record.organization_id,
            action="deactivate", entity_type="work_schedule", entity_id=str(record.id),
            details=f"weekday={record.weekday} | {record.start_time}-{record.end_time}",
        ))
        db.commit()
        db.refresh(record)
    return record
