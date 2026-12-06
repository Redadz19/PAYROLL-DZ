"""Merge work-schedule and overtime-approval migration heads.

Revision ID: 0010_merge_overtime_work_schedules
Revises: 0009_overtime_approval, 0009_work_schedules_and_punches
"""
revision = "0010_merge_overtime_work_schedules"
down_revision = ("0009_overtime_approval", "0009_work_schedules_and_punches")
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Both parent migrations have already applied their independent schema changes.
    pass


def downgrade() -> None:
    # A merge revision owns no schema objects; downgrade its parents explicitly if needed.
    pass
