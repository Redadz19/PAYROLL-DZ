"""Add approval metadata for overtime attendance records.

Revision ID: 0009_overtime_approval
Revises: 0008_leave_requests
"""
from alembic import op
import sqlalchemy as sa

revision = "0009_overtime_approval"
down_revision = "0008_leave_requests"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Batch mode keeps this migration compatible with SQLite and PostgreSQL.
    with op.batch_alter_table("attendance_records") as batch_op:
        batch_op.add_column(sa.Column("overtime_approved", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch_op.add_column(sa.Column("overtime_approved_by_user_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_attendance_overtime_approved_by_user",
            "users", ["overtime_approved_by_user_id"], ["id"],
        )
        batch_op.add_column(sa.Column("overtime_approved_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("attendance_records") as batch_op:
        batch_op.drop_column("overtime_approved_at")
        batch_op.drop_constraint("fk_attendance_overtime_approved_by_user", type_="foreignkey")
        batch_op.drop_column("overtime_approved_by_user_id")
        batch_op.drop_column("overtime_approved")
