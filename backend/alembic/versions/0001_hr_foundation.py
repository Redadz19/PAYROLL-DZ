"""Create the initial HR foundation schema.

This baseline delegates table creation to the SQLAlchemy metadata so the first
migration stays aligned with the initial model set. Future schema changes must
use explicit Alembic operations generated from model diffs.
"""
from alembic import op

from app.db.session import Base
from app.db import models  # noqa: F401 - register all mapped tables

revision = "0001_hr_foundation"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    # Keep this baseline migration stable: newer tables belong in later revisions.\n    tables = [table for table in Base.metadata.sorted_tables if table.name != "payroll_rule_sets"]\n    Base.metadata.create_all(bind=bind, tables=tables, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    tables = [table for table in Base.metadata.sorted_tables if table.name != "payroll_rule_sets"]\n    Base.metadata.drop_all(bind=bind, tables=tables, checkfirst=True)
