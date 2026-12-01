"""add crio-style tracks, dsa problems, roadmaps, ai conversations, quotas, and drafts

Revision ID: 0003_learning_platform
Revises: 0002_learner_profiles
"""
import sqlalchemy as sa
from alembic import op

revision = "0003_learning_platform"
down_revision = "0002_learner_profiles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "learner_subscriptions",
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("plan", sa.String(length=30), nullable=False, server_default="free"),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="active"),
        sa.Column("scholarship_note", sa.String(length=240), nullable=True),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_table(
        "ai_conversations",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("context_type", sa.String(length=30), nullable=False, server_default="general"),
        sa.Column("context_id", sa.String(length=80), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_ai_conversations_user_id", "ai_conversations", ["user_id"])

    op.create_table(
        "ai_messages",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("conversation_id", sa.String(length=36), sa.ForeignKey("ai_conversations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("teaching_style", sa.String(length=40), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_ai_messages_conversation_id", "ai_messages", ["conversation_id"])

    op.create_table(
        "ai_daily_usage",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("usage_date", sa.Date(), nullable=False),
        sa.Column("tutor_turns", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("generations_count", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("user_id", "usage_date", name="uq_ai_daily_usage_user_date"),
    )
    op.create_index("ix_ai_daily_usage_user_id", "ai_daily_usage", ["user_id"])

    op.create_table(
        "tracks",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("slug", sa.String(length=120), unique=True, nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("branch", sa.String(length=100), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("level", sa.String(length=30), nullable=False, server_default="beginner"),
        sa.Column("access_tier", sa.String(length=20), nullable=False, server_default="free"),
        sa.Column("estimated_hours", sa.Integer(), nullable=False, server_default="6"),
        sa.Column("icon", sa.String(length=16), nullable=False, server_default="⌘"),
        sa.Column("color", sa.String(length=24), nullable=False, server_default="blue"),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("outcome", sa.String(length=240), nullable=False, server_default=""),
        sa.Column("is_published", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_tracks_slug", "tracks", ["slug"])
    op.create_index("ix_tracks_branch", "tracks", ["branch"])

    op.create_table(
        "modules",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("track_id", sa.String(length=36), sa.ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("order_index", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
    )
    op.create_index("ix_modules_track_id", "modules", ["track_id"])

    op.create_table(
        "lessons",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("slug", sa.String(length=120), unique=True, nullable=False),
        sa.Column("module_id", sa.String(length=36), sa.ForeignKey("modules.id", ondelete="CASCADE"), nullable=False),
        sa.Column("order_index", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("lesson_type", sa.String(length=30), nullable=False, server_default="byte_build"),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("content_md", sa.Text(), nullable=False),
        sa.Column("tasks_json", sa.JSON(), nullable=False),
        sa.Column("starter_code", sa.Text(), nullable=False, server_default=""),
        sa.Column("estimated_minutes", sa.Integer(), nullable=False, server_default="15"),
    )
    op.create_index("ix_lessons_slug", "lessons", ["slug"])
    op.create_index("ix_lessons_module_id", "lessons", ["module_id"])

    op.create_table(
        "lesson_progress",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("lesson_id", sa.String(length=36), sa.ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="started"),
        sa.Column("completed_tasks_json", sa.JSON(), nullable=False),
        sa.Column("submission_notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "lesson_id", name="uq_lesson_progress_user_lesson"),
    )

    op.create_table(
        "dsa_problems",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("slug", sa.String(length=120), unique=True, nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("pattern", sa.String(length=80), nullable=False),
        sa.Column("difficulty", sa.String(length=20), nullable=False, server_default="medium"),
        sa.Column("trend_score", sa.Integer(), nullable=False, server_default="80"),
        sa.Column("trend_tags", sa.JSON(), nullable=False),
        sa.Column("branch_tags", sa.JSON(), nullable=False),
        sa.Column("statement_md", sa.Text(), nullable=False),
        sa.Column("constraints_md", sa.Text(), nullable=False, server_default=""),
        sa.Column("examples_json", sa.JSON(), nullable=False),
        sa.Column("edge_cases_json", sa.JSON(), nullable=False),
        sa.Column("hints_json", sa.JSON(), nullable=False),
        sa.Column("function_name", sa.String(length=80), nullable=False, server_default="solve"),
        sa.Column("starter_code_json", sa.JSON(), nullable=False),
        sa.Column("reference_solution", sa.Text(), nullable=False, server_default=""),
        sa.Column("public_tests_json", sa.JSON(), nullable=False),
        sa.Column("hidden_tests_json", sa.JSON(), nullable=False),
        sa.Column("expected_time_complexity", sa.String(length=80), nullable=False, server_default="O(n)"),
        sa.Column("expected_space_complexity", sa.String(length=80), nullable=False, server_default="O(1)"),
        sa.Column("source", sa.String(length=30), nullable=False, server_default="curated"),
        sa.Column("is_published", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_dsa_problems_slug", "dsa_problems", ["slug"])
    op.create_index("ix_dsa_problems_pattern", "dsa_problems", ["pattern"])

    op.create_table(
        "dsa_submissions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("problem_id", sa.String(length=36), sa.ForeignKey("dsa_problems.id", ondelete="CASCADE"), nullable=False),
        sa.Column("language", sa.String(length=24), nullable=False, server_default="python"),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("verdict", sa.String(length=30), nullable=False),
        sa.Column("passed_tests", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_tests", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("runtime_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("feedback", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "user_roadmaps",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("branch", sa.String(length=100), nullable=False),
        sa.Column("target_role", sa.String(length=160), nullable=False),
        sa.Column("daily_minutes", sa.Integer(), nullable=False, server_default="45"),
        sa.Column("estimated_weeks", sa.Integer(), nullable=False, server_default="8"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "roadmap_milestones",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("roadmap_id", sa.String(length=36), sa.ForeignKey("user_roadmaps.id", ondelete="CASCADE"), nullable=False),
        sa.Column("order_index", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("track_slug", sa.String(length=120), nullable=True),
        sa.Column("lesson_slug", sa.String(length=120), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="locked"),
        sa.Column("progress_pct", sa.Integer(), nullable=False, server_default="0"),
    )

    op.create_table(
        "skill_mastery",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("skill_name", sa.String(length=100), nullable=False),
        sa.Column("branch", sa.String(length=100), nullable=False, server_default="General"),
        sa.Column("mastery_pct", sa.Integer(), nullable=False, server_default="25"),
        sa.Column("weak_flag", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("last_practiced_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "skill_name", name="uq_skill_mastery_user_skill"),
    )

    op.create_table(
        "study_activity_logs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("activity_date", sa.Date(), nullable=False),
        sa.Column("minutes_spent", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("source", sa.String(length=30), nullable=False, server_default="lesson"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "content_drafts",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("created_by", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("content_type", sa.String(length=30), nullable=False),
        sa.Column("branch", sa.String(length=100), nullable=False, server_default="Computer Science"),
        sa.Column("topic", sa.String(length=160), nullable=False),
        sa.Column("difficulty", sa.String(length=24), nullable=False, server_default="medium"),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("validation_status", sa.String(length=24), nullable=False, server_default="pending"),
        sa.Column("validation_log", sa.Text(), nullable=False, server_default=""),
        sa.Column("review_status", sa.String(length=24), nullable=False, server_default="needs_review"),
        sa.Column("reviewed_by", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    for table in (
        "content_drafts",
        "study_activity_logs",
        "skill_mastery",
        "roadmap_milestones",
        "user_roadmaps",
        "dsa_submissions",
        "dsa_problems",
        "lesson_progress",
        "lessons",
        "modules",
        "tracks",
        "ai_daily_usage",
        "ai_messages",
        "ai_conversations",
        "learner_subscriptions",
    ):
        op.drop_table(table)
