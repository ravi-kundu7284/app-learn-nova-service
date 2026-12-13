"""add ai video studio models

Revision ID: 0005_video_studio
Revises: 0004_documents
"""
import sqlalchemy as sa
from alembic import op

revision = "0005_video_studio"
down_revision = "0004_documents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "video_teacher_profiles",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("slug", sa.String(length=120), unique=True, nullable=False),
        sa.Column("persona_description", sa.Text(), nullable=False, server_default=""),
        sa.Column("provider", sa.String(length=40), nullable=False, server_default="heygen"),
        sa.Column("external_avatar_id", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("thumbnail_url", sa.String(length=320), nullable=False, server_default=""),
        sa.Column("supported_languages", sa.JSON(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_video_teacher_profiles_slug", "video_teacher_profiles", ["slug"])

    op.create_table(
        "video_voice_profiles",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("language", sa.String(length=30), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False, server_default="azure_speech"),
        sa.Column("external_voice_id", sa.String(length=120), nullable=False),
        sa.Column("locale", sa.String(length=30), nullable=False, server_default="en-IN"),
        sa.Column("speaking_rate", sa.String(length=20), nullable=False, server_default="1.0"),
        sa.Column("pitch", sa.String(length=20), nullable=False, server_default="0%"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_video_voice_profiles_language", "video_voice_profiles", ["language"])

    op.create_table(
        "video_projects",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("lesson_id", sa.String(length=36), sa.ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False),
        sa.Column("track_id", sa.String(length=36), sa.ForeignKey("tracks.id", ondelete="SET NULL"), nullable=True),
        sa.Column("module_id", sa.String(length=36), sa.ForeignKey("modules.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_by", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("branch", sa.String(length=100), nullable=False),
        sa.Column("topic", sa.String(length=200), nullable=False),
        sa.Column("target_duration_minutes", sa.Integer(), nullable=False, server_default="15"),
        sa.Column("target_languages", sa.JSON(), nullable=False),
        sa.Column("teacher_profile_id", sa.String(length=36), sa.ForeignKey("video_teacher_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("voice_profile_id", sa.String(length=36), sa.ForeignKey("video_voice_profiles.id", ondelete="SET NULL"), nullable=True),
        sa.Column("production_plan_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="draft"),
        sa.Column("current_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("estimated_cost_inr", sa.Float(), nullable=False, server_default="0"),
        sa.Column("actual_cost_inr", sa.Float(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_video_projects_lesson_id", "video_projects", ["lesson_id"])
    op.create_index("ix_video_projects_status", "video_projects", ["status"])

    op.create_table(
        "video_scripts",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("project_id", sa.String(length=36), sa.ForeignKey("video_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("sections_json", sa.JSON(), nullable=False),
        sa.Column("full_narration_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("word_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("estimated_duration_seconds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="draft"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_video_scripts_project_id", "video_scripts", ["project_id"])

    op.create_table(
        "video_language_versions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("project_id", sa.String(length=36), sa.ForeignKey("video_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("script_id", sa.String(length=36), sa.ForeignKey("video_scripts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("language", sa.String(length=30), nullable=False),
        sa.Column("sections_json", sa.JSON(), nullable=False),
        sa.Column("translated_narration_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("subtitle_srt", sa.Text(), nullable=False, server_default=""),
        sa.Column("subtitle_vtt", sa.Text(), nullable=False, server_default=""),
        sa.Column("approval_status", sa.String(length=24), nullable=False, server_default="draft"),
        sa.Column("approved_by", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("project_id", "script_id", "language", name="uq_video_lang_script"),
    )
    op.create_index("ix_video_language_versions_project_id", "video_language_versions", ["project_id"])

    op.create_table(
        "video_assets",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("project_id", sa.String(length=36), sa.ForeignKey("video_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("language", sa.String(length=30), nullable=True),
        sa.Column("asset_type", sa.String(length=40), nullable=False),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("section_key", sa.String(length=60), nullable=False, server_default=""),
        sa.Column("s3_key", sa.String(length=320), nullable=False, server_default=""),
        sa.Column("local_path", sa.String(length=320), nullable=False, server_default=""),
        sa.Column("duration_seconds", sa.Float(), nullable=False, server_default="0"),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_video_assets_project_id", "video_assets", ["project_id"])

    op.create_table(
        "video_generation_jobs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("project_id", sa.String(length=36), sa.ForeignKey("video_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_type", sa.String(length=40), nullable=False),
        sa.Column("language", sa.String(length=30), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="queued"),
        sa.Column("progress_pct", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_retries", sa.Integer(), nullable=False, server_default="2"),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("result_json", sa.JSON(), nullable=False),
        sa.Column("logs_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("error_message", sa.Text(), nullable=False, server_default=""),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_video_generation_jobs_project_id", "video_generation_jobs", ["project_id"])
    op.create_index("ix_video_generation_jobs_status", "video_generation_jobs", ["status"])

    op.create_table(
        "video_outputs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("project_id", sa.String(length=36), sa.ForeignKey("video_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("lesson_id", sa.String(length=36), sa.ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("language", sa.String(length=30), nullable=False),
        sa.Column("resolution", sa.String(length=20), nullable=False, server_default="1080p"),
        sa.Column("duration_seconds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("video_s3_key", sa.String(length=320), nullable=False, server_default=""),
        sa.Column("thumbnail_s3_key", sa.String(length=320), nullable=False, server_default=""),
        sa.Column("subtitle_vtt_s3_key", sa.String(length=320), nullable=False, server_default=""),
        sa.Column("chapters_json", sa.JSON(), nullable=False),
        sa.Column("qc_report_json", sa.JSON(), nullable=False),
        sa.Column("is_published", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_video_outputs_project_id", "video_outputs", ["project_id"])
    op.create_index("ix_video_outputs_lesson_id", "video_outputs", ["lesson_id"])

    op.create_table(
        "video_reviews",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("project_id", sa.String(length=36), sa.ForeignKey("video_projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("reviewer_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("decision", sa.String(length=24), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("qc_checks_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "video_provider_usage",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("project_id", sa.String(length=36), sa.ForeignKey("video_projects.id", ondelete="SET NULL"), nullable=True),
        sa.Column("job_id", sa.String(length=36), sa.ForeignKey("video_generation_jobs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("provider", sa.String(length=40), nullable=False),
        sa.Column("operation", sa.String(length=60), nullable=False),
        sa.Column("units_consumed", sa.Float(), nullable=False, server_default="0"),
        sa.Column("unit_type", sa.String(length=30), nullable=False, server_default="characters"),
        sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("cost_inr", sa.Float(), nullable=False, server_default="0"),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "video_learner_playbacks",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("lesson_id", sa.String(length=36), sa.ForeignKey("lessons.id", ondelete="CASCADE"), nullable=False),
        sa.Column("language", sa.String(length=30), nullable=False, server_default="English"),
        sa.Column("last_position_seconds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "lesson_id", name="uq_video_playback_user_lesson"),
    )


def downgrade() -> None:
    for table in (
        "video_learner_playbacks",
        "video_provider_usage",
        "video_reviews",
        "video_outputs",
        "video_generation_jobs",
        "video_assets",
        "video_language_versions",
        "video_scripts",
        "video_projects",
        "video_voice_profiles",
        "video_teacher_profiles",
    ):
        op.drop_table(table)
