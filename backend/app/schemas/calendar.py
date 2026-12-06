from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, Field, model_validator


class WorkCalendarExceptionCreate(BaseModel):
    organization_id: int | None = None
    exception_date: date
    day_type: str = Field(default="holiday", pattern="^(holiday|working_day)$")
    name_ar: str = Field(min_length=2, max_length=180)
    name_fr: str | None = Field(default=None, max_length=180)
    source_reference: str | None = Field(default=None, max_length=300)
    notes: str | None = None


class WorkCalendarExceptionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    organization_id: int | None
    exception_date: date
    day_type: str
    name_ar: str
    name_fr: str | None
    source_reference: str | None
    notes: str | None
    created_by_user_id: int | None
    created_at: datetime
    updated_at: datetime
