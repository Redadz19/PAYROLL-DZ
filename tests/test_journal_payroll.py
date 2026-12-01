from decimal import Decimal
import pytest

from app.journal_payroll_dialog import calculate_journal_pay


def test_full_month_salary():
    result = calculate_journal_pay(55000, 0, 0, 0)
    assert result["presence"] == 30
    assert result["salary_due"] == Decimal("55000.00")
    assert result["rest"] == Decimal("55000.00")


def test_half_day_absence_advance_and_extra():
    result = calculate_journal_pay(40000, 2.5, 1000, 500)
    assert result["presence"] == Decimal("27.5")
    assert result["salary_due"] == Decimal("36666.67")
    assert result["rest"] == Decimal("36166.67")


def test_absence_cannot_exceed_thirty_days():
    with pytest.raises(ValueError):
        calculate_journal_pay(30000, 31)


def test_absence_allows_half_days_only():
    with pytest.raises(ValueError):
        calculate_journal_pay(30000, 1.25)
