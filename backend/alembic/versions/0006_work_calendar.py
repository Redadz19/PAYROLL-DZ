"""Add work calendar exceptions and payslip calendar snapshots.

Revision ID: 0006_work_calendar
"""
from alembic import op
import sqlalchemy as sa

revision = "0006_work_calendar"
down_revision = "0005_attendance_records"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "work_calendar_exceptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=True),
        sa.Column("exception_date", sa.Date(), nullable=False),
        sa.Column("day_type", sa.String(length=20), nullable=False, server_default="holiday"),
        sa.Column("name_ar", sa.String(length=180), nullable=False),
        sa.Column("name_fr", sa.String(length=180), nullable=True),
        sa.Column("source_reference", sa.String(length=300), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "exception_date", name="uq_work_calendar_org_date"),
        sa.CheckConstraint("day_type IN ('holiday', 'working_day')", name="ck_work_calendar_day_type"),
    )
    op.create_index("ix_work_calendar_exceptions_organization_id", "work_calendar_exceptions", ["organization_id"])
    op.create_index("ix_work_calendar_exceptions_exception_date", "work_calendar_exceptions", ["exception_date"])
    op.add_column("payslips", sa.Column("calendar_snapshot", sa.JSON(), nullable=False, server_default=sa.text("'[]'")))


def downgrade() -> None:
    op.drop_column("payslips", "calendar_snapshot")
    op.drop_index("ix_work_calendar_exceptions_exception_date", table_name="work_calendar_exceptions")
    op.drop_index("ix_work_calendar_exceptions_organization_id", table_name="work_calendar_exceptions")
    op.drop_table("work_calendar_exceptions")
