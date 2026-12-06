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
    op.add_column("attendance_records", sa.Column("overtime_approved", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("attendance_records", sa.Column("overtime_approved_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True))
    op.add_column("attendance_records", sa.Column("overtime_approved_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("attendance_records", "overtime_approved_at")
    op.drop_column("attendance_records", "overtime_approved_by_user_id")
    op.drop_column("attendance_records", "overtime_approved")
