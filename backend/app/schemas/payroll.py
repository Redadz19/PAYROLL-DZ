from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class PayrollRuleSourceInput(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    issuing_authority: str = Field(min_length=2, max_length=180)
    legal_reference: str = Field(min_length=2, max_length=180)
    publication_date: date | None = None
    effective_date: date
    url: str | None = Field(default=None, max_length=1000)
    notes: str | None = None


class PayrollRuleSetCreate(BaseModel):
    organization_id: int | None = None
    code: str = Field(min_length=2, max_length=60)
    version: str = Field(min_length=1, max_length=40)
    name_ar: str = Field(min_length=2, max_length=180)
    effective_from: date
    effective_to: date | None = None
    currency: str = Field(default="DZD", min_length=3, max_length=3)
    calculation_config: dict[str, Any] = Field(default_factory=dict)
    legal_sources: list[PayrollRuleSourceInput] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError("تاريخ نهاية سريان القواعد يسبق تاريخ بدايتها")
        return self


class PayrollRuleSetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    organization_id: int | None
    code: str
    version: str
    name_ar: str
    effective_from: date
    effective_to: date | None
    status: str
    currency: str
    calculation_config: dict[str, Any]
    legal_sources: list[dict[str, Any]]
    verification_note: str | None
    created_by_user_id: int | None
    validated_by_user_id: int | None
    validated_at: datetime | None
    created_at: datetime
    updated_at: datetime


class PayrollRuleValidation(BaseModel):
    verification_note: str = Field(min_length=10, max_length=2000)
