from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class LearningPreferenceInput(BaseModel):
    preferred_language: str = Field(default="English", min_length=2, max_length=30)
    explanation_style: Literal[
        "step_by_step", "simple_language", "examples_first", "visual", "socratic"
    ] = "step_by_step"
    daily_study_minutes: int = Field(default=30, ge=5, le=600)
    budget_preference: Literal["free", "affordable", "flexible"] = "free"
    content_formats: list[Literal["text", "video", "audio", "diagram", "practice", "project"]] = Field(
        default_factory=lambda: ["text", "video", "practice"], max_length=6
    )


class LearnerProfileInput(BaseModel):
    education_level: Literal[
        "school", "diploma", "undergraduate", "postgraduate", "doctoral",
        "working_professional", "independent_learner"
    ] | None = None
    degree: str | None = Field(default=None, max_length=100)
    field_of_study: str | None = Field(default=None, max_length=100)
    branch: str | None = Field(default=None, max_length=100)
    semester: int | None = Field(default=None, ge=1, le=20)
    institution: str | None = Field(default=None, max_length=180)
    experience_level: Literal["beginner", "intermediate", "advanced"] | None = None
    primary_goal: str | None = Field(default=None, max_length=180)
    career_goal: str | None = Field(default=None, max_length=180)
    interests: list[str] = Field(default_factory=list, max_length=30)


class OnboardingInput(BaseModel):
    profile: LearnerProfileInput
    preferences: LearningPreferenceInput = Field(default_factory=LearningPreferenceInput)


class LearnerProfileResponse(LearnerProfileInput):
    model_config = ConfigDict(from_attributes=True)
    user_id: str
    onboarding_completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class LearningPreferenceResponse(LearningPreferenceInput):
    model_config = ConfigDict(from_attributes=True)
    user_id: str
    updated_at: datetime


class LearnerBundleResponse(BaseModel):
    profile: LearnerProfileResponse
    preferences: LearningPreferenceResponse


class OnboardingStatusResponse(BaseModel):
    completed: bool
    completed_at: datetime | None
