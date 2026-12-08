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


class PayrollRuleSetModuleClone(BaseModel):
    version: str = Field(min_length=1, max_length=40)
    effective_from: date
    effective_to: date | None = None
    enable_social_security: bool
    enable_income_tax: bool

    @model_validator(mode="after")
    def validate_dates(self):
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError("تاريخ نهاية سريان القواعد يسبق تاريخ بدايتها")
        return self


class PayrollRuleValidation(BaseModel):
    verification_note: str = Field(min_length=10, max_length=2000)


from decimal import Decimal
from pydantic import field_validator


class PayComponentCreate(BaseModel):
    organization_id: int
    code: str = Field(min_length=1, max_length=50)
    name_ar: str = Field(min_length=2, max_length=180)
    name_fr: str | None = Field(default=None, max_length=180)
    kind: str = Field(pattern="^(earning|employee_deduction|employer_charge)$")
    taxable_for_irg: bool = False
    subject_to_social_security: bool = False

    @model_validator(mode="after")
    def validate_component_flags(self):
        if self.kind != "earning" and (self.taxable_for_irg or self.subject_to_social_security):
            raise ValueError("خصائص الوعاء الضريبي والاجتماعي تخص عناصر الاستحقاق فقط")
        return self


class PayComponentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    organization_id: int
    code: str
    name_ar: str
    name_fr: str | None
    kind: str
    taxable_for_irg: bool
    subject_to_social_security: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime


class EmployeePayComponentCreate(BaseModel):
    pay_component_id: int
    amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    effective_from: date
    effective_to: date | None = None
    notes: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError("تاريخ نهاية عنصر الأجر يسبق تاريخ بدايته")
        return self


class EmployeePayComponentClose(BaseModel):
    effective_to: date


class EmployeePayComponentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    employee_id: int
    pay_component_id: int
    amount: Decimal
    effective_from: date
    effective_to: date | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class PayrollPreviewLine(BaseModel):
    component_code: str
    component_name: str
    kind: str
    amount: Decimal
    taxable_for_irg: bool
    subject_to_social_security: bool


class PayrollAttendanceSummary(BaseModel):
    records_count: int
    worked_hours: Decimal
    approved_overtime_hours: Decimal
    pending_overtime_hours: Decimal
    late_minutes: int
    early_leave_minutes: int
    paid_absence_days: Decimal
    unpaid_absence_days: Decimal
    approved_paid_leaves_count: int
    approved_unpaid_leaves_count: int


class PayrollPreviewRead(BaseModel):
    employee_id: int
    employee_code: str
    employee_name: str
    period_start: date
    period_end: date
    rule_set_id: int
    rules_code: str
    rules_version: str
    currency: str
    items: list[PayrollPreviewLine]
    attendance_summary: PayrollAttendanceSummary
    gross_earnings: Decimal
    taxable_earnings: Decimal
    social_security_base: Decimal
    employee_social_contribution: Decimal
    employer_social_contribution: Decimal
    taxable_base: Decimal
    income_tax_before_relief: Decimal
    income_tax_relief: Decimal
    income_tax: Decimal
    other_employee_deductions: Decimal
    employer_extra_charges: Decimal
    net_payable: Decimal
    total_employer_cost: Decimal


class PayrollPeriodCreate(BaseModel):
    organization_id: int
    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)


class PayrollPeriodRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    organization_id: int
    year: int
    month: int
    period_start: date
    period_end: date
    status: str
    created_by_user_id: int | None
    closed_by_user_id: int | None
    closed_at: datetime | None
    created_at: datetime


class PayrollRunCreate(BaseModel):
    rule_set_id: int


class PayrollRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    period_id: int
    rule_set_id: int
    sequence: int
    status: str
    rule_snapshot: dict[str, Any]
    totals_snapshot: dict[str, Any]
    created_by_user_id: int | None
    calculated_at: datetime | None
    approved_by_user_id: int | None
    approved_at: datetime | None
    closed_by_user_id: int | None
    closed_at: datetime | None
    created_at: datetime


class PayslipRead(BaseModel):
    id: int
    payroll_run_id: int
    employee_id: int
    employee_code_snapshot: str
    employee_name_snapshot: str
    period_start: date
    period_end: date
    currency: str
    rules_code_snapshot: str
    rules_version_snapshot: str
    calculation_snapshot: dict[str, Any]
    attendance_snapshot: list[dict[str, Any]] = Field(default_factory=list)
    calendar_snapshot: list[dict[str, Any]] = Field(default_factory=list)
    totals_snapshot: dict[str, Any]
    lines: list[dict[str, Any]] = Field(default_factory=list)
