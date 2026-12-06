"""Add monthly payroll periods, runs and payslip snapshots.

Revision ID: 0004_payroll_cycles
"""
from alembic import op
import sqlalchemy as sa

revision = "0004_payroll_cycles"
down_revision = "0003_pay_components"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "payroll_periods",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("month", sa.Integer(), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="open"),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("closed_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "year", "month", name="uq_payroll_period_org_year_month"),
    )
    op.create_index("ix_payroll_periods_organization_id", "payroll_periods", ["organization_id"])
    op.create_index("ix_payroll_periods_status", "payroll_periods", ["status"])

    op.create_table(
        "payroll_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("period_id", sa.Integer(), sa.ForeignKey("payroll_periods.id"), nullable=False),
        sa.Column("rule_set_id", sa.Integer(), sa.ForeignKey("payroll_rule_sets.id"), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="draft"),
        sa.Column("rule_snapshot", sa.JSON(), nullable=False),
        sa.Column("totals_snapshot", sa.JSON(), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("calculated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("period_id", "sequence", name="uq_payroll_run_period_sequence"),
    )
    op.create_index("ix_payroll_runs_period_id", "payroll_runs", ["period_id"])
    op.create_index("ix_payroll_runs_status", "payroll_runs", ["status"])

    op.create_table(
        "payslips",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("payroll_run_id", sa.Integer(), sa.ForeignKey("payroll_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("employee_id", sa.Integer(), sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("employee_code_snapshot", sa.String(length=40), nullable=False),
        sa.Column("employee_name_snapshot", sa.String(length=220), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("rules_code_snapshot", sa.String(length=60), nullable=False),
        sa.Column("rules_version_snapshot", sa.String(length=40), nullable=False),
        sa.Column("calculation_snapshot", sa.JSON(), nullable=False),
        sa.Column("totals_snapshot", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("payroll_run_id", "employee_id", name="uq_payslip_run_employee"),
    )
    op.create_index("ix_payslips_payroll_run_id", "payslips", ["payroll_run_id"])
    op.create_index("ix_payslips_employee_id", "payslips", ["employee_id"])

    op.create_table(
        "payslip_lines",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("payslip_id", sa.Integer(), sa.ForeignKey("payslips.id", ondelete="CASCADE"), nullable=False),
        sa.Column("component_code_snapshot", sa.String(length=50), nullable=False),
        sa.Column("component_name_snapshot", sa.String(length=180), nullable=False),
        sa.Column("kind_snapshot", sa.String(length=30), nullable=False),
        sa.Column("amount_snapshot", sa.Numeric(14, 2), nullable=False),
        sa.Column("taxable_for_irg_snapshot", sa.Boolean(), nullable=False),
        sa.Column("subject_to_social_security_snapshot", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_payslip_lines_payslip_id", "payslip_lines", ["payslip_id"])


def downgrade() -> None:
    op.drop_index("ix_payslip_lines_payslip_id", table_name="payslip_lines")
    op.drop_table("payslip_lines")
    op.drop_index("ix_payslips_employee_id", table_name="payslips")
    op.drop_index("ix_payslips_payroll_run_id", table_name="payslips")
    op.drop_table("payslips")
    op.drop_index("ix_payroll_runs_status", table_name="payroll_runs")
    op.drop_index("ix_payroll_runs_period_id", table_name="payroll_runs")
    op.drop_table("payroll_runs")
    op.drop_index("ix_payroll_periods_status", table_name="payroll_periods")
    op.drop_index("ix_payroll_periods_organization_id", table_name="payroll_periods")
    op.drop_table("payroll_periods")
