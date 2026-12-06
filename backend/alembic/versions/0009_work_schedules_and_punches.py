"""Add weekly work schedules and daily punch timestamps.

Revision ID: 0009_work_schedules_and_punches
"""
from alembic import op
import sqlalchemy as sa

revision = "0009_work_schedules_and_punches"
down_revision = "0008_leave_requests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "work_schedules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("employee_id", sa.Integer(), sa.ForeignKey("employees.id"), nullable=True),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("break_minutes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("grace_period_minutes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("weekday BETWEEN 0 AND 6", name="ck_work_schedule_weekday"),
        sa.CheckConstraint("end_time > start_time", name="ck_work_schedule_time_range"),
        sa.CheckConstraint("break_minutes >= 0 AND break_minutes <= 600", name="ck_work_schedule_break"),
        sa.CheckConstraint("grace_period_minutes >= 0 AND grace_period_minutes <= 240", name="ck_work_schedule_grace"),
    )
    op.create_index("ix_work_schedules_organization_id", "work_schedules", ["organization_id"])
    op.create_index("ix_work_schedules_employee_id", "work_schedules", ["employee_id"])
    op.add_column("attendance_records", sa.Column("check_in_time", sa.Time(), nullable=True))
    op.add_column("attendance_records", sa.Column("check_out_time", sa.Time(), nullable=True))
    op.add_column("attendance_records", sa.Column("late_minutes", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("attendance_records", sa.Column("early_leave_minutes", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    op.drop_column("attendance_records", "early_leave_minutes")
    op.drop_column("attendance_records", "late_minutes")
    op.drop_column("attendance_records", "check_out_time")
    op.drop_column("attendance_records", "check_in_time")
    op.drop_index("ix_work_schedules_employee_id", table_name="work_schedules")
    op.drop_index("ix_work_schedules_organization_id", table_name="work_schedules")
    op.drop_table("work_schedules")
