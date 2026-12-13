"""Add Sprint 8 studio_lesson_links and studio_synced_releases tables."""

import sqlalchemy as sa
from alembic import op

revision = "0007_studio_integration"
down_revision = "0006_ai_settings_and_usage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "studio_lesson_links",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "lesson_id",
            sa.String(length=36),
            sa.ForeignKey("lessons.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "track_id",
            sa.String(length=36),
            sa.ForeignKey("tracks.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "module_id",
            sa.String(length=36),
            sa.ForeignKey("modules.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("studio_tenant_id", sa.String(length=36), nullable=False, server_default=""),
        sa.Column("studio_project_id", sa.String(length=36), nullable=False),
        sa.Column("studio_project_title", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("active_release_id", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("active_release_tag", sa.String(length=32), nullable=False, server_default=""),
        sa.Column("sync_status", sa.String(length=30), nullable=False, server_default="linked"),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_by",
            sa.String(length=36),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("lesson_id", name="uq_studio_lesson_link_lesson"),
    )
    op.create_index("ix_studio_lesson_links_lesson_id", "studio_lesson_links", ["lesson_id"])
    op.create_index("ix_studio_lesson_links_track_id", "studio_lesson_links", ["track_id"])
    op.create_index("ix_studio_lesson_links_module_id", "studio_lesson_links", ["module_id"])
    op.create_index(
        "ix_studio_lesson_links_studio_project_id", "studio_lesson_links", ["studio_project_id"]
    )

    op.create_table(
        "studio_synced_releases",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "link_id",
            sa.String(length=36),
            sa.ForeignKey("studio_lesson_links.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "lesson_id",
            sa.String(length=36),
            sa.ForeignKey("lessons.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("studio_release_id", sa.String(length=64), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("release_tag", sa.String(length=32), nullable=False, server_default="v1"),
        sa.Column("language", sa.String(length=30), nullable=False, server_default="English"),
        sa.Column("title", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("resolution", sa.String(length=20), nullable=False, server_default="720p"),
        sa.Column("duration_seconds", sa.Float(), nullable=False, server_default="0"),
        sa.Column("video_s3_key", sa.String(length=320), nullable=False, server_default=""),
        sa.Column("thumbnail_s3_key", sa.String(length=320), nullable=False, server_default=""),
        sa.Column("subtitle_vtt", sa.Text(), nullable=False, server_default=""),
        sa.Column("chapters_json", sa.JSON(), nullable=False),
        sa.Column("manifest_sha256", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("is_published", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("synced_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("studio_release_id", name="uq_studio_synced_releases_release_id"),
    )
    op.create_index("ix_studio_synced_releases_link_id", "studio_synced_releases", ["link_id"])
    op.create_index("ix_studio_synced_releases_lesson_id", "studio_synced_releases", ["lesson_id"])
    op.create_index(
        "ix_studio_synced_releases_is_published", "studio_synced_releases", ["is_published"]
    )
    op.create_index(
        "ix_studio_synced_releases_is_current", "studio_synced_releases", ["is_current"]
    )


def downgrade() -> None:
    op.drop_index("ix_studio_synced_releases_is_current", table_name="studio_synced_releases")
    op.drop_index("ix_studio_synced_releases_is_published", table_name="studio_synced_releases")
    op.drop_index("ix_studio_synced_releases_lesson_id", table_name="studio_synced_releases")
    op.drop_index("ix_studio_synced_releases_link_id", table_name="studio_synced_releases")
    op.drop_table("studio_synced_releases")

    op.drop_index("ix_studio_lesson_links_studio_project_id", table_name="studio_lesson_links")
    op.drop_index("ix_studio_lesson_links_module_id", table_name="studio_lesson_links")
    op.drop_index("ix_studio_lesson_links_track_id", table_name="studio_lesson_links")
    op.drop_index("ix_studio_lesson_links_lesson_id", table_name="studio_lesson_links")
    op.drop_table("studio_lesson_links")
