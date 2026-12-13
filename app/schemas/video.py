from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class TeacherProfileCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=120)
    persona_description: str = Field(default="", max_length=1000)
    provider: Literal["heygen", "custom"] = "heygen"
    external_avatar_id: str = Field(default="", max_length=120)
    thumbnail_url: str = Field(default="", max_length=320)
    supported_languages: list[str] = Field(
        default_factory=lambda: ["English", "Hindi", "Hinglish"]
    )


class TeacherProfileResponse(TeacherProfileCreate):
    model_config = ConfigDict(from_attributes=True)

    id: str
    is_active: bool
    created_at: datetime


class VoiceProfileCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    language: Literal["English", "Hindi", "Hinglish"]
    provider: Literal["azure_speech", "elevenlabs", "edge_tts", "piper"] = "azure_speech"
    external_voice_id: str = Field(min_length=2, max_length=120)
    locale: str = Field(default="en-IN", max_length=30)
    speaking_rate: str = Field(default="1.0", max_length=20)
    pitch: str = Field(default="0%", max_length=20)


class VoiceProfileResponse(VoiceProfileCreate):
    model_config = ConfigDict(from_attributes=True)

    id: str
    is_active: bool
    created_at: datetime


class VideoProjectCreate(BaseModel):
    lesson_id: str = Field(min_length=2, max_length=120)
    branch: str = Field(min_length=2, max_length=100)
    topic: str = Field(min_length=3, max_length=200)
    target_duration_minutes: Literal[15, 30] = 15
    target_languages: list[Literal["English", "Hindi", "Hinglish"]] = Field(
        default_factory=lambda: ["English", "Hindi", "Hinglish"]
    )
    teacher_profile_id: str | None = None
    voice_profile_id: str | None = None


class VideoScriptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    version: int
    sections_json: dict[str, Any]
    full_narration_text: str
    word_count: int
    estimated_duration_seconds: int
    status: str
    created_at: datetime
    updated_at: datetime


class VideoScriptUpdate(BaseModel):
    sections_json: dict[str, Any] | None = None
    full_narration_text: str | None = None
    status: Literal["draft", "approved"] | None = None


class VideoLanguageVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    script_id: str
    language: str
    sections_json: dict[str, Any]
    translated_narration_text: str
    subtitle_srt: str
    subtitle_vtt: str
    approval_status: str
    approved_by: str | None = None
    approved_at: datetime | None = None
    updated_at: datetime


class VideoLanguageVersionUpdate(BaseModel):
    sections_json: dict[str, Any] | None = None
    translated_narration_text: str | None = None
    subtitle_vtt: str | None = None
    approval_status: Literal["draft", "approved", "rejected"] | None = None


class VideoAssetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    language: str | None = None
    asset_type: str
    title: str
    section_key: str
    s3_key: str
    duration_seconds: float
    metadata_json: dict[str, Any]
    created_at: datetime


class VideoGenerationJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    job_type: str
    language: str | None = None
    status: str
    progress_pct: int
    retry_count: int
    max_retries: int
    result_json: dict[str, Any]
    logs_text: str
    error_message: str
    started_at: datetime | None = None
    finished_at: datetime | None = None
    created_at: datetime


class VideoOutputResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    lesson_id: str
    version: int
    language: str
    resolution: str
    duration_seconds: int
    video_s3_key: str
    thumbnail_s3_key: str
    subtitle_vtt_s3_key: str
    chapters_json: list[dict[str, Any]]
    qc_report_json: dict[str, Any]
    is_published: bool
    published_at: datetime | None = None
    created_at: datetime
    playback_url: str | None = None
    thumbnail_url: str | None = None
    subtitle_url: str | None = None


class VideoReviewRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    notes: str = Field(default="", max_length=2000)


class VideoReviewResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    project_id: str
    version: int
    reviewer_id: str
    decision: str
    notes: str
    qc_checks_json: dict[str, Any]
    created_at: datetime


class VideoProjectSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    lesson_id: str
    track_id: str | None = None
    module_id: str | None = None
    branch: str
    topic: str
    target_duration_minutes: int
    target_languages: list[str]
    teacher_profile_id: str | None = None
    voice_profile_id: str | None = None
    production_plan_json: dict[str, Any]
    status: str
    current_version: int
    estimated_cost_inr: float
    actual_cost_inr: float
    created_at: datetime
    updated_at: datetime


class VideoProjectDetailResponse(VideoProjectSummaryResponse):
    scripts: list[VideoScriptResponse] = Field(default_factory=list)
    language_versions: list[VideoLanguageVersionResponse] = Field(default_factory=list)
    assets: list[VideoAssetResponse] = Field(default_factory=list)
    jobs: list[VideoGenerationJobResponse] = Field(default_factory=list)
    outputs: list[VideoOutputResponse] = Field(default_factory=list)
    reviews: list[VideoReviewResponse] = Field(default_factory=list)


class TranslateRequest(BaseModel):
    languages: list[Literal["English", "Hindi", "Hinglish"]] = Field(
        default_factory=lambda: ["English", "Hindi", "Hinglish"]
    )
    run_inline: bool = False


class JobTriggerRequest(BaseModel):
    language: Literal["English", "Hindi", "Hinglish"] | None = None
    voice_profile_id: str | None = None
    teacher_profile_id: str | None = None
    avatar_seconds_budget: int = Field(default=60, ge=15, le=120)
    run_inline: bool = False


class LessonVideoOutputItem(BaseModel):
    id: str
    language: str
    resolution: str
    duration_seconds: int
    video_url: str
    thumbnail_url: str
    subtitle_vtt: str
    chapters: list[dict[str, Any]]
    version: int


class LessonVideosResponse(BaseModel):
    lesson_id: str
    lesson_slug: str
    lesson_title: str
    outputs: list[LessonVideoOutputItem] = Field(default_factory=list)
    last_language: str = "English"
    last_position_seconds: int = 0
    completed: bool = False


class PlaybackUpdateRequest(BaseModel):
    language: Literal["English", "Hindi", "Hinglish"] = "English"
    last_position_seconds: int = Field(default=0, ge=0)
    completed: bool = False


class ProviderStatusItem(BaseModel):
    category: str
    provider: str
    configured: bool
    commercial_ready: bool
    pricing_summary: str
    free_tier: str
    supported_languages: list[str]
    notes: str


class UsageSummaryResponse(BaseModel):
    monthly_budget_inr: float
    total_spent_inr: float
    remaining_budget_inr: float
    total_projects: int
    published_videos: int
    by_provider: list[dict[str, Any]]
