from pathlib import Path
import os
import sqlite3

APP_DIR = Path(os.environ.get("APPDATA", Path.home())) / "PAYROLL DZ"
DB_PATH = APP_DIR / "payroll_dz.sqlite3"

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS organization (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    name TEXT NOT NULL,
    nif TEXT DEFAULT '',
    address TEXT DEFAULT '',
    phone TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS departments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS employees (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_number TEXT NOT NULL UNIQUE,
    first_name TEXT NOT NULL,
    last_name TEXT NOT NULL,
    first_name_fr TEXT DEFAULT '',
    last_name_fr TEXT DEFAULT '',
    national_id TEXT DEFAULT '',
    social_security_number TEXT DEFAULT '',
    hire_date TEXT NOT NULL,
    job_title TEXT DEFAULT '',
    department_id INTEGER REFERENCES departments(id) ON DELETE SET NULL,
    base_salary REAL NOT NULL DEFAULT 0 CHECK(base_salary >= 0),
    status TEXT NOT NULL DEFAULT 'نشط',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS contracts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    contract_type TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT,
    trial_period_months INTEGER NOT NULL DEFAULT 0,
    notes TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS attendance (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    work_date TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'حاضر',
    hours_worked REAL NOT NULL DEFAULT 0,
    overtime_hours REAL NOT NULL DEFAULT 0,
    notes TEXT DEFAULT '',
    UNIQUE(employee_id, work_date)
);

CREATE TABLE IF NOT EXISTS leave_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    leave_type TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    paid INTEGER NOT NULL DEFAULT 1,
    notes TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS salary_components (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code TEXT NOT NULL UNIQUE,
    name_ar TEXT NOT NULL,
    name_fr TEXT DEFAULT '',
    component_type TEXT NOT NULL CHECK(component_type IN ('earning','deduction')),
    calculation_type TEXT NOT NULL DEFAULT 'fixed' CHECK(calculation_type IN ('fixed','percentage')),
    default_value REAL NOT NULL DEFAULT 0 CHECK(default_value >= 0),
    included_in_cnas_base INTEGER NOT NULL DEFAULT 0,
    included_in_taxable_base INTEGER NOT NULL DEFAULT 0,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS employee_components (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    component_id INTEGER NOT NULL REFERENCES salary_components(id),
    value REAL NOT NULL DEFAULT 0 CHECK(value >= 0),
    start_date TEXT NOT NULL,
    end_date TEXT,
    UNIQUE(employee_id, component_id, start_date)
);

CREATE TABLE IF NOT EXISTS advances (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    amount REAL NOT NULL CHECK(amount > 0),
    issue_date TEXT NOT NULL,
    installment_amount REAL NOT NULL DEFAULT 0,
    remaining_amount REAL NOT NULL,
    notes TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS advance_repayments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    advance_id INTEGER NOT NULL REFERENCES advances(id),
    payroll_record_id INTEGER NOT NULL REFERENCES payroll_records(id) ON DELETE CASCADE,
    amount REAL NOT NULL CHECK(amount > 0),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(advance_id, payroll_record_id)
);

CREATE TABLE IF NOT EXISTS tax_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_code TEXT NOT NULL,
    label TEXT NOT NULL,
    value REAL NOT NULL DEFAULT 0,
    unit TEXT NOT NULL DEFAULT 'percent',
    effective_from TEXT NOT NULL,
    effective_to TEXT,
    notes TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS tax_brackets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_code TEXT NOT NULL,
    lower_bound REAL NOT NULL,
    upper_bound REAL,
    rate REAL NOT NULL,
    effective_from TEXT NOT NULL,
    effective_to TEXT,
    CHECK(upper_bound IS NULL OR upper_bound > lower_bound)
);

CREATE TABLE IF NOT EXISTS payroll_periods (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    year INTEGER NOT NULL,
    month INTEGER NOT NULL CHECK(month BETWEEN 1 AND 12),
    status TEXT NOT NULL DEFAULT 'مسودة',
    UNIQUE(year, month)
);

CREATE TABLE IF NOT EXISTS payroll_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period_id INTEGER NOT NULL REFERENCES payroll_periods(id),
    employee_id INTEGER NOT NULL REFERENCES employees(id),
    base_salary REAL NOT NULL DEFAULT 0,
    bonuses REAL NOT NULL DEFAULT 0,
    deductions REAL NOT NULL DEFAULT 0,
    gross_salary REAL NOT NULL DEFAULT 0,
    cnas_base REAL NOT NULL DEFAULT 0,
    taxable_base REAL NOT NULL DEFAULT 0,
    cnas_employee REAL NOT NULL DEFAULT 0,
    cnas_employer REAL NOT NULL DEFAULT 0,
    irg REAL NOT NULL DEFAULT 0,
    net_salary REAL NOT NULL DEFAULT 0,
    rules_snapshot TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'مسودة',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(period_id, employee_id)
);

CREATE TABLE IF NOT EXISTS payroll_record_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    payroll_record_id INTEGER NOT NULL REFERENCES payroll_records(id) ON DELETE CASCADE,
    component_code TEXT NOT NULL,
    component_name TEXT NOT NULL,
    component_type TEXT NOT NULL,
    amount REAL NOT NULL,
    cnas_included INTEGER NOT NULL DEFAULT 0,
    taxable_included INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id INTEGER,
    details TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS journal_payroll_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    year INTEGER NOT NULL,
    month INTEGER NOT NULL CHECK(month BETWEEN 1 AND 12),
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE RESTRICT,
    salary_snapshot REAL NOT NULL DEFAULT 0 CHECK(salary_snapshot >= 0),
    absence_days REAL NOT NULL DEFAULT 0 CHECK(absence_days >= 0 AND absence_days <= 30),
    advance_amount REAL NOT NULL DEFAULT 0 CHECK(advance_amount >= 0),
    extra_amount REAL NOT NULL DEFAULT 0 CHECK(extra_amount >= 0),
    net_override REAL,
    notes TEXT DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(year, month, employee_id)
);


CREATE TABLE IF NOT EXISTS journal_payroll_transport (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    year INTEGER NOT NULL,
    month INTEGER NOT NULL CHECK(month BETWEEN 1 AND 12),
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE RESTRICT,
    salary_snapshot REAL NOT NULL DEFAULT 0 CHECK(salary_snapshot >= 0),
    absence_days REAL NOT NULL DEFAULT 0 CHECK(absence_days >= 0 AND absence_days <= 30),
    advance_amount REAL NOT NULL DEFAULT 0 CHECK(advance_amount >= 0),
    extra_amount REAL NOT NULL DEFAULT 0 CHECK(extra_amount >= 0),
    net_override REAL,
    notes TEXT DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(year, month, employee_id)
);


CREATE TABLE IF NOT EXISTS employee_pay_settings (
    employee_id INTEGER PRIMARY KEY REFERENCES employees(id) ON DELETE CASCADE,
    calculation_basis TEXT NOT NULL DEFAULT '30' CHECK(calculation_basis IN ('30','actual_workdays')),
    rest_days_json TEXT NOT NULL DEFAULT '[4]'
);

CREATE TABLE IF NOT EXISTS official_holidays (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    holiday_date TEXT NOT NULL UNIQUE,
    holiday_name TEXT NOT NULL,
    notes TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS overtime_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    employee_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
    work_date TEXT NOT NULL,
    overtime_hours REAL NOT NULL DEFAULT 0 CHECK(overtime_hours >= 0),
    overtime_days REAL NOT NULL DEFAULT 0 CHECK(overtime_days >= 0),
    day_type TEXT NOT NULL,
    amount REAL NOT NULL DEFAULT 0 CHECK(amount >= 0),
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_overtime_employee_date ON overtime_entries(employee_id, work_date);

CREATE TABLE IF NOT EXISTS app_settings (
    setting_key TEXT PRIMARY KEY,
    setting_value TEXT NOT NULL
);
"""

MIGRATIONS = {
    "attendance": {
        "absence_days": "REAL NOT NULL DEFAULT 0 CHECK(absence_days >= 0 AND absence_days <= 1)",
    },
    "employees": {
        "department_id": "INTEGER REFERENCES departments(id) ON DELETE SET NULL",
    },
    "payroll_records": {
        "gross_salary": "REAL NOT NULL DEFAULT 0",
        "cnas_base": "REAL NOT NULL DEFAULT 0",
        "taxable_base": "REAL NOT NULL DEFAULT 0",
        "cnas_employee": "REAL NOT NULL DEFAULT 0",
        "cnas_employer": "REAL NOT NULL DEFAULT 0",
        "irg": "REAL NOT NULL DEFAULT 0",
        "rules_snapshot": "TEXT NOT NULL DEFAULT '{}'",
        "status": "TEXT NOT NULL DEFAULT 'مسودة'",
    },
}

def get_connection():
    APP_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn

def initialize_database():
    APP_DIR.mkdir(parents=True, exist_ok=True)
    with get_connection() as conn:
        conn.executescript(SCHEMA)
        for table, columns in MIGRATIONS.items():
            existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
            for column, definition in columns.items():
                if column not in existing:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_attendance_date ON attendance(work_date)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_employee_components ON employee_components(employee_id, start_date)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_payroll_period ON payroll_records(period_id)")

def backup_database(destination):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with get_connection() as source:
        with sqlite3.connect(destination) as target:
            source.backup(target)
    return destination

def restore_database(source_path):
    source_path = Path(source_path)
    if not source_path.is_file():
        raise FileNotFoundError(source_path)
    with sqlite3.connect(source_path) as source:
        integrity = source.execute("PRAGMA integrity_check").fetchone()
        if not integrity or integrity[0] != "ok":
            raise ValueError("ملف النسخة الاحتياطية تالف أو غير صالح.")
        with get_connection() as target:
            source.backup(target)
    initialize_database()
