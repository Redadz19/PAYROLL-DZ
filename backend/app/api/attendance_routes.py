"""Attendance records API with tenant isolation and audit history."""
from datetime import date, datetime, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.auth_dependencies import require_permissions
from app.db.models import AttendanceRecord, AuditLog, Employee, PayrollPeriod, PayrollRun, User, WorkCalendarException, WorkSchedule
from app.db.session import get_db
from app.schemas.attendance import (
    AttendanceRecordCreate, AttendanceRecordRead, AttendanceRecordUpdate, PunchInRequest, PunchOutRequest,
)

router = APIRouter(prefix="/attendance", tags=["attendance"])


def _check_access(user: User, organization_id: int) -> None:
    if not user.is_superuser and user.organization_id != organization_id:
        raise HTTPException(status_code=403, detail="لا يمكنك الوصول إلى بيانات مؤسسة أخرى")




def _ensure_period_unlocked(db: Session, record: AttendanceRecord) -> None:
    period = db.scalar(select(PayrollPeriod).where(
        PayrollPeriod.organization_id == record.organization_id,
        PayrollPeriod.period_start <= record.work_date,
        PayrollPeriod.period_end >= record.work_date,
    ))
    if period is None:
        return
    if period.status != "open":
        raise HTTPException(status_code=409, detail="لا يمكن تعديل الساعات بعد إقفال دورة الأجور")
    finalized = db.scalar(select(PayrollRun.id).where(
        PayrollRun.period_id == period.id,
        PayrollRun.status.in_({"approved", "closed"}),
    ).limit(1))
    if finalized is not None:
        raise HTTPException(status_code=409, detail="لا يمكن تعديل الساعات بعد اعتماد كشف الأجور")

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
        details=f"{record.work_date.isoformat()} | {record.status} | in={record.check_in_time} | out={record.check_out_time} | late={record.late_minutes} | early={record.early_leave_minutes} | absence_days={record.absence_days}",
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
    if record.overtime_approved and set(values).intersection({"overtime_hours", "worked_hours", "check_in_time", "check_out_time", "status"}):
        raise HTTPException(status_code=409, detail="الساعات الإضافية معتمدة؛ أعد فتح مراجعتها قبل تعديل سجل الحضور")
    if set(values).intersection({"overtime_hours", "worked_hours", "check_in_time", "check_out_time"}):
        _ensure_period_unlocked(db, record)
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
    if record.overtime_approved:
        raise HTTPException(status_code=409, detail="لا يمكن حذف سجل يتضمن ساعات إضافية معتمدة")
    _ensure_period_unlocked(db, record)
    _audit(db, current_user, record, "delete")
    db.delete(record)
    db.commit()
    return None




@router.post("/records/{record_id}/approve-overtime", response_model=AttendanceRecordRead)
def approve_overtime(record_id: int, db: Session = Depends(get_db), current_user: User = Depends(require_permissions("hr:write"))):
    record = db.get(AttendanceRecord, record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="سجل الحضور غير موجود")
    _check_access(current_user, record.organization_id)
    _ensure_period_unlocked(db, record)
    if record.overtime_hours <= Decimal("0"):
        raise HTTPException(status_code=422, detail="لا توجد ساعات إضافية موجبة لاعتمادها")
    if record.overtime_approved:
        raise HTTPException(status_code=409, detail="الساعات الإضافية معتمدة مسبقاً")
    record.overtime_approved = True
    record.overtime_approved_by_user_id = current_user.id
    record.overtime_approved_at = datetime.now().astimezone()
    _audit(db, current_user, record, "approve_overtime")
    db.commit()
    db.refresh(record)
    return record


@router.post("/records/{record_id}/reopen-overtime", response_model=AttendanceRecordRead)
def reopen_overtime(record_id: int, db: Session = Depends(get_db), current_user: User = Depends(require_permissions("hr:write"))):
    record = db.get(AttendanceRecord, record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="سجل الحضور غير موجود")
    _check_access(current_user, record.organization_id)
    _ensure_period_unlocked(db, record)
    if not record.overtime_approved:
        raise HTTPException(status_code=409, detail="الساعات الإضافية ليست معتمدة")
    record.overtime_approved = False
    record.overtime_approved_by_user_id = None
    record.overtime_approved_at = None
    _audit(db, current_user, record, "reopen_overtime")
    db.commit()
    db.refresh(record)
    return record


def _effective_schedule(db: Session, organization_id: int, employee_id: int, work_date: date):
    organization_exception = db.scalar(select(WorkCalendarException).where(
        WorkCalendarException.organization_id == organization_id,
        WorkCalendarException.exception_date == work_date,
    ))
    national_exception = db.scalar(select(WorkCalendarException).where(
        WorkCalendarException.organization_id.is_(None),
        WorkCalendarException.exception_date == work_date,
    ))
    effective_exception = organization_exception or national_exception
    if effective_exception is not None and effective_exception.day_type == "holiday":
        return None
    common = (
        WorkSchedule.organization_id == organization_id,
        WorkSchedule.weekday == work_date.weekday(),
        WorkSchedule.is_active.is_(True),
        WorkSchedule.effective_from <= work_date,
        (WorkSchedule.effective_to.is_(None) | (WorkSchedule.effective_to >= work_date)),
    )
    specific = db.scalar(select(WorkSchedule).where(*common, WorkSchedule.employee_id == employee_id)
                          .order_by(WorkSchedule.effective_from.desc()).limit(1))
    if specific is not None:
        return specific
    return db.scalar(select(WorkSchedule).where(*common, WorkSchedule.employee_id.is_(None))
                     .order_by(WorkSchedule.effective_from.desc()).limit(1))


@router.post("/punch-in", response_model=AttendanceRecordRead, status_code=status.HTTP_201_CREATED)
def punch_in(
    payload: PunchInRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    employee = db.get(Employee, payload.employee_id)
    if employee is None:
        raise HTTPException(status_code=404, detail="الموظف غير موجود")
    _check_access(current_user, employee.organization_id)
    record = db.scalar(select(AttendanceRecord).where(
        AttendanceRecord.employee_id == employee.id,
        AttendanceRecord.work_date == payload.work_date,
    ))
    if record is not None:
        if record.check_in_time is not None:
            raise HTTPException(status_code=409, detail="تم تسجيل الدخول لهذا الموظف في هذا اليوم")
        if record.status in {"absent", "partial_absence", "sick_leave", "annual_leave", "other_leave", "rest_day", "holiday"}:
            raise HTTPException(status_code=409, detail="لا يمكن تسجيل الدخول على سجل غياب أو عطلة قائم")
        record.check_in_time = payload.check_in_time
        record.status = "present"
        record.entered_by_user_id = current_user.id
    else:
        record = AttendanceRecord(
            organization_id=employee.organization_id, employee_id=employee.id,
            work_date=payload.work_date, status="present",
            check_in_time=payload.check_in_time, entered_by_user_id=current_user.id,
        )
        db.add(record)
    schedule = _effective_schedule(db, employee.organization_id, employee.id, payload.work_date)
    if schedule:
        start = datetime.combine(payload.work_date, schedule.start_time)
        actual = datetime.combine(payload.work_date, payload.check_in_time)
        allowed = start + timedelta(minutes=schedule.grace_period_minutes)
        record.late_minutes = max(0, int((actual - allowed).total_seconds() // 60))
    db.flush()
    _audit(db, current_user, record, "punch_in")
    db.commit()
    db.refresh(record)
    return record


@router.post("/records/{record_id}/punch-out", response_model=AttendanceRecordRead)
def punch_out(
    record_id: int,
    payload: PunchOutRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    record = db.get(AttendanceRecord, record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="سجل الحضور غير موجود")
    _check_access(current_user, record.organization_id)
    if record.overtime_approved:
        raise HTTPException(status_code=409, detail="أعد فتح اعتماد الساعات الإضافية قبل تعديل تسجيل الخروج")
    if record.check_in_time is None:
        raise HTTPException(status_code=409, detail="لا يمكن تسجيل الخروج قبل تسجيل الدخول")
    if record.check_out_time is not None:
        raise HTTPException(status_code=409, detail="تم تسجيل الخروج مسبقاً لهذا اليوم")
    if payload.check_out_time <= record.check_in_time:
        raise HTTPException(status_code=422, detail="وقت الخروج يجب أن يكون بعد وقت الدخول")
    record.check_out_time = payload.check_out_time
    schedule = _effective_schedule(db, record.organization_id, record.employee_id, record.work_date)
    start = datetime.combine(record.work_date, record.check_in_time)
    finish = datetime.combine(record.work_date, payload.check_out_time)
    gross_minutes = int((finish - start).total_seconds() // 60)
    break_minutes = schedule.break_minutes if schedule else 0
    record.worked_hours = Decimal(max(0, gross_minutes - break_minutes)) / Decimal("60")
    if schedule:
        scheduled_end = datetime.combine(record.work_date, schedule.end_time)
        record.early_leave_minutes = max(0, int((scheduled_end - finish).total_seconds() // 60))
        record.overtime_hours = Decimal(max(0, int((finish - scheduled_end).total_seconds() // 60))) / Decimal("60")
    db.flush()
    _audit(db, current_user, record, "punch_out")
    db.commit()
    db.refresh(record)
    return record
