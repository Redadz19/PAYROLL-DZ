"""Employee-specific work calendar helpers for PAYROLL DZ.

Weekday indexes follow datetime.date.weekday(): Monday=0 ... Sunday=6.
"""
import calendar
import json
from datetime import date

WEEKDAYS_AR = (
    "الإثنين", "الثلاثاء", "الأربعاء", "الخميس",
    "الجمعة", "السبت", "الأحد",
)


def normalize_rest_days(days):
    normalized = sorted({int(day) for day in days})
    if any(day < 0 or day > 6 for day in normalized):
        raise ValueError("أيام الراحة يجب أن تكون بين 0 و6.")
    return normalized


def month_workdays(year, month, rest_days, holiday_dates=()):
    """Return the actual scheduled workdays in a month, excluding rest days and holidays."""
    rest = set(normalize_rest_days(rest_days))
    holidays = {date.fromisoformat(str(value)[:10]) for value in holiday_dates}
    last_day = calendar.monthrange(int(year), int(month))[1]
    result = []
    for day in range(1, last_day + 1):
        current = date(int(year), int(month), day)
        if current.weekday() not in rest and current not in holidays:
            result.append(current)
    return result


def classify_overtime_day(work_date, rest_days, holiday_dates=()):
    """Classify work on a rest day or official holiday; overlapping conditions count once."""
    current = date.fromisoformat(work_date) if isinstance(work_date, str) else work_date
    is_rest = current.weekday() in set(normalize_rest_days(rest_days))
    holidays = {date.fromisoformat(str(value)[:10]) for value in holiday_dates}
    is_holiday = current in holidays
    if is_rest and is_holiday:
        return "rest_and_holiday"
    if is_rest:
        return "weekly_rest"
    if is_holiday:
        return "official_holiday"
    return "ordinary"


def load_employee_calendar(conn, employee_id):
    row = conn.execute(
        "SELECT calculation_basis, rest_days_json FROM employee_pay_settings WHERE employee_id=?",
        (employee_id,),
    ).fetchone()
    if row is None:
        return {"calculation_basis": "30", "rest_days": [4]}
    try:
        days = normalize_rest_days(json.loads(row["rest_days_json"]))
    except (TypeError, ValueError, json.JSONDecodeError):
        days = [4]
    basis = row["calculation_basis"]
    if basis not in ("30", "actual_workdays"):
        basis = "30"
    return {"calculation_basis": basis, "rest_days": days}


def save_employee_calendar(conn, employee_id, calculation_basis, rest_days):
    if calculation_basis not in ("30", "actual_workdays"):
        raise ValueError("طريقة الحساب غير معروفة.")
    days = normalize_rest_days(rest_days)
    conn.execute(
        """INSERT INTO employee_pay_settings(employee_id, calculation_basis, rest_days_json)
           VALUES(?,?,?)
           ON CONFLICT(employee_id) DO UPDATE SET
             calculation_basis=excluded.calculation_basis,
             rest_days_json=excluded.rest_days_json""",
        (employee_id, calculation_basis, json.dumps(days)),
    )


def get_month_holidays(conn, year, month):
    first = f"{int(year):04d}-{int(month):02d}-01"
    last_day = calendar.monthrange(int(year), int(month))[1]
    last = f"{int(year):04d}-{int(month):02d}-{last_day:02d}"
    return conn.execute(
        """SELECT holiday_date, holiday_name FROM official_holidays
           WHERE holiday_date BETWEEN ? AND ? ORDER BY holiday_date""",
        (first, last),
    ).fetchall()


def monthly_workday_count(conn, employee_id, year, month):
    settings = load_employee_calendar(conn, employee_id)
    holidays = [row["holiday_date"] for row in get_month_holidays(conn, year, month)]
    return len(month_workdays(year, month, settings["rest_days"], holidays))


def calculate_monthly_base_salary(conn, employee_id, year, month, base_salary):
    """Calculate base pay after recorded absences using the employee's selected basis."""
    settings = load_employee_calendar(conn, employee_id)
    holiday_rows = get_month_holidays(conn, year, month)
    holidays = [row["holiday_date"] for row in holiday_rows]
    scheduled_days = month_workdays(year, month, settings["rest_days"], holidays)
    first = f"{int(year):04d}-{int(month):02d}-01"
    last = f"{int(year):04d}-{int(month):02d}-{calendar.monthrange(int(year), int(month))[1]:02d}"
    absence = conn.execute(
        """SELECT COALESCE(SUM(absence_days),0) AS total
           FROM attendance
           WHERE employee_id=? AND work_date BETWEEN ? AND ? AND status='غائب'""",
        (employee_id, first, last),
    ).fetchone()["total"]
    absence_days = float(absence or 0)
    denominator = 30 if settings["calculation_basis"] == "30" else len(scheduled_days)
    if denominator <= 0:
        raise ValueError("لا توجد أيام عمل محتسبة لهذا الشهر وفق إعدادات الموظف.")
    if absence_days > denominator:
        raise ValueError("مجموع الغيابات يتجاوز أيام الحساب في الشهر.")
    daily_rate = float(base_salary) / denominator
    payable_days = denominator - absence_days
    return {
        "calculation_basis": settings["calculation_basis"],
        "scheduled_workdays": len(scheduled_days),
        "calculation_days": denominator,
        "absence_days": absence_days,
        "payable_days": payable_days,
        "daily_rate": daily_rate,
        "base_salary_due": round(daily_rate * payable_days, 2),
    }
