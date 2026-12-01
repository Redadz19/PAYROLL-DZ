from datetime import date
import sqlite3

from app.database import SCHEMA
from app.work_calendar import (
    month_workdays, classify_overtime_day, save_employee_calendar,
    load_employee_calendar, monthly_workday_count,
)


def test_employee_can_select_multiple_rest_days():
    days = month_workdays(2026, 12, [4, 5])
    assert all(day.weekday() not in (4, 5) for day in days)


def test_holiday_is_excluded_and_overlap_not_double_counted():
    holiday = "2026-12-25"  # Friday
    days = month_workdays(2026, 12, [4], [holiday])
    assert date(2026, 12, 25) not in days
    assert classify_overtime_day(holiday, [4], [holiday]) == "rest_and_holiday"


def test_overtime_classification():
    assert classify_overtime_day("2026-12-25", [4], []) == "weekly_rest"
    assert classify_overtime_day("2026-12-24", [], ["2026-12-24"]) == "official_holiday"
    assert classify_overtime_day("2026-12-24", [4], []) == "ordinary"


def test_employee_settings_and_holiday_month_count():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.execute("""INSERT INTO employees(employee_number,first_name,last_name,hire_date,base_salary)
                    VALUES('E1','Test','Employee','2026-01-01',40000)""")
    save_employee_calendar(conn, 1, "actual_workdays", [4, 5])
    conn.execute("INSERT INTO official_holidays(holiday_date,holiday_name) VALUES('2026-12-01','Test holiday')")
    settings = load_employee_calendar(conn, 1)
    assert settings == {"calculation_basis": "actual_workdays", "rest_days": [4, 5]}
    count = monthly_workday_count(conn, 1, 2026, 12)
    assert count == len(month_workdays(2026, 12, [4, 5], ["2026-12-01"]))
