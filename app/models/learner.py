import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, JSON, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class LearnerProfile(Base):
    __tablename__ = "learner_profiles"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    education_level: Mapped[str | None] = mapped_column(String(40), nullable=True)
    degree: Mapped[str | None] = mapped_column(String(100), nullable=True)
    field_of_study: Mapped[str | None] = mapped_column(String(100), nullable=True)
    branch: Mapped[str | None] = mapped_column(String(100), nullable=True)
    semester: Mapped[int | None] = mapped_column(Integer, nullable=True)
    institution: Mapped[str | None] = mapped_column(String(180), nullable=True)
    experience_level: Mapped[str | None] = mapped_column(String(40), nullable=True)
    primary_goal: Mapped[str | None] = mapped_column(String(180), nullable=True)
    career_goal: Mapped[str | None] = mapped_column(String(180), nullable=True)
    interests: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    onboarding_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class LearningPreference(Base):
    __tablename__ = "learning_preferences"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    preferred_language: Mapped[str] = mapped_column(String(30), default="English", nullable=False)
    explanation_style: Mapped[str] = mapped_column(
        String(40), default="step_by_step", nullable=False
    )
    daily_study_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    budget_preference: Mapped[str] = mapped_column(String(30), default="free", nullable=False)
    content_formats: Mapped[list] = mapped_column(
        JSON, default=lambda: ["text", "video", "practice"], nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
