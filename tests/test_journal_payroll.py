from decimal import Decimal, ROUND_HALF_UP
import pytest

from app.journal_payroll_dialog import calculate_journal_pay


def cents(value):
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def test_full_month_salary():
    result = calculate_journal_pay(55000, 0, 0, 0)
    assert result["presence"] == 30
    assert cents(result["salary_due"]) == Decimal("55000.00")
    assert cents(result["rest"]) == Decimal("55000.00")


def test_half_day_absence_advance_and_extra():
    result = calculate_journal_pay(40000, 2.5, 1000, 500)
    assert result["presence"] == Decimal("27.5")
    assert cents(result["salary_due"]) == Decimal("36666.67")
    assert cents(result["rest"]) == Decimal("36166.67")


def test_calculation_keeps_workbook_precision_until_display():
    result = calculate_journal_pay(40000, 1, 5000, 0)
    assert result["day_rate"] == Decimal("40000") / Decimal("30")
    assert result["salary_due"] == (Decimal("40000") / Decimal("30")) * Decimal("29")
    assert cents(result["rest"]) == Decimal("33666.67")


def test_absence_cannot_exceed_thirty_days():
    with pytest.raises(ValueError):
        calculate_journal_pay(30000, 31)


def test_absence_allows_half_days_only():
    with pytest.raises(ValueError):
        calculate_journal_pay(30000, 1.25)


def test_negative_salary_or_advance_is_rejected():
    with pytest.raises(ValueError):
        calculate_journal_pay(-1000, 0)
    with pytest.raises(ValueError):
        calculate_journal_pay(30000, 0, -1)
