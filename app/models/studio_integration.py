"""Sprint 8 models linking Learnova lessons cleanly to external AI Video Studio releases.

Reuses Learnova's canonical Track, Module, Lesson, DocumentAsset, and User tables
without duplicating course/lesson entities.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class StudioLessonLink(Base):
    __tablename__ = "studio_lesson_links"
    __table_args__ = (UniqueConstraint("lesson_id", name="uq_studio_lesson_link_lesson"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    lesson_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("lessons.id", ondelete="CASCADE"), index=True, nullable=False
    )
    track_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("tracks.id", ondelete="SET NULL"), index=True, nullable=True
    )
    module_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("modules.id", ondelete="SET NULL"), index=True, nullable=True
    )
    studio_tenant_id: Mapped[str] = mapped_column(String(36), default="", nullable=False)
    studio_project_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    studio_project_title: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    active_release_id: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    active_release_tag: Mapped[str] = mapped_column(String(32), default="", nullable=False)
    sync_status: Mapped[str] = mapped_column(String(30), default="linked", nullable=False)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class StudioSyncedRelease(Base):
    __tablename__ = "studio_synced_releases"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    link_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("studio_lesson_links.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    lesson_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("lessons.id", ondelete="CASCADE"), index=True, nullable=False
    )
    studio_release_id: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False
    )
    version_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    release_tag: Mapped[str] = mapped_column(String(32), default="v1", nullable=False)
    language: Mapped[str] = mapped_column(String(30), default="English", nullable=False)
    title: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    resolution: Mapped[str] = mapped_column(String(20), default="720p", nullable=False)
    duration_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    video_s3_key: Mapped[str] = mapped_column(String(320), default="", nullable=False)
    thumbnail_s3_key: Mapped[str] = mapped_column(String(320), default="", nullable=False)
    subtitle_vtt: Mapped[str] = mapped_column(Text, default="", nullable=False)
    chapters_json: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    manifest_sha256: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    is_published: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    is_current: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
