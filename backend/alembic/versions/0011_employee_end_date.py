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
    # The initial baseline creates mapped columns dynamically for fresh databases.
    # Existing installations already at 0010 still need this additive migration.
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("employees")}
    if "employment_end_date" not in columns:
        op.add_column("employees", sa.Column("employment_end_date", sa.Date(), nullable=True))


def downgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("employees")}
    if "employment_end_date" in columns:
        op.drop_column("employees", "employment_end_date")
