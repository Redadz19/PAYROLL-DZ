"""Track employee end-of-service dates for final payroll proration.

Revision ID: 0011_employee_end_date
"""
from alembic import op
import sqlalchemy as sa

revision = "0011_employee_end_date"
down_revision = "0010_merge_overtime_work_schedules"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("employees", sa.Column("employment_end_date", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("employees", "employment_end_date")
