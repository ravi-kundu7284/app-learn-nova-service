"""add private s3 document assets table

Revision ID: 0004_documents
Revises: 0003_learning_platform
"""
import sqlalchemy as sa
from alembic import op

revision = "0004_documents"
down_revision = "0003_learning_platform"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "document_assets",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "owner_id",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False, server_default="learner_doc"),
        sa.Column("s3_key", sa.String(length=320), unique=True, nullable=False),
        sa.Column("content_type", sa.String(length=120), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column(
            "is_public_course_resource",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_document_assets_owner_id", "document_assets", ["owner_id"])


def downgrade() -> None:
    op.drop_index("ix_document_assets_owner_id", table_name="document_assets")
    op.drop_table("document_assets")
