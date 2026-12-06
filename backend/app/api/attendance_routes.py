"""Attendance records API with tenant isolation and audit history."""
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.auth_dependencies import require_permissions
from app.db.models import AttendanceRecord, AuditLog, Employee, User
from app.db.session import get_db
from app.schemas.attendance import (
    AttendanceRecordCreate, AttendanceRecordRead, AttendanceRecordUpdate,
)

router = APIRouter(prefix="/attendance", tags=["attendance"])


def _check_access(user: User, organization_id: int) -> None:
    if not user.is_superuser and user.organization_id != organization_id:
        raise HTTPException(status_code=403, detail="لا يمكنك الوصول إلى بيانات مؤسسة أخرى")


def _validate_values(status_value: str, absence_days: Decimal) -> None:
    if absence_days not in (Decimal("0"), Decimal("0.5"), Decimal("1")):
        raise HTTPException(status_code=422, detail="قيمة الغياب يجب أن تكون 0 أو 0.5 أو 1")
    if absence_days > 0 and status_value not in {"absent", "partial_absence"}:
        raise HTTPException(status_code=422, detail="أيام الغياب لا تسجل إلا لحالة غياب كلي أو جزئي")
    if status_value == "absent" and absence_days != Decimal("1"):
        raise HTTPException(status_code=422, detail="حالة الغياب الكامل تتطلب يوماً كاملاً")
    if status_value == "partial_absence" and absence_days != Decimal("0.5"):
        raise HTTPException(status_code=422, detail="الغياب الجزئي يساوي نصف يوم في هذا الإصدار")


def _audit(db: Session, user: User, record: AttendanceRecord, action: str) -> None:
    db.add(AuditLog(
        user_id=user.id, organization_id=record.organization_id,
        action=action, entity_type="attendance_record",
        entity_id=str(record.id),
        details=f"{record.work_date.isoformat()} | {record.status} | absence_days={record.absence_days}",
    ))


@router.post("/records", response_model=AttendanceRecordRead, status_code=status.HTTP_201_CREATED)
def create_attendance_record(
    payload: AttendanceRecordCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    employee = db.get(Employee, payload.employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="الموظف غير موجود")
    _check_access(current_user, employee.organization_id)
    record = AttendanceRecord(
        organization_id=employee.organization_id,
        employee_id=employee.id,
        work_date=payload.work_date,
        status=payload.status,
        worked_hours=payload.worked_hours,
        overtime_hours=payload.overtime_hours,
        absence_days=payload.absence_days,
        is_paid_absence=payload.is_paid_absence,
        notes=payload.notes,
        entered_by_user_id=current_user.id,
    )
    db.add(record)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="يوجد سجل حضور لهذا الموظف في هذا التاريخ") from exc
    _audit(db, current_user, record, "create")
    db.commit()
    db.refresh(record)
    return record


@router.get("/records", response_model=list[AttendanceRecordRead])
def list_attendance_records(
    organization_id: int,
    date_from: date = Query(...),
    date_to: date = Query(...),
    employee_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:read")),
):
    _check_access(current_user, organization_id)
    if date_to < date_from:
        raise HTTPException(status_code=422, detail="نهاية الفترة تسبق بدايتها")
    query = select(AttendanceRecord).where(
        AttendanceRecord.organization_id == organization_id,
        AttendanceRecord.work_date >= date_from,
        AttendanceRecord.work_date <= date_to,
    )
    if employee_id is not None:
        query = query.where(AttendanceRecord.employee_id == employee_id)
    return db.scalars(query.order_by(AttendanceRecord.work_date, AttendanceRecord.employee_id).limit(5000)).all()


@router.patch("/records/{record_id}", response_model=AttendanceRecordRead)
def update_attendance_record(
    record_id: int,
    payload: AttendanceRecordUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    record = db.get(AttendanceRecord, record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="سجل الحضور غير موجود")
    _check_access(current_user, record.organization_id)
    values = payload.model_dump(exclude_unset=True)
    new_status = values.get("status", record.status)
    new_absence = values.get("absence_days", record.absence_days)
    _validate_values(new_status, new_absence)
    for key, value in values.items():
        setattr(record, key, value)
    _audit(db, current_user, record, "update")
    db.commit()
    db.refresh(record)
    return record


@router.delete("/records/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_attendance_record(
    record_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    record = db.get(AttendanceRecord, record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="سجل الحضور غير موجود")
    _check_access(current_user, record.organization_id)
    _audit(db, current_user, record, "delete")
    db.delete(record)
    db.commit()
    return None
