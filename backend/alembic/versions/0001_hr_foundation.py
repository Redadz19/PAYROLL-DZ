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
    Base.metadata.create_all(bind=bind, checkfirst=True)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind, checkfirst=True)
