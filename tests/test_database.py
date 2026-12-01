import sqlite3
from pathlib import Path
from app.database import SCHEMA, MIGRATIONS


def test_schema_creates_required_tables():
    conn = sqlite3.connect(":memory:")
    conn.executescript(SCHEMA)
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"employees", "contracts", "attendance", "leave_records", "salary_components",
            "employee_components", "advances", "tax_rules", "tax_brackets",
            "payroll_periods", "payroll_records", "payroll_record_items",
            "audit_log", "app_settings"} <= tables


def test_existing_payroll_records_can_be_migrated():
    conn = sqlite3.connect(":memory:")
    conn.execute("""CREATE TABLE payroll_records (
        id INTEGER PRIMARY KEY, period_id INTEGER, employee_id INTEGER,
        base_salary REAL DEFAULT 0, bonuses REAL DEFAULT 0,
        deductions REAL DEFAULT 0, net_salary REAL DEFAULT 0,
        created_at TEXT DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(period_id, employee_id))""")
    for column, definition in MIGRATIONS["payroll_records"].items():
        conn.execute(f"ALTER TABLE payroll_records ADD COLUMN {column} {definition}")
    columns = {r[1] for r in conn.execute("PRAGMA table_info(payroll_records)")}
    assert set(MIGRATIONS["payroll_records"]) <= columns


def test_existing_employees_can_be_migrated_with_department_id():
    conn = sqlite3.connect(":memory:")
    conn.execute("""CREATE TABLE employees (
        id INTEGER PRIMARY KEY, employee_number TEXT NOT NULL UNIQUE,
        first_name TEXT NOT NULL, last_name TEXT NOT NULL, hire_date TEXT NOT NULL
    )""")
    for column, definition in MIGRATIONS["employees"].items():
        conn.execute(f"ALTER TABLE employees ADD COLUMN {column} {definition}")
    columns = {r[1] for r in conn.execute("PRAGMA table_info(employees)")}
    assert set(MIGRATIONS["employees"]) <= columns
