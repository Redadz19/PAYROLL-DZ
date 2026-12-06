from datetime import date, datetime, time
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


AttendanceStatus = Literal[
    "present", "absent", "partial_absence", "sick_leave",
    "annual_leave", "other_leave", "rest_day", "holiday",
]


class AttendanceRecordCreate(BaseModel):
    employee_id: int
    work_date: date
    status: AttendanceStatus
    check_in_time: time | None = None
    check_out_time: time | None = None
    worked_hours: Decimal = Field(default=Decimal("0"), ge=0, le=24, max_digits=6, decimal_places=2)
    overtime_hours: Decimal = Field(default=Decimal("0"), ge=0, le=24, max_digits=6, decimal_places=2)
    absence_days: Decimal = Field(default=Decimal("0"), ge=0, le=1, max_digits=3, decimal_places=1)
    is_paid_absence: bool = True
    notes: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_absence(self):
        if self.absence_days not in (Decimal("0"), Decimal("0.5"), Decimal("1")):
            raise ValueError("قيمة الغياب يجب أن تكون 0 أو 0.5 أو 1")
        if self.absence_days > 0 and self.status not in {"absent", "partial_absence"}:
            raise ValueError("أيام الغياب لا تسجل إلا لحالة غياب كلي أو جزئي")
        if self.status == "absent" and self.absence_days != Decimal("1"):
            raise ValueError("حالة الغياب الكامل تتطلب يوماً كاملاً")
        if self.status == "partial_absence" and self.absence_days != Decimal("0.5"):
            raise ValueError("الغياب الجزئي يساوي نصف يوم في هذا الإصدار")
        if self.check_in_time and self.check_out_time and self.check_out_time <= self.check_in_time:
            raise ValueError("وقت الخروج يجب أن يكون بعد وقت الدخول")
        return self


class AttendanceRecordUpdate(BaseModel):
    status: AttendanceStatus | None = None
    check_in_time: time | None = None
    check_out_time: time | None = None
    worked_hours: Decimal | None = Field(default=None, ge=0, le=24, max_digits=6, decimal_places=2)
    overtime_hours: Decimal | None = Field(default=None, ge=0, le=24, max_digits=6, decimal_places=2)
    absence_days: Decimal | None = Field(default=None, ge=0, le=1, max_digits=3, decimal_places=1)
    is_paid_absence: bool | None = None
    notes: str | None = Field(default=None, max_length=500)


class AttendanceRecordRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    organization_id: int
    employee_id: int
    work_date: date
    status: str
    check_in_time: time | None
    check_out_time: time | None
    late_minutes: int
    early_leave_minutes: int
    worked_hours: Decimal
    overtime_hours: Decimal
    overtime_approved: bool
    overtime_approved_by_user_id: int | None
    overtime_approved_at: datetime | None
    absence_days: Decimal
    is_paid_absence: bool
    notes: str | None
    entered_by_user_id: int | None
    created_at: datetime
    updated_at: datetime


class WorkScheduleCreate(BaseModel):
    organization_id: int
    employee_id: int | None = None
    weekday: int = Field(ge=0, le=6)
    start_time: time
    end_time: time
    break_minutes: int = Field(default=0, ge=0, le=600)
    grace_period_minutes: int = Field(default=0, ge=0, le=240)
    effective_from: date
    effective_to: date | None = None

    @model_validator(mode="after")
    def validate_schedule(self):
        if self.end_time <= self.start_time:
            raise ValueError("وقت نهاية الدوام يجب أن يكون بعد بدايته")
        if self.effective_to and self.effective_to < self.effective_from:
            raise ValueError("تاريخ نهاية سريان الجدول يسبق بدايته")
        return self


class WorkScheduleRead(WorkScheduleCreate):
    model_config = ConfigDict(from_attributes=True)
    id: int
    is_active: bool
    created_at: datetime
    updated_at: datetime


class PunchInRequest(BaseModel):
    employee_id: int
    work_date: date
    check_in_time: time


class PunchOutRequest(BaseModel):
    check_out_time: time


class WorkScheduleUpdate(BaseModel):
    employee_id: int | None = None
    weekday: int | None = Field(default=None, ge=0, le=6)
    start_time: time | None = None
    end_time: time | None = None
    break_minutes: int | None = Field(default=None, ge=0, le=600)
    grace_period_minutes: int | None = Field(default=None, ge=0, le=240)
    effective_from: date | None = None
    effective_to: date | None = None

    @model_validator(mode="after")
    def validate_schedule(self):
        if self.start_time is not None and self.end_time is not None and self.end_time <= self.start_time:
            raise ValueError("وقت نهاية الدوام يجب أن يكون بعد بدايته")
        if self.effective_from is not None and self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError("تاريخ نهاية سريان الجدول يسبق بدايته")
        return self
