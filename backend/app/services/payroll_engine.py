"""Configurable payroll calculation core.

This module deliberately contains no Algerian statutory rates or tax brackets.
Those values must be supplied by an approved, dated PayrollRuleSet.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Literal

CENT = Decimal("0.01")
ZERO = Decimal("0")


def money(value: Decimal | str | int) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("المبلغ غير صالح") from exc
    if not result.is_finite():
        raise ValueError("يجب أن يكون المبلغ رقماً محدوداً")
    return result.quantize(CENT, rounding=ROUND_HALF_UP)


def percentage(value: Decimal) -> Decimal:
    value = Decimal(value)
    if not value.is_finite() or value < ZERO or value > Decimal("100"):
        raise ValueError("النسبة يجب أن تكون بين 0 و100")
    return value / Decimal("100")


@dataclass(frozen=True)
class TaxBracket:
    lower: Decimal
    upper: Decimal | None
    rate_percent: Decimal

    def __post_init__(self) -> None:
        if self.lower < ZERO:
            raise ValueError("حد الشريحة الأدنى لا يمكن أن يكون سالباً")
        if self.upper is not None and self.upper <= self.lower:
            raise ValueError("حد الشريحة الأعلى يجب أن يكون أكبر من الحد الأدنى")
        percentage(self.rate_percent)


@dataclass(frozen=True)
class PayrollRuleSet:
    code: str
    version: str
    effective_from: date
    effective_to: date | None
    employee_social_rate: Decimal
    employer_social_rate: Decimal
    social_security_ceiling: Decimal | None
    tax_brackets: tuple[TaxBracket, ...]
    deduct_employee_social_from_tax_base: bool = True
    taxable_base_deduction: Decimal = ZERO
    tax_relief_percent: Decimal = ZERO
    tax_relief_cap: Decimal | None = None
    enable_social_security: bool = True
    enable_income_tax: bool = True

    def __post_init__(self) -> None:
        if not self.code.strip() or not self.version.strip():
            raise ValueError("يجب تحديد رمز مجموعة القواعد وإصدارها")
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError("نهاية سريان القواعد تسبق بدايتها")
        percentage(self.employee_social_rate)
        percentage(self.employer_social_rate)
        percentage(self.tax_relief_percent)
        if self.social_security_ceiling is not None and self.social_security_ceiling < ZERO:
            raise ValueError("سقف الاشتراك لا يمكن أن يكون سالباً")
        if self.taxable_base_deduction < ZERO:
            raise ValueError("التخفيض من الوعاء الضريبي لا يمكن أن يكون سالباً")
        if self.tax_relief_cap is not None and self.tax_relief_cap < ZERO:
            raise ValueError("سقف التخفيض الضريبي لا يمكن أن يكون سالباً")
        if not self.tax_brackets:
            raise ValueError("يجب تعريف شرائح ضريبية صريحة")
        if self.tax_brackets[0].lower != ZERO:
            raise ValueError("يجب أن تبدأ الشرائح من الصفر")
        for index, bracket in enumerate(self.tax_brackets):
            if index < len(self.tax_brackets) - 1:
                next_bracket = self.tax_brackets[index + 1]
                if bracket.upper is None or bracket.upper != next_bracket.lower:
                    raise ValueError("شرائح الضريبة يجب أن تكون متصلة ومرتبة")
            elif bracket.upper is not None:
                raise ValueError("يجب أن تكون الشريحة الأخيرة مفتوحة النهاية")


@dataclass(frozen=True)
class PayItem:
    code: str
    label: str
    amount: Decimal
    kind: Literal["earning", "employee_deduction", "employer_charge"]
    taxable_for_irg: bool = False
    subject_to_social_security: bool = False

    def __post_init__(self) -> None:
        if not self.code.strip() or not self.label.strip():
            raise ValueError("كل عنصر أجر يحتاج رمزاً وتسمية")
        if money(self.amount) < ZERO:
            raise ValueError("مبالغ عناصر الأجر يجب أن تكون موجبة أو صفراً")
        if self.kind != "earning" and (self.taxable_for_irg or self.subject_to_social_security):
            raise ValueError("خصومات الموظف وأعباء المستخدم لا تدخل ضمن قواعد وعاء المنح")


@dataclass(frozen=True)
class PayrollInput:
    employee_id: int
    period_start: date
    period_end: date
    items: tuple[PayItem, ...]

    def __post_init__(self) -> None:
        if self.employee_id <= 0:
            raise ValueError("معرف الموظف غير صالح")
        if self.period_end < self.period_start:
            raise ValueError("نهاية فترة الأجر تسبق بدايتها")


@dataclass(frozen=True)
class PayrollResult:
    employee_id: int
    period_start: date
    period_end: date
    rules_code: str
    rules_version: str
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


def _progressive_tax(taxable_base: Decimal, brackets: tuple[TaxBracket, ...]) -> Decimal:
    tax = ZERO
    for bracket in brackets:
        if taxable_base <= bracket.lower:
            break
        upper = bracket.upper if bracket.upper is not None else taxable_base
        taxable_in_band = max(ZERO, min(taxable_base, upper) - bracket.lower)
        tax += taxable_in_band * percentage(bracket.rate_percent)
    return money(tax)


def calculate_payroll(data: PayrollInput, rules: PayrollRuleSet) -> PayrollResult:
    """Calculate one employee's payroll using one explicitly selected rule version."""
    if data.period_start < rules.effective_from or (
        rules.effective_to is not None and data.period_end > rules.effective_to
    ):
        raise ValueError("مجموعة القواعد لا تغطي فترة كشف الراتب كاملة")

    earnings = [item for item in data.items if item.kind == "earning"]
    employee_deductions = [item for item in data.items if item.kind == "employee_deduction"]
    employer_charges = [item for item in data.items if item.kind == "employer_charge"]

    gross = money(sum((money(item.amount) for item in earnings), ZERO))
    taxable_earnings = money(sum(
        (money(item.amount) for item in earnings if item.taxable_for_irg), ZERO
    )) if rules.enable_income_tax else ZERO
    social_base_uncapped = sum(
        (money(item.amount) for item in earnings if item.subject_to_social_security), ZERO
    ) if rules.enable_social_security else ZERO
    social_base = money(
        min(social_base_uncapped, rules.social_security_ceiling)
        if rules.social_security_ceiling is not None else social_base_uncapped
    )

    employee_social = money(social_base * percentage(rules.employee_social_rate)) if rules.enable_social_security else ZERO
    employer_social = money(social_base * percentage(rules.employer_social_rate)) if rules.enable_social_security else ZERO

    taxable_base = taxable_earnings
    if rules.enable_income_tax:
        if rules.deduct_employee_social_from_tax_base and rules.enable_social_security:
            taxable_base -= employee_social
        taxable_base = money(max(ZERO, taxable_base - rules.taxable_base_deduction))
        tax_before_relief = _progressive_tax(taxable_base, rules.tax_brackets)
        relief = money(tax_before_relief * percentage(rules.tax_relief_percent))
        if rules.tax_relief_cap is not None:
            relief = min(relief, money(rules.tax_relief_cap))
        relief = min(relief, tax_before_relief)
        income_tax = money(max(ZERO, tax_before_relief - relief))
    else:
        taxable_base = ZERO
        tax_before_relief = ZERO
        relief = ZERO
        income_tax = ZERO

    other_deductions = money(sum((money(item.amount) for item in employee_deductions), ZERO))
    extra_employer_charges = money(sum((money(item.amount) for item in employer_charges), ZERO))
    total_employee_deductions = money(employee_social + income_tax + other_deductions)
    if total_employee_deductions > gross:
        raise ValueError(
            "إجمالي اقتطاعات الموظف يتجاوز الأجر الخام؛ راجع عناصر الاقتطاع وقيمها قبل اعتماد الحساب"
        )
    net_payable = money(gross - total_employee_deductions)
    employer_cost = money(gross + employer_social + extra_employer_charges)

    return PayrollResult(
        employee_id=data.employee_id,
        period_start=data.period_start,
        period_end=data.period_end,
        rules_code=rules.code,
        rules_version=rules.version,
        gross_earnings=gross,
        taxable_earnings=taxable_earnings,
        social_security_base=social_base,
        employee_social_contribution=employee_social,
        employer_social_contribution=employer_social,
        taxable_base=taxable_base,
        income_tax_before_relief=tax_before_relief,
        income_tax_relief=relief,
        income_tax=income_tax,
        other_employee_deductions=other_deductions,
        employer_extra_charges=extra_employer_charges,
        net_payable=net_payable,
        total_employer_cost=employer_cost,
    )
