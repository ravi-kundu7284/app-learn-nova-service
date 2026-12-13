from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ConversationCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    context_type: Literal["general", "lesson", "dsa", "roadmap"] = "general"
    context_id: str | None = Field(default=None, max_length=80)


class ConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    context_type: str
    context_id: str | None = None
    updated_at: datetime


class ChatMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    role: str
    content: str
    teaching_style: str | None = None
    created_at: datetime


class ConversationDetailResponse(ConversationSummary):
    messages: list[ChatMessageResponse] = Field(default_factory=list)


class ConversationMessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    topic: str = Field(default="General learning", min_length=1, max_length=160)
    teaching_style: Literal[
        "step_by_step", "simple_language", "examples_first", "visual", "socratic"
    ] = "step_by_step"


class AIQuotaResponse(BaseModel):
    plan: str
    tutor_turns_used: int
    tutor_turns_limit: int
    generations_used: int
    generations_limit: int


class DSADraftGenerateRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=160)
    pattern: str = Field(default="Sliding Window", min_length=2, max_length=80)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    branch: str = Field(default="Computer Science", min_length=2, max_length=100)
    trend_focus: str = Field(default="Campus Placement & Product Interviews", max_length=120)


class DSATestCase(BaseModel):
    args: list[Any] = Field(default_factory=list)
    expected: Any
    explanation: str = ""


class DSADraftPayload(BaseModel):
    title: str
    slug: str
    pattern: str
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    trend_tags: list[str] = Field(default_factory=list)
    branch_tags: list[str] = Field(default_factory=list)
    statement_md: str
    constraints_md: str = ""
    examples: list[dict[str, Any]] = Field(default_factory=list)
    edge_cases: list[str] = Field(default_factory=list)
    hints: list[str] = Field(default_factory=list)
    function_name: str = "solve"
    starter_code: dict[str, str] = Field(default_factory=dict)
    reference_solution: str
    public_tests: list[DSATestCase] = Field(default_factory=list)
    hidden_tests: list[DSATestCase] = Field(default_factory=list)
    expected_time_complexity: str = "O(n)"
    expected_space_complexity: str = "O(1)"


class LessonSummaryResponse(BaseModel):
    id: str
    slug: str
    order_index: int
    lesson_type: str
    title: str
    summary: str
    estimated_minutes: int
    status: str = "not_started"
    completed_tasks: list[str] = Field(default_factory=list)


class ModuleDetailResponse(BaseModel):
    id: str
    order_index: int
    title: str
    summary: str
    lessons: list[LessonSummaryResponse] = Field(default_factory=list)


class TrackSummaryResponse(BaseModel):
    id: str
    slug: str
    title: str
    branch: str
    category: str
    level: str
    access_tier: str
    estimated_hours: int
    icon: str
    color: str
    description: str
    outcome: str
    lessons_count: int = 0
    progress_pct: int = 0
    next_lesson_slug: str | None = None


class TrackDetailResponse(TrackSummaryResponse):
    modules: list[ModuleDetailResponse] = Field(default_factory=list)


class LessonDetailResponse(BaseModel):
    id: str
    slug: str
    track_slug: str
    track_title: str
    branch: str
    lesson_type: str
    title: str
    summary: str
    content_md: str
    tasks: list[dict[str, Any]] = Field(default_factory=list)
    starter_code: str = ""
    estimated_minutes: int
    status: str = "not_started"
    completed_tasks: list[str] = Field(default_factory=list)
    submission_notes: str = ""
    siblings: list[LessonSummaryResponse] = Field(default_factory=list)


class LessonProgressUpdateRequest(BaseModel):
    completed_tasks: list[str] = Field(default_factory=list)
    mark_completed: bool = False
    submission_notes: str = Field(default="", max_length=4000)
    minutes_spent: int = Field(default=10, ge=1, le=240)


class DSAProblemSummary(BaseModel):
    id: str
    slug: str
    title: str
    pattern: str
    difficulty: str
    trend_score: int
    trend_tags: list[str]
    branch_tags: list[str]
    expected_time_complexity: str
    solved: bool = False


class DSAProblemDetail(DSAProblemSummary):
    statement_md: str
    constraints_md: str
    examples: list[dict[str, Any]]
    edge_cases: list[str]
    hints_count: int
    function_name: str
    starter_code: dict[str, str]
    expected_space_complexity: str
    source: str


class DSACodeRunRequest(BaseModel):
    language: Literal["python", "javascript"] = "python"
    code: str = Field(min_length=1, max_length=20000)


class DSATestCaseOutcome(BaseModel):
    index: int
    passed: bool
    input_preview: str = ""
    expected_preview: str = ""
    actual_preview: str = ""
    error: str = ""


class DSACodeRunResponse(BaseModel):
    verdict: str
    passed_tests: int
    total_tests: int
    runtime_ms: int
    feedback: str
    cases: list[DSATestCaseOutcome] = Field(default_factory=list)


class DSAHintRequest(BaseModel):
    hint_level: int = Field(default=1, ge=1, le=3)


class DSAHintResponse(BaseModel):
    hint_level: int
    hint: str
    total_hints: int


class RoadmapMilestoneResponse(BaseModel):
    id: str
    order_index: int
    title: str
    description: str
    track_slug: str | None = None
    lesson_slug: str | None = None
    status: str
    progress_pct: int


class RoadmapResponse(BaseModel):
    id: str
    title: str
    branch: str
    target_role: str
    daily_minutes: int
    estimated_weeks: int
    overall_progress_pct: int
    milestones: list[RoadmapMilestoneResponse] = Field(default_factory=list)


class RoadmapGenerateRequest(BaseModel):
    target_role: str | None = Field(default=None, max_length=160)
    branch: str | None = Field(default=None, max_length=100)
    daily_minutes: int | None = Field(default=None, ge=10, le=360)


class SkillMasteryItem(BaseModel):
    skill_name: str
    branch: str
    mastery_pct: int
    weak_flag: bool


class PlanItemResponse(BaseModel):
    id: str
    title: str
    subtitle: str
    status: str
    href: str


class WeeklyBar(BaseModel):
    day: str
    minutes: int
    pct: int


class DashboardSummaryResponse(BaseModel):
    branch: str
    plan: str
    budget_preference: str
    streak_days: int
    weekly_minutes: int
    lessons_completed: int
    dsa_solved: int
    continue_lesson: dict[str, Any] | None = None
    recommended_tracks: list[TrackSummaryResponse] = Field(default_factory=list)
    today_plan: list[PlanItemResponse] = Field(default_factory=list)
    weekly_bars: list[WeeklyBar] = Field(default_factory=list)
    skills: list[SkillMasteryItem] = Field(default_factory=list)


class PlanResponse(BaseModel):
    plan: Literal["free", "plus", "scholarship"]
    status: str
    scholarship_note: str | None = None


class PlanUpdateRequest(BaseModel):
    plan: Literal["free", "plus", "scholarship"]
    scholarship_note: str | None = Field(default=None, max_length=240)


class ContentDraftResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    content_type: str
    branch: str
    topic: str
    difficulty: str
    payload_json: dict[str, Any]
    validation_status: str
    validation_log: str
    review_status: str
    created_at: datetime


class AdminDraftGenerateRequest(BaseModel):
    content_type: Literal["dsa_problem", "byte_project", "lesson", "quiz"] = "dsa_problem"
    branch: str = Field(default="Computer Science", max_length=100)
    topic: str = Field(min_length=2, max_length=160)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    pattern: str = Field(default="Sliding Window", max_length=80)


class AdminOverviewResponse(BaseModel):
    total_learners: int
    published_tracks: int
    published_dsa_problems: int
    drafts_pending_review: int
    ai_turns_today: int


class AdminAIConfigResponse(BaseModel):
    provider: str
    base_url: str
    model: str
    is_active: bool
    configured: bool
    source: Literal["admin_db", "env", "unconfigured"]
    masked_api_key: str = ""
    has_db_key: bool = False
    updated_at: datetime | None = None


class AdminAIConfigUpdateRequest(BaseModel):
    provider: Literal["openai", "openrouter", "groq", "custom"] = "openai"
    base_url: str = Field(default="https://api.openai.com/v1", min_length=8, max_length=320)
    model: str = Field(default="gpt-4o-mini", min_length=1, max_length=120)
    api_key: str | None = Field(default=None, max_length=400)
    is_active: bool = True


class AdminAIConfigTestRequest(BaseModel):
    provider: Literal["openai", "openrouter", "groq", "custom"] | None = None
    base_url: str | None = Field(default=None, max_length=320)
    model: str | None = Field(default=None, max_length=120)
    api_key: str | None = Field(default=None, max_length=400)


class AdminAIConfigTestResponse(BaseModel):
    ok: bool
    provider: str
    model: str
    latency_ms: int
    reply_preview: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class AIOperationUsageItem(BaseModel):
    operation: str
    requests_count: int
    total_tokens: int
    estimated_cost_usd: float
    estimated_cost_inr: float


class UserAIUsageLogItem(BaseModel):
    id: str
    operation: str
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost_usd: float
    estimated_cost_inr: float
    is_estimated_tokens: bool
    created_at: datetime


class UserAIUsageResponse(BaseModel):
    days: int
    quota: AIQuotaResponse
    total_requests: int
    period_tutor_turns: int
    period_generations: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost_usd: float
    estimated_cost_inr: float
    by_operation: list[AIOperationUsageItem] = Field(default_factory=list)
    recent_logs: list[UserAIUsageLogItem] = Field(default_factory=list)


class AdminUserAIUsageItem(BaseModel):
    user_id: str
    email: str
    full_name: str
    role: str
    plan: str
    requests_count: int
    tutor_turns: int
    generations_count: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost_usd: float
    estimated_cost_inr: float
    last_active_at: datetime | None = None


class AdminAIUsageReportResponse(BaseModel):
    days: int
    total_users: int
    active_ai_users: int
    total_requests: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    total_cost_usd: float
    total_cost_inr: float
    by_operation: list[AIOperationUsageItem] = Field(default_factory=list)
    users: list[AdminUserAIUsageItem] = Field(default_factory=list)
