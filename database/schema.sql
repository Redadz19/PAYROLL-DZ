CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE organizations (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 legal_name VARCHAR(200) NOT NULL, trade_name VARCHAR(200),
 nif VARCHAR(30), nis VARCHAR(30), rc_number VARCHAR(50),
 address TEXT, phone VARCHAR(40), email VARCHAR(200),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE app_users (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 organization_id UUID NOT NULL REFERENCES organizations(id),
 username VARCHAR(80) NOT NULL, password_hash TEXT NOT NULL,
 display_name VARCHAR(160) NOT NULL,
 role VARCHAR(30) NOT NULL CHECK (role IN ('admin','hr','payroll','accountant','viewer')),
 is_active BOOLEAN NOT NULL DEFAULT TRUE, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE (organization_id, username)
);

CREATE TABLE departments (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 organization_id UUID NOT NULL REFERENCES organizations(id),
 name_ar VARCHAR(120), name_fr VARCHAR(120),
 UNIQUE (organization_id, name_ar)
);

CREATE TABLE employees (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 organization_id UUID NOT NULL REFERENCES organizations(id),
 employee_number VARCHAR(40) NOT NULL,
 first_name_ar VARCHAR(100), last_name_ar VARCHAR(100),
 first_name_fr VARCHAR(100), last_name_fr VARCHAR(100),
 national_id VARCHAR(30), social_security_number VARCHAR(40),
 birth_date DATE, hire_date DATE NOT NULL, end_date DATE,
 contract_type VARCHAR(30), job_title VARCHAR(150),
 department_id UUID REFERENCES departments(id),
 bank_name VARCHAR(120), bank_account_iban VARCHAR(80),
 base_salary NUMERIC(14,2) NOT NULL DEFAULT 0 CHECK (base_salary >= 0),
 employment_status VARCHAR(20) NOT NULL DEFAULT 'active'
 CHECK (employment_status IN ('active','suspended','terminated')),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE (organization_id, employee_number)
);

CREATE TABLE pay_components (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 organization_id UUID NOT NULL REFERENCES organizations(id),
 code VARCHAR(40) NOT NULL, name_ar VARCHAR(120) NOT NULL, name_fr VARCHAR(120),
 component_type VARCHAR(30) NOT NULL CHECK (component_type IN ('earning','deduction','employer_contribution')),
 taxable BOOLEAN NOT NULL DEFAULT TRUE, subject_to_social_security BOOLEAN NOT NULL DEFAULT TRUE,
 calculation_method VARCHAR(20) NOT NULL DEFAULT 'fixed'
 CHECK (calculation_method IN ('fixed','percentage','formula','manual')),
 is_active BOOLEAN NOT NULL DEFAULT TRUE, UNIQUE (organization_id, code)
);

CREATE TABLE payroll_periods (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 organization_id UUID NOT NULL REFERENCES organizations(id),
 year SMALLINT NOT NULL, month SMALLINT NOT NULL CHECK (month BETWEEN 1 AND 12),
 status VARCHAR(20) NOT NULL DEFAULT 'draft'
 CHECK (status IN ('draft','calculated','approved','closed')),
 opened_by UUID REFERENCES app_users(id), approved_by UUID REFERENCES app_users(id),
 opened_at TIMESTAMPTZ NOT NULL DEFAULT now(), approved_at TIMESTAMPTZ,
 UNIQUE (organization_id, year, month)
);

CREATE TABLE payroll_runs (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 period_id UUID NOT NULL REFERENCES payroll_periods(id),
 employee_id UUID NOT NULL REFERENCES employees(id),
 base_salary NUMERIC(14,2) NOT NULL DEFAULT 0,
 gross_salary NUMERIC(14,2) NOT NULL DEFAULT 0,
 employee_social_contribution NUMERIC(14,2) NOT NULL DEFAULT 0,
 taxable_amount NUMERIC(14,2) NOT NULL DEFAULT 0,
 income_tax NUMERIC(14,2) NOT NULL DEFAULT 0,
 other_deductions NUMERIC(14,2) NOT NULL DEFAULT 0,
 net_salary NUMERIC(14,2) NOT NULL DEFAULT 0,
 currency CHAR(3) NOT NULL DEFAULT 'DZD',
 ruleset_version VARCHAR(40), calculation_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
 status VARCHAR(20) NOT NULL DEFAULT 'draft'
 CHECK (status IN ('draft','reviewed','approved','paid')),
 calculated_at TIMESTAMPTZ,
 UNIQUE (period_id, employee_id)
);

CREATE TABLE payroll_run_items (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 payroll_run_id UUID NOT NULL REFERENCES payroll_runs(id) ON DELETE CASCADE,
 component_id UUID REFERENCES pay_components(id),
 component_code_snapshot VARCHAR(40) NOT NULL,
 label_snapshot VARCHAR(160) NOT NULL,
 amount NUMERIC(14,2) NOT NULL,
 taxable_snapshot BOOLEAN NOT NULL,
 social_security_snapshot BOOLEAN NOT NULL
);

CREATE TABLE attendance_events (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 employee_id UUID NOT NULL REFERENCES employees(id),
 event_type VARCHAR(30) NOT NULL CHECK (event_type IN ('absence','leave','overtime','late')),
 start_date DATE NOT NULL, end_date DATE,
 quantity NUMERIC(8,2) NOT NULL DEFAULT 0, paid BOOLEAN NOT NULL DEFAULT FALSE,
 note TEXT, entered_by UUID REFERENCES app_users(id), created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE audit_log (
 id BIGSERIAL PRIMARY KEY,
 organization_id UUID NOT NULL REFERENCES organizations(id),
 user_id UUID REFERENCES app_users(id),
 action VARCHAR(80) NOT NULL, entity_type VARCHAR(80) NOT NULL, entity_id UUID,
 before_data JSONB, after_data JSONB,
 occurred_at TIMESTAMPTZ NOT NULL DEFAULT now(), client_host VARCHAR(120)
);

CREATE INDEX idx_employees_org_status ON employees(organization_id, employment_status);
CREATE INDEX idx_payroll_period_org_date ON payroll_periods(organization_id, year, month);
CREATE INDEX idx_payroll_runs_period ON payroll_runs(period_id);
CREATE INDEX idx_audit_org_date ON audit_log(organization_id, occurred_at DESC);
