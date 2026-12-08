"""Deterministic checks for the configurable payroll calculation core."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from datetime import date
from decimal import Decimal

from app.services.payroll_engine import (
    PayItem, PayrollInput, PayrollRuleSet, TaxBracket, calculate_payroll,
)

rules = PayrollRuleSet(
    code="TEST-ONLY",
    version="1",
    effective_from=date(2026, 1, 1),
    effective_to=date(2026, 12, 31),
    employee_social_rate=Decimal("9"),
    employer_social_rate=Decimal("25"),
    social_security_ceiling=Decimal("30000"),
    tax_brackets=(
        TaxBracket(Decimal("0"), Decimal("10000"), Decimal("0")),
        TaxBracket(Decimal("10000"), Decimal("20000"), Decimal("10")),
        TaxBracket(Decimal("20000"), None, Decimal("20")),
    ),
    deduct_employee_social_from_tax_base=True,
    taxable_base_deduction=Decimal("0"),
    tax_relief_percent=Decimal("10"),
    tax_relief_cap=Decimal("500"),
)

payload = PayrollInput(
    employee_id=7,
    period_start=date(2026, 5, 1),
    period_end=date(2026, 5, 31),
    items=(
        PayItem("BASE", "Base salary", Decimal("40000"), "earning", True, True),
        PayItem("BONUS", "Bonus", Decimal("2000"), "earning", True, False),
        PayItem("ADV", "Advance", Decimal("1000"), "employee_deduction"),
        PayItem("MEAL", "Employer meal cost", Decimal("500"), "employer_charge"),
    ),
)
result = calculate_payroll(payload, rules)
assert result.gross_earnings == Decimal("42000.00")
assert result.taxable_earnings == Decimal("42000.00")
assert result.social_security_base == Decimal("30000.00")
assert result.employee_social_contribution == Decimal("2700.00")
assert result.employer_social_contribution == Decimal("7500.00")
assert result.taxable_base == Decimal("39300.00")
# Progressive tax: 0 on first 10,000; 1,000 on next 10,000; 3,860 on remaining 19,300.
assert result.income_tax_before_relief == Decimal("4860.00")
assert result.income_tax_relief == Decimal("486.00")
assert result.income_tax == Decimal("4374.00")
assert result.other_employee_deductions == Decimal("1000.00")
assert result.net_payable == Decimal("33926.00")
assert result.total_employer_cost == Decimal("50000.00")

# The ruleset must cover the complete payroll period.
try:
    invalid_period = PayrollInput(7, date(2025, 12, 1), date(2026, 1, 31), payload.items)
    calculate_payroll(invalid_period, rules)
    raise AssertionError("A payroll period outside the rule validity window was accepted")
except ValueError:
    pass

# Progressive bands must be contiguous and finish with an open-ended band.
try:
    PayrollRuleSet(
        code="BAD", version="1", effective_from=date(2026, 1, 1), effective_to=None,
        employee_social_rate=Decimal("9"), employer_social_rate=Decimal("25"),
        social_security_ceiling=None,
        tax_brackets=(TaxBracket(Decimal("0"), Decimal("100"), Decimal("5")),
                      TaxBracket(Decimal("101"), None, Decimal("10"))),
    )
    raise AssertionError("A tax bracket gap was accepted")
except ValueError:
    pass


# Each statutory module can be disabled independently without changing gross pay.
social_off_rules = PayrollRuleSet(
    code="SOCIAL-OFF", version="1", effective_from=date(2026, 1, 1),
    effective_to=date(2026, 12, 31), employee_social_rate=Decimal("0"),
    employer_social_rate=Decimal("0"), social_security_ceiling=None,
    tax_brackets=rules.tax_brackets, enable_social_security=False,
)
social_off = calculate_payroll(payload, social_off_rules)
assert social_off.gross_earnings == result.gross_earnings
assert social_off.social_security_base == Decimal("0.00")
assert social_off.employee_social_contribution == Decimal("0.00")
assert social_off.employer_social_contribution == Decimal("0.00")
assert social_off.income_tax > Decimal("0.00")

tax_off_rules = PayrollRuleSet(
    code="TAX-OFF", version="1", effective_from=date(2026, 1, 1),
    effective_to=date(2026, 12, 31), employee_social_rate=Decimal("9"),
    employer_social_rate=Decimal("25"), social_security_ceiling=Decimal("30000"),
    tax_brackets=rules.tax_brackets, enable_income_tax=False,
)
tax_off = calculate_payroll(payload, tax_off_rules)
assert tax_off.gross_earnings == result.gross_earnings
assert tax_off.employee_social_contribution == result.employee_social_contribution
assert tax_off.taxable_earnings == Decimal("0.00")
assert tax_off.taxable_base == Decimal("0.00")
assert tax_off.income_tax_before_relief == Decimal("0.00")
assert tax_off.income_tax_relief == Decimal("0.00")
assert tax_off.income_tax == Decimal("0.00")

both_off_rules = PayrollRuleSet(
    code="BOTH-OFF", version="1", effective_from=date(2026, 1, 1),
    effective_to=date(2026, 12, 31), employee_social_rate=Decimal("0"),
    employer_social_rate=Decimal("0"), social_security_ceiling=None,
    tax_brackets=(TaxBracket(Decimal("0"), None, Decimal("0")),),
    enable_social_security=False, enable_income_tax=False,
)
both_off = calculate_payroll(payload, both_off_rules)
assert both_off.gross_earnings == result.gross_earnings
assert both_off.net_payable == Decimal("41000.00")
assert both_off.total_employer_cost == Decimal("42500.00")

# Never produce a negative payable amount: over-deductions must be corrected first.
over_deducted = PayrollInput(
    employee_id=8,
    period_start=date(2026, 5, 1),
    period_end=date(2026, 5, 31),
    items=(
        PayItem("BASE", "Base salary", Decimal("1000"), "earning"),
        PayItem("ADV", "Advance", Decimal("1200"), "employee_deduction"),
    ),
)
try:
    calculate_payroll(over_deducted, both_off_rules)
    raise AssertionError("Over-deduction resulting in a negative net salary was accepted")
except ValueError as exc:
    assert "اقتطاعات الموظف" in str(exc)

print("Payroll engine checks passed.")
