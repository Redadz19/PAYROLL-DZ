"""Persist versioned, source-traceable payroll rule sets.

Revision ID: 0002_payroll_rule_sets
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_payroll_rule_sets"
down_revision = "0001_hr_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "payroll_rule_sets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=True),
        sa.Column("code", sa.String(length=60), nullable=False),
        sa.Column("version", sa.String(length=40), nullable=False),
        sa.Column("name_ar", sa.String(length=180), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="draft"),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="DZD"),
        sa.Column("calculation_config", sa.JSON(), nullable=False),
        sa.Column("legal_sources", sa.JSON(), nullable=False),
        sa.Column("verification_note", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("validated_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("validated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "organization_id", "code", "version",
            name="uq_payroll_rules_org_code_version",
        ),
    )
    op.create_index("ix_payroll_rule_sets_organization_id", "payroll_rule_sets", ["organization_id"])
    op.create_index("ix_payroll_rule_sets_code", "payroll_rule_sets", ["code"])
    op.create_index("ix_payroll_rule_sets_status", "payroll_rule_sets", ["status"])


def downgrade() -> None:
    op.drop_index("ix_payroll_rule_sets_status", table_name="payroll_rule_sets")
    op.drop_index("ix_payroll_rule_sets_code", table_name="payroll_rule_sets")
    op.drop_index("ix_payroll_rule_sets_organization_id", table_name="payroll_rule_sets")
    op.drop_table("payroll_rule_sets")
