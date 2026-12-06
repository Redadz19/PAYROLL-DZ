"""Add private employee document metadata.

Revision ID: 0007_employee_documents
"""
from alembic import op
import sqlalchemy as sa

revision = "0007_employee_documents"
down_revision = "0006_work_calendar"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "employee_documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id"), nullable=False),
        sa.Column("employee_id", sa.Integer(), sa.ForeignKey("employees.id"), nullable=False),
        sa.Column("document_type", sa.String(length=50), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_key", sa.String(length=80), nullable=False, unique=True),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("checksum_sha256", sa.String(length=64), nullable=False),
        sa.Column("issue_date", sa.Date(), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("notes", sa.String(length=1000), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("uploaded_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "expiry_date IS NULL OR issue_date IS NULL OR expiry_date >= issue_date",
            name="ck_employee_document_dates",
        ),
        sa.CheckConstraint("size_bytes > 0", name="ck_employee_document_size_positive"),
    )
    op.create_index("ix_employee_documents_organization_id", "employee_documents", ["organization_id"])
    op.create_index("ix_employee_documents_employee_id", "employee_documents", ["employee_id"])
    op.create_index("ix_employee_documents_document_type", "employee_documents", ["document_type"])


def downgrade() -> None:
    op.drop_index("ix_employee_documents_document_type", table_name="employee_documents")
    op.drop_index("ix_employee_documents_employee_id", table_name="employee_documents")
    op.drop_index("ix_employee_documents_organization_id", table_name="employee_documents")
    op.drop_table("employee_documents")
