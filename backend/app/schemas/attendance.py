from datetime import date, datetime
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
        return self


class AttendanceRecordUpdate(BaseModel):
    status: AttendanceStatus | None = None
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
    worked_hours: Decimal
    overtime_hours: Decimal
    absence_days: Decimal
    is_paid_absence: bool
    notes: str | None
    entered_by_user_id: int | None
    created_at: datetime
    updated_at: datetime
