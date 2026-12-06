from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


LeaveType = Literal["annual", "sick", "exceptional", "maternity", "paternity", "unpaid", "other"]


class LeaveRequestCreate(BaseModel):
    employee_id: int
    leave_type: LeaveType
    start_date: date
    end_date: date
    requested_days: Decimal = Field(gt=0, le=366, max_digits=6, decimal_places=2)
    is_paid: bool = True
    reason: str = Field(min_length=3, max_length=1000)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.end_date < self.start_date:
            raise ValueError("تاريخ نهاية الرخصة يسبق تاريخ بدايتها")
        if self.requested_days > Decimal((self.end_date - self.start_date).days + 1):
            raise ValueError("عدد أيام الرخصة يتجاوز المدة التقويمية المحددة")
        return self


class LeaveDecision(BaseModel):
    decision_note: str | None = Field(default=None, max_length=1000)


class LeaveRequestRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    organization_id: int
    employee_id: int
    leave_type: str
    start_date: date
    end_date: date
    requested_days: Decimal
    is_paid: bool
    reason: str
    status: str
    decision_note: str | None
    requested_by_user_id: int | None
    decided_by_user_id: int | None
    decided_at: datetime | None
    created_at: datetime
    updated_at: datetime
