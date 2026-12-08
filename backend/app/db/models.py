from datetime import date, datetime, timezone, time
from decimal import Decimal

from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, Time, UniqueConstraint
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


def utc_now():
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)


class Organization(TimestampMixin, Base):
    __tablename__ = "organizations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    legal_name: Mapped[str] = mapped_column(String(200), nullable=False)
    trade_name: Mapped[str | None] = mapped_column(String(200))
    tax_id: Mapped[str | None] = mapped_column(String(40), unique=True)
    registration_number: Mapped[str | None] = mapped_column(String(60))
    address: Mapped[str | None] = mapped_column(Text)
    phone: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(254))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Department(TimestampMixin, Base):
    __tablename__ = "departments"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_department_org_code"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=False, index=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"))
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(160), nullable=False)
    name_fr: Mapped[str | None] = mapped_column(String(160))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Position(TimestampMixin, Base):
    __tablename__ = "positions"
    __table_args__ = (UniqueConstraint("organization_id", "code", name="uq_position_org_code"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    title_ar: Mapped[str] = mapped_column(String(160), nullable=False)
    title_fr: Mapped[str | None] = mapped_column(String(160))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Employee(TimestampMixin, Base):
    __tablename__ = "employees"
    __table_args__ = (
        UniqueConstraint("organization_id", "employee_code", name="uq_employee_org_code"),
        UniqueConstraint("organization_id", "national_id", name="uq_employee_org_national_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=False, index=True)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"))
    position_id: Mapped[int | None] = mapped_column(ForeignKey("positions.id"))
    employee_code: Mapped[str] = mapped_column(String(40), nullable=False)
    national_id: Mapped[str | None] = mapped_column(String(30))
    first_name_ar: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name_ar: Mapped[str] = mapped_column(String(100), nullable=False)
    first_name_fr: Mapped[str | None] = mapped_column(String(100))
    last_name_fr: Mapped[str | None] = mapped_column(String(100))
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    hire_date: Mapped[date | None] = mapped_column(Date)
    employment_end_date: Mapped[date | None] = mapped_column(Date)
    email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(40))
    employment_status: Mapped[str] = mapped_column(String(30), default="active", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)


class Role(TimestampMixin, Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    name_ar: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Permission(Base):
    __tablename__ = "permissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(String(250))


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"), index=True)
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"), unique=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    email: Mapped[str | None] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_superuser: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class UserRole(Base):
    __tablename__ = "user_roles"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)


class RolePermission(Base):
    __tablename__ = "role_permissions"
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True)
    permission_id: Mapped[int] = mapped_column(ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    organization_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"), index=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[str | None] = mapped_column(String(80))
    details: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class EmploymentContract(TimestampMixin, Base):
    __tablename__ = "employment_contracts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), nullable=False, index=True)
    contract_reference: Mapped[str | None] = mapped_column(String(60))
    contract_type: Mapped[str] = mapped_column(String(40), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date | None] = mapped_column(Date)
    weekly_hours: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    contractual_base_salary: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    status: Mapped[str] = mapped_column(String(30), default="active", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)


class EmployeeAssignment(TimestampMixin, Base):
    __tablename__ = "employee_assignments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), nullable=False, index=True)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"))
    position_id: Mapped[int | None] = mapped_column(ForeignKey("positions.id"))
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    reason: Mapped[str | None] = mapped_column(String(250))



class EmployeeDocument(TimestampMixin, Base):
    """Private employee document metadata; file bytes live outside the public web root."""
    __tablename__ = "employee_documents"
    __table_args__ = (
        CheckConstraint("expiry_date IS NULL OR issue_date IS NULL OR expiry_date >= issue_date",
                        name="ck_employee_document_dates"),
        CheckConstraint("size_bytes > 0", name="ck_employee_document_size_positive"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=False, index=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), nullable=False, index=True)
    document_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    issue_date: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(String(1000))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    uploaded_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class PayrollRuleSetRecord(TimestampMixin, Base):
    """Versioned, source-traceable payroll rules; draft values are never used for payroll."""

    __tablename__ = "payroll_rule_sets"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", "version", name="uq_payroll_rules_org_code_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"), index=True)
    code: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(40), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(180), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False, index=True)
    currency: Mapped[str] = mapped_column(String(3), default="DZD", nullable=False)
    calculation_config: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    legal_sources: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    verification_note: Mapped[str | None] = mapped_column(Text)
    created_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    validated_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))



class PayComponent(TimestampMixin, Base):
    """Organization-scoped earning and deduction definitions."""

    __tablename__ = "pay_components"
    __table_args__ = (
        UniqueConstraint("organization_id", "code", name="uq_pay_component_org_code"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=False, index=True)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(180), nullable=False)
    name_fr: Mapped[str | None] = mapped_column(String(180))
    kind: Mapped[str] = mapped_column(String(30), nullable=False)
    taxable_for_irg: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    subject_to_social_security: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class EmployeePayComponent(TimestampMixin, Base):
    """Effective-dated amount assigned to one employee and pay component."""

    __tablename__ = "employee_pay_components"
    __table_args__ = (
        UniqueConstraint(
            "employee_id", "pay_component_id", "effective_from",
            name="uq_employee_pay_component_start",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), nullable=False, index=True)
    pay_component_id: Mapped[int] = mapped_column(ForeignKey("pay_components.id"), nullable=False, index=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(String(500))


class PayrollPeriod(TimestampMixin, Base):
    """One organization-scoped monthly payroll period."""
    __tablename__ = "payroll_periods"
    __table_args__ = (
        UniqueConstraint("organization_id", "year", "month", name="uq_payroll_period_org_year_month"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=False, index=True)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    month: Mapped[int] = mapped_column(Integer, nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="open", nullable=False, index=True)
    created_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    closed_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PayrollRun(TimestampMixin, Base):
    """Immutable calculation lineage and rule configuration snapshot for a payroll run."""
    __tablename__ = "payroll_runs"
    __table_args__ = (
        UniqueConstraint("period_id", "sequence", name="uq_payroll_run_period_sequence"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    period_id: Mapped[int] = mapped_column(ForeignKey("payroll_periods.id"), nullable=False, index=True)
    rule_set_id: Mapped[int] = mapped_column(ForeignKey("payroll_rule_sets.id"), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="draft", nullable=False, index=True)
    rule_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    totals_snapshot: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    calculated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Payslip(TimestampMixin, Base):
    """Employee payslip snapshot; historical values do not follow later HR edits."""
    __tablename__ = "payslips"
    __table_args__ = (
        UniqueConstraint("payroll_run_id", "employee_id", name="uq_payslip_run_employee"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    payroll_run_id: Mapped[int] = mapped_column(ForeignKey("payroll_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), nullable=False, index=True)
    employee_code_snapshot: Mapped[str] = mapped_column(String(40), nullable=False)
    employee_name_snapshot: Mapped[str] = mapped_column(String(220), nullable=False)
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    rules_code_snapshot: Mapped[str] = mapped_column(String(60), nullable=False)
    rules_version_snapshot: Mapped[str] = mapped_column(String(40), nullable=False)
    calculation_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    attendance_snapshot: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    calendar_snapshot: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    totals_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)


class PayslipLine(Base):
    """Frozen line item copied from the employee's effective pay-component assignment."""
    __tablename__ = "payslip_lines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    payslip_id: Mapped[int] = mapped_column(ForeignKey("payslips.id", ondelete="CASCADE"), nullable=False, index=True)
    component_code_snapshot: Mapped[str] = mapped_column(String(50), nullable=False)
    component_name_snapshot: Mapped[str] = mapped_column(String(180), nullable=False)
    kind_snapshot: Mapped[str] = mapped_column(String(30), nullable=False)
    amount_snapshot: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    taxable_for_irg_snapshot: Mapped[bool] = mapped_column(Boolean, nullable=False)
    subject_to_social_security_snapshot: Mapped[bool] = mapped_column(Boolean, nullable=False)


class WorkCalendarException(TimestampMixin, Base):
    """A dated workday override; organization_id=None represents a national default."""
    __tablename__ = "work_calendar_exceptions"
    __table_args__ = (
        UniqueConstraint("organization_id", "exception_date", name="uq_work_calendar_org_date"),
        CheckConstraint("day_type IN ('holiday', 'working_day')", name="ck_work_calendar_day_type"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int | None] = mapped_column(ForeignKey("organizations.id"), index=True)
    exception_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    day_type: Mapped[str] = mapped_column(String(20), nullable=False, default="holiday")
    name_ar: Mapped[str] = mapped_column(String(180), nullable=False)
    name_fr: Mapped[str | None] = mapped_column(String(180))
    source_reference: Mapped[str | None] = mapped_column(String(300))
    notes: Mapped[str | None] = mapped_column(Text)
    created_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))





class WorkSchedule(TimestampMixin, Base):
    """Organization default or employee-specific weekly schedule; weekdays use Python 0=Monday..6=Sunday."""
    __tablename__ = "work_schedules"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 0 AND 6", name="ck_work_schedule_weekday"),
        CheckConstraint("end_time > start_time", name="ck_work_schedule_time_range"),
        CheckConstraint("break_minutes >= 0 AND break_minutes <= 600", name="ck_work_schedule_break"),
        CheckConstraint("grace_period_minutes >= 0 AND grace_period_minutes <= 240", name="ck_work_schedule_grace"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=False, index=True)
    employee_id: Mapped[int | None] = mapped_column(ForeignKey("employees.id"), index=True)
    weekday: Mapped[int] = mapped_column(Integer, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    break_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    grace_period_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class AttendanceRecord(TimestampMixin, Base):
    """Daily attendance facts; payroll deduction is controlled separately by the approved rules."""
    __tablename__ = "attendance_records"
    __table_args__ = (
        UniqueConstraint("employee_id", "work_date", name="uq_attendance_employee_work_date"),
        CheckConstraint("absence_days IN (0, 0.5, 1)", name="ck_attendance_absence_days"),
        CheckConstraint("worked_hours >= 0", name="ck_attendance_worked_hours_nonnegative"),
        CheckConstraint("overtime_hours >= 0", name="ck_attendance_overtime_hours_nonnegative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=False, index=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), nullable=False, index=True)
    work_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False)
    check_in_time: Mapped[time | None] = mapped_column(Time)
    check_out_time: Mapped[time | None] = mapped_column(Time)
    late_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    early_leave_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    worked_hours: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0"), nullable=False)
    overtime_hours: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("0"), nullable=False)
    overtime_approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    overtime_approved_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    overtime_approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    absence_days: Mapped[Decimal] = mapped_column(Numeric(3, 1), default=Decimal("0"), nullable=False)
    is_paid_absence: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(String(500))
    entered_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))


class LeaveRequest(TimestampMixin, Base):
    """Employee leave request with an explicit approval decision and audit lineage."""
    __tablename__ = "leave_requests"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="ck_leave_request_dates"),
        CheckConstraint("requested_days > 0 AND requested_days <= 366", name="ck_leave_request_days"),
        CheckConstraint(
            "leave_type IN ('annual', 'sick', 'exceptional', 'maternity', 'paternity', 'unpaid', 'other')",
            name="ck_leave_request_type",
        ),
        CheckConstraint(
            "status IN ('pending', 'approved', 'rejected', 'cancelled')",
            name="ck_leave_request_status",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), nullable=False, index=True)
    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), nullable=False, index=True)
    leave_type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    start_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    end_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    requested_days: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    is_paid: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    reason: Mapped[str] = mapped_column(String(1000), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False, index=True)
    decision_note: Mapped[str | None] = mapped_column(String(1000))
    requested_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decided_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
