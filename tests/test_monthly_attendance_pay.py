
import sqlite3

from app.database import SCHEMA
from app.work_calendar import save_employee_calendar, calculate_monthly_base_salary


def test_monthly_salary_uses_employee_basis_and_accumulated_absences():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.execute("""INSERT INTO employees(employee_number,first_name,last_name,hire_date,base_salary)
                    VALUES('E1','Test','Employee','2026-01-01',30000)""")
    save_employee_calendar(conn, 1, "30", [4])
    conn.execute("""INSERT INTO attendance(employee_id,work_date,status,absence_days)
                    VALUES(1,'2026-12-02','غائب',1)""")
    conn.execute("""INSERT INTO attendance(employee_id,work_date,status,absence_days)
                    VALUES(1,'2026-12-03','غائب',0.5)""")
    result = calculate_monthly_base_salary(conn, 1, 2026, 12, 30000)
    assert result["absence_days"] == 1.5
    assert result["payable_days"] == 28.5
    assert result["base_salary_due"] == 28500


def test_actual_workday_salary_uses_rest_days_and_holidays():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.execute("""INSERT INTO employees(employee_number,first_name,last_name,hire_date,base_salary)
                    VALUES('E2','Test','Employee','2026-01-01',30000)""")
    save_employee_calendar(conn, 1, "actual_workdays", [4, 5])
    conn.execute("INSERT INTO official_holidays(holiday_date,holiday_name) VALUES('2026-12-01','Test')")
    conn.execute("""INSERT INTO attendance(employee_id,work_date,status,absence_days)
                    VALUES(1,'2026-12-02','غائب',1)""")
    result = calculate_monthly_base_salary(conn, 1, 2026, 12, 30000)
    assert result["calculation_days"] == result["scheduled_workdays"]
    assert result["absence_days"] == 1
    assert result["base_salary_due"] == round(30000 * (result["scheduled_workdays"] - 1) / result["scheduled_workdays"], 2)
