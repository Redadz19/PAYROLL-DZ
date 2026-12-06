"""Add pay component catalog and employee pay assignments.

Revision ID: 0003_pay_components
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_pay_components"
down_revision = "0002_payroll_rule_sets"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pay_components",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("code", sa.String(length=50), nullable=False),
        sa.Column("name_ar", sa.String(length=180), nullable=False),
        sa.Column("name_fr", sa.String(length=180), nullable=True),
        sa.Column("kind", sa.String(length=30), nullable=False),
        sa.Column("taxable_for_irg", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("subject_to_social_security", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "code", name="uq_pay_component_org_code"),
    )
    op.create_index("ix_pay_components_organization_id", "pay_components", ["organization_id"])

    op.create_table(
        "employee_pay_components",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("employee_id", sa.Integer(), sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("pay_component_id", sa.Integer(), sa.ForeignKey("pay_components.id"), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("notes", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "employee_id", "pay_component_id", "effective_from",
            name="uq_employee_pay_component_start",
        ),
    )
    op.create_index("ix_employee_pay_components_employee_id", "employee_pay_components", ["employee_id"])
    op.create_index("ix_employee_pay_components_pay_component_id", "employee_pay_components", ["pay_component_id"])


def downgrade() -> None:
    op.drop_index("ix_employee_pay_components_pay_component_id", table_name="employee_pay_components")
    op.drop_index("ix_employee_pay_components_employee_id", table_name="employee_pay_components")
    op.drop_table("employee_pay_components")
    op.drop_index("ix_pay_components_organization_id", table_name="pay_components")
    op.drop_table("pay_components")
