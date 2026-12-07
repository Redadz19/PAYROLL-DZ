"""Vendor-neutral CSV/XLSX attendance import with preview-before-commit."""
import csv
import io
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from openpyxl import load_workbook

from app.api.auth_dependencies import require_permissions
from app.db.models import AttendanceRecord, AuditLog, Employee, PayrollPeriod, PayrollRun, User, WorkCalendarException, WorkSchedule
from app.db.session import get_db

router = APIRouter(prefix="/attendance/import", tags=["attendance-import"])
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_ROWS = 5000
VALID_STATUSES = {"present", "absent", "partial_absence", "sick_leave", "annual_leave", "other_leave", "rest_day", "holiday"}


def _access(user: User, organization_id: int) -> None:
    if not user.is_superuser and user.organization_id != organization_id:
        raise HTTPException(status_code=403, detail="لا يمكنك الوصول إلى بيانات مؤسسة أخرى")


def _parse_date(value) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value).strip())


def _parse_time(value):
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.time().replace(microsecond=0)
    if isinstance(value, time):
        return value.replace(microsecond=0)
    return time.fromisoformat(str(value).strip())


def _read_rows(filename: str, raw: bytes):
    suffix = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if suffix == "csv":
        text = raw.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise ValueError("ملف CSV لا يحتوي على صف عناوين")
        return [{str(k or "").strip().lower(): v for k, v in row.items()} for row in reader]
    if suffix in {"xlsx", "xlsm"}:
        workbook = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        sheet = workbook.active
        values = sheet.iter_rows(values_only=True)
        headers = next(values, None)
        if not headers:
            raise ValueError("ملف Excel فارغ")
        keys = [str(value or "").strip().lower() for value in headers]
        rows = [dict(zip(keys, row)) for row in values if any(value is not None for value in row)]
        workbook.close()
        return rows
    raise ValueError("الصيغ المدعومة: CSV وXLSX")


def _schedule(db: Session, org_id: int, employee_id: int, day: date):
    org_exception = db.scalar(select(WorkCalendarException).where(
        WorkCalendarException.organization_id == org_id,
        WorkCalendarException.exception_date == day,
    ))
    national_exception = db.scalar(select(WorkCalendarException).where(
        WorkCalendarException.organization_id.is_(None),
        WorkCalendarException.exception_date == day,
    ))
    if (org_exception or national_exception) and (org_exception or national_exception).day_type == "holiday":
        return None
    common = (
        WorkSchedule.organization_id == org_id,
        WorkSchedule.weekday == day.weekday(),
        WorkSchedule.is_active.is_(True),
        WorkSchedule.effective_from <= day,
        (WorkSchedule.effective_to.is_(None) | (WorkSchedule.effective_to >= day)),
    )
    return db.scalar(select(WorkSchedule).where(*common, WorkSchedule.employee_id == employee_id)
                     .order_by(WorkSchedule.effective_from.desc()).limit(1)) or db.scalar(
        select(WorkSchedule).where(*common, WorkSchedule.employee_id.is_(None))
        .order_by(WorkSchedule.effective_from.desc()).limit(1)
    )


def _ensure_unlocked(db: Session, org_id: int, day: date):
    period = db.scalar(select(PayrollPeriod).where(
        PayrollPeriod.organization_id == org_id,
        PayrollPeriod.period_start <= day,
        PayrollPeriod.period_end >= day,
    ))
    if period is None:
        return
    if period.status != "open":
        raise ValueError("الفترة مرتبطة بدورة أجور مقفلة")
    finalized = db.scalar(select(PayrollRun.id).where(
        PayrollRun.period_id == period.id,
        PayrollRun.status.in_({"approved", "closed"}),
    ).limit(1))
    if finalized is not None:
        raise ValueError("الفترة مرتبطة بكشف أجور معتمد")


class ImportRow(BaseModel):
    employee_id: int
    employee_code: str
    work_date: date
    check_in_time: time | None = None
    check_out_time: time | None = None
    status: str = "present"
    absence_days: Decimal = Field(default=Decimal("0"), ge=0, le=1)
    is_paid_absence: bool = True
    notes: str | None = Field(default=None, max_length=500)


class ImportCommit(BaseModel):
    organization_id: int
    rows: list[ImportRow] = Field(min_length=1, max_length=MAX_ROWS)


@router.post("/preview")
async def preview_attendance_import(
    organization_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    _access(current_user, organization_id)
    raw = await file.read(MAX_FILE_BYTES + 1)
    if len(raw) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="حجم الملف يتجاوز 10 ميغابايت")
    try:
        source_rows = _read_rows(file.filename or "", raw)
    except (ValueError, UnicodeDecodeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if len(source_rows) > MAX_ROWS:
        raise HTTPException(status_code=422, detail=f"الحد الأقصى {MAX_ROWS} سجل في الملف")
    employees = db.scalars(select(Employee).where(Employee.organization_id == organization_id)).all()
    by_code = {employee.employee_code.strip().casefold(): employee for employee in employees}
    normalized, seen, output = [], set(), []
    for index, source in enumerate(source_rows, start=2):
        code = str(source.get("employee_code") or source.get("code") or "").strip()
        item = {"row_number": index, "employee_code": code, "employee_id": None,
                "employee_name": None, "work_date": None, "check_in_time": None,
                "check_out_time": None, "status": "present", "existing": False,
                "valid": False, "error": None}
        try:
            employee = by_code.get(code.casefold())
            if not code or employee is None:
                raise ValueError("رمز الموظف غير معروف في هذه المؤسسة")
            day = _parse_date(source.get("work_date") or source.get("date"))
            check_in = _parse_time(source.get("check_in_time") or source.get("check_in"))
            check_out = _parse_time(source.get("check_out_time") or source.get("check_out"))
            status_value = str(source.get("status") or "present").strip().lower()
            if status_value not in VALID_STATUSES:
                raise ValueError("حالة الحضور غير معروفة")
            absence_raw = source.get("absence_days")
            default_absence = "1" if status_value == "absent" else "0.5" if status_value == "partial_absence" else "0"
            absence_days = Decimal(str(default_absence if absence_raw in (None, "") else absence_raw))
            if absence_days not in (Decimal("0"), Decimal("0.5"), Decimal("1")):
                raise ValueError("أيام الغياب يجب أن تكون 0 أو 0.5 أو 1")
            if status_value == "absent" and absence_days != 1 or status_value == "partial_absence" and absence_days != Decimal("0.5"):
                raise ValueError("قيمة أيام الغياب لا تطابق الحالة")
            if absence_days > 0 and status_value not in {"absent", "partial_absence"}:
                raise ValueError("أيام الغياب لا تسجل إلا للغياب الكلي أو الجزئي")
            if check_out and not check_in:
                raise ValueError("وقت الخروج يتطلب وقت دخول")
            if check_in and check_out and check_out <= check_in:
                raise ValueError("وقت الخروج يجب أن يكون بعد وقت الدخول")
            key = (employee.id, day)
            if key in seen:
                raise ValueError("السجل مكرر داخل الملف")
            seen.add(key)
            existing = db.scalar(select(AttendanceRecord.id).where(
                AttendanceRecord.organization_id == organization_id,
                AttendanceRecord.employee_id == employee.id,
                AttendanceRecord.work_date == day,
            )) is not None
            if existing:
                raise ValueError("يوجد سجل حضور محفوظ لهذا الموظف في هذا التاريخ")
            _ensure_unlocked(db, organization_id, day)
            item.update(employee_id=employee.id, employee_name=f"{employee.first_name_ar} {employee.last_name_ar}",
                        work_date=day.isoformat(), check_in_time=check_in.isoformat() if check_in else None,
                        check_out_time=check_out.isoformat() if check_out else None, status=status_value,
                        existing=False, valid=True, absence_days=str(absence_days),
                        is_paid_absence=str(source.get("is_paid_absence", "true")).strip().lower() not in {"false", "0", "no"})
            normalized.append({
                "employee_id": employee.id, "employee_code": code, "work_date": day.isoformat(),
                "check_in_time": check_in.isoformat() if check_in else None,
                "check_out_time": check_out.isoformat() if check_out else None,
                "status": status_value, "absence_days": str(absence_days),
                "is_paid_absence": item["is_paid_absence"],
                "notes": str(source.get("notes") or "")[:500] or None,
            })
        except (ValueError, TypeError, InvalidOperation, OverflowError) as exc:
            item["error"] = str(exc) or "بيانات غير صالحة"
        output.append(item)
    return {"organization_id": organization_id, "total": len(output),
            "valid_count": len(normalized), "invalid_count": len(output) - len(normalized),
            "rows": output, "valid_rows": normalized}


@router.post("/commit")
def commit_attendance_import(
    payload: ImportCommit,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:write")),
):
    _access(current_user, payload.organization_id)
    keys, records = set(), []
    for row in payload.rows:
        employee = db.get(Employee, row.employee_id)
        if employee is None or employee.organization_id != payload.organization_id or employee.employee_code.strip().casefold() != row.employee_code.strip().casefold():
            raise HTTPException(status_code=422, detail="بيانات الموظف لا تطابق المؤسسة أو رمز الموظف")
        key = (row.employee_id, row.work_date)
        if key in keys:
            raise HTTPException(status_code=422, detail="توجد سجلات مكررة في طلب الاستيراد")
        keys.add(key)
        if db.scalar(select(AttendanceRecord.id).where(
            AttendanceRecord.organization_id == payload.organization_id,
            AttendanceRecord.employee_id == row.employee_id,
            AttendanceRecord.work_date == row.work_date,
        )) is not None:
            raise HTTPException(status_code=409, detail=f"يوجد سجل محفوظ مسبقاً للموظف {row.employee_code} بتاريخ {row.work_date}")
        try:
            _ensure_unlocked(db, payload.organization_id, row.work_date)
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if row.status not in VALID_STATUSES:
            raise HTTPException(status_code=422, detail="حالة حضور غير صالحة")
        if row.absence_days not in (Decimal("0"), Decimal("0.5"), Decimal("1")):
            raise HTTPException(status_code=422, detail="قيمة الغياب غير صالحة")
        if row.absence_days > 0 and row.status not in {"absent", "partial_absence"}:
            raise HTTPException(status_code=422, detail="أيام الغياب لا تطابق الحالة")
        if row.status == "absent" and row.absence_days != 1 or row.status == "partial_absence" and row.absence_days != Decimal("0.5"):
            raise HTTPException(status_code=422, detail="أيام الغياب لا تطابق الحالة")
        if row.check_out_time and (not row.check_in_time or row.check_out_time <= row.check_in_time):
            raise HTTPException(status_code=422, detail="توقيت الدخول والخروج غير صالح")
        schedule = _schedule(db, payload.organization_id, employee.id, row.work_date)
        worked_hours, overtime_hours, late, early = Decimal("0"), Decimal("0"), 0, 0
        if row.check_in_time and schedule:
            scheduled_start = datetime.combine(row.work_date, schedule.start_time)
            actual_start = datetime.combine(row.work_date, row.check_in_time)
            late = max(0, int((actual_start - (scheduled_start + timedelta(minutes=schedule.grace_period_minutes))).total_seconds() // 60))
        if row.check_in_time and row.check_out_time:
            start = datetime.combine(row.work_date, row.check_in_time)
            finish = datetime.combine(row.work_date, row.check_out_time)
            break_minutes = schedule.break_minutes if schedule else 0
            worked_hours = Decimal(max(0, int((finish - start).total_seconds() // 60) - break_minutes)) / Decimal("60")
            if schedule:
                scheduled_end = datetime.combine(row.work_date, schedule.end_time)
                early = max(0, int((scheduled_end - finish).total_seconds() // 60))
                overtime_hours = Decimal(max(0, int((finish - scheduled_end).total_seconds() // 60))) / Decimal("60")
        record = AttendanceRecord(
            organization_id=payload.organization_id, employee_id=employee.id, work_date=row.work_date,
            status=row.status, check_in_time=row.check_in_time, check_out_time=row.check_out_time,
            late_minutes=late, early_leave_minutes=early, worked_hours=worked_hours,
            overtime_hours=overtime_hours, overtime_approved=False, absence_days=row.absence_days,
            is_paid_absence=row.is_paid_absence, notes=row.notes, entered_by_user_id=current_user.id,
        )
        records.append(record)
    try:
        db.add_all(records)
        db.flush()
        for record in records:
            db.add(AuditLog(
                user_id=current_user.id, organization_id=payload.organization_id,
                action="import", entity_type="attendance_record", entity_id=str(record.id),
                details=f"attendance import | {record.work_date.isoformat()} | employee={record.employee_id}",
            ))
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="تعارض في السجلات: يوجد حضور محفوظ لنفس الموظف والتاريخ") from exc
    return {"created_count": len(records), "message": "تم استيراد سجلات الحضور. الساعات الإضافية تنتظر الاعتماد."}


@router.get("/template")
def download_attendance_template(
    organization_id: int,
    year: int,
    month: int,
    employee_id: int | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permissions("hr:read")),
):
    """Download a monthly Excel sheet prefilled with active employees and working dates."""
    from calendar import monthrange
    from io import BytesIO
    from fastapi.responses import StreamingResponse
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    _access(current_user, organization_id)
    if year < 2000 or year > 2100 or month < 1 or month > 12:
        raise HTTPException(status_code=422, detail="السنة أو الشهر غير صالح")

    employee_filters = [Employee.organization_id == organization_id, Employee.employment_status == "active"]
    if employee_id is not None:
        employee_filters.append(Employee.id == employee_id)
    employees = db.scalars(
        select(Employee).where(*employee_filters).order_by(Employee.employee_code.asc())
    ).all()
    if employee_id is not None and not employees:
        raise HTTPException(status_code=404, detail="الموظف غير موجود أو غير نشط في هذه المؤسسة")
    last_day = monthrange(year, month)[1]
    existing = {(employee_id, work_date) for employee_id, work_date in db.execute(
        select(AttendanceRecord.employee_id, AttendanceRecord.work_date).where(
            AttendanceRecord.organization_id == organization_id,
            AttendanceRecord.work_date >= date(year, month, 1),
            AttendanceRecord.work_date <= date(year, month, last_day),
        )
    ).all()}
    # Default workweek: Sunday–Thursday. Existing records are omitted to avoid duplicate imports.
    workdays = []
    for day_number in range(1, last_day + 1):
        workday = date(year, month, day_number)
        if workday.weekday() in (4, 5):
            continue
        try:
            _ensure_unlocked(db, organization_id, workday)
        except ValueError:
            continue
        workdays.append(workday)
    pending = [(employee, day) for employee in employees for day in workdays
               if (employee.id, day) not in existing]
    if len(pending) > MAX_ROWS:
        raise HTTPException(
            status_code=422,
            detail=f"النموذج يتضمن {len(pending)} سطراً؛ الحد الأقصى {MAX_ROWS}. نزّل النموذج على فترات أقصر.",
        )

    from openpyxl import Workbook
    book = Workbook()
    sheet = book.active
    sheet.title = "الحضور والغياب"
    headers = ["employee_code", "employee_name", "work_date", "check_in_time",
               "check_out_time", "status", "absence_days", "is_paid_absence", "notes"]
    sheet.append(headers)
    for employee, day in pending:
        sheet.append([
            employee.employee_code,
            f"{employee.first_name_ar or ''} {employee.last_name_ar or ''}".strip(),
            day.isoformat(), None, None, "present", 0, "true", None,
        ])
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    widths = [18, 30, 16, 18, 18, 20, 16, 18, 35]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1769AA")
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(horizontal="center", vertical="center")
    instructions = book.create_sheet("تعليمات")
    instructions.append(["تعليمات تعبئة نموذج الحضور والغياب"])
    instructions.append(["لا تحذف employee_code أو work_date أو تغيّر أسماء الأعمدة في الورقة الأولى."])
    instructions.append(["عدّل status إلى present أو absent أو partial_absence أو sick_leave أو annual_leave أو other_leave أو rest_day أو holiday."])
    instructions.append(["أدخل وقت الدخول والخروج بصيغة HH:MM، واتركهما فارغين عند عدم توفرهما."])
    instructions.append(["أيام الغياب: 1 للغياب الكامل، و0.5 لنصف يوم، و0 للحضور."])
    instructions.append(["is_paid_absence: true للغياب المدفوع أو false لغير المدفوع."])
    instructions.append(["السجلات الموجودة مسبقاً غير مدرجة في النموذج."])
    instructions.column_dimensions["A"].width = 110
    for cell in instructions["A"]:
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    instructions["A1"].font = Font(bold=True, color="FFFFFF")
    instructions["A1"].fill = PatternFill("solid", fgColor="1769AA")
    output = BytesIO()
    book.save(output)
    output.seek(0)
    filename = f"attendance-template-{year}-{month:02d}.xlsx"
    return StreamingResponse(
        output,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
