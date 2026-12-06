"""Add attendance records and freeze attendance facts on payslips.

Revision ID: 0005_attendance_records
"""
from alembic import op
import sqlalchemy as sa

revision = "0005_attendance_records"
down_revision = "0004_payroll_cycles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "attendance_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("employee_id", sa.Integer(), sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("work_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("worked_hours", sa.Numeric(6, 2), nullable=False, server_default="0"),
        sa.Column("overtime_hours", sa.Numeric(6, 2), nullable=False, server_default="0"),
        sa.Column("absence_days", sa.Numeric(3, 1), nullable=False, server_default="0"),
        sa.Column("is_paid_absence", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("entered_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("employee_id", "work_date", name="uq_attendance_employee_work_date"),
        sa.CheckConstraint("absence_days IN (0, 0.5, 1)", name="ck_attendance_absence_days"),
        sa.CheckConstraint("worked_hours >= 0", name="ck_attendance_worked_hours_nonnegative"),
        sa.CheckConstraint("overtime_hours >= 0", name="ck_attendance_overtime_hours_nonnegative"),
    )
    op.create_index("ix_attendance_records_organization_id", "attendance_records", ["organization_id"])
    op.create_index("ix_attendance_records_employee_id", "attendance_records", ["employee_id"])
    op.create_index("ix_attendance_records_work_date", "attendance_records", ["work_date"])
    op.add_column("payslips", sa.Column("attendance_snapshot", sa.JSON(), nullable=False, server_default=sa.text("'[]'")))


def downgrade() -> None:
    op.drop_column("payslips", "attendance_snapshot")
    op.drop_index("ix_attendance_records_work_date", table_name="attendance_records")
    op.drop_index("ix_attendance_records_employee_id", table_name="attendance_records")
    op.drop_index("ix_attendance_records_organization_id", table_name="attendance_records")
    op.drop_table("attendance_records")
