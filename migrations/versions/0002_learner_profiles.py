"""add learner profiles and learning preferences

Revision ID: 0002_learner_profiles
Revises: 0001_create_users
"""
import sqlalchemy as sa
from alembic import op

revision = "0002_learner_profiles"
down_revision = "0001_create_users"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "learner_profiles",
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("education_level", sa.String(length=40), nullable=True),
        sa.Column("degree", sa.String(length=100), nullable=True),
        sa.Column("field_of_study", sa.String(length=100), nullable=True),
        sa.Column("branch", sa.String(length=100), nullable=True),
        sa.Column("semester", sa.Integer(), nullable=True),
        sa.Column("institution", sa.String(length=180), nullable=True),
        sa.Column("experience_level", sa.String(length=40), nullable=True),
        sa.Column("primary_goal", sa.String(length=180), nullable=True),
        sa.Column("career_goal", sa.String(length=180), nullable=True),
        sa.Column("interests", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("onboarding_completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "learning_preferences",
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("preferred_language", sa.String(length=30), nullable=False, server_default="English"),
        sa.Column("explanation_style", sa.String(length=40), nullable=False, server_default="step_by_step"),
        sa.Column("daily_study_minutes", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("budget_preference", sa.String(length=30), nullable=False, server_default="free"),
        sa.Column("content_formats", sa.JSON(), nullable=False, server_default=sa.text("'[\"text\", \"video\", \"practice\"]'")),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("learning_preferences")
    op.drop_table("learner_profiles")
