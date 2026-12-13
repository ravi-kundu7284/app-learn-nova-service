from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.video import (
    VideoOutput,
    VideoProject,
    VideoProviderUsage,
    VideoTeacherProfile,
    VideoVoiceProfile,
)

# Verified pay-as-you-go rates (USD):
# - Azure AI Speech Standard Neural: $15 / 1M chars ($0.000015/char); 500k/mo free on F0
# - ElevenLabs Multilingual v2: $0.08 / 1k chars ($0.00008/char)
# - HeyGen API avatar segments: ~$0.016/sec (~$1/min) conservative estimate
AZURE_TTS_USD_PER_CHAR = 0.000015
ELEVENLABS_USD_PER_CHAR = 0.00008
HEYGEN_USD_PER_SECOND = 0.016
LLM_USD_PER_1K_TOKENS = 0.0006


def ensure_video_profiles_seeded(db: Session) -> None:
    if db.scalar(select(VideoTeacherProfile.id).limit(1)) is None:
        teachers = [
            VideoTeacherProfile(
                name="Prof. Aarav Sharma",
                slug="prof-aarav-sharma",
                persona_description="Clear, structured engineering & DSA instructor focused on intuition and real systems.",
                provider="heygen",
                external_avatar_id="avatar_aarav_edu_v1",
                supported_languages=["English", "Hindi", "Hinglish"],
            ),
            VideoTeacherProfile(
                name="Dr. Meera Iyer",
                slug="dr-meera-iyer",
                persona_description="Warm AI, Python & Mathematics educator skilled in visual step-by-step explanations.",
                provider="heygen",
                external_avatar_id="avatar_meera_edu_v1",
                supported_languages=["English", "Hindi", "Hinglish"],
            ),
        ]
        db.add_all(teachers)

    if db.scalar(select(VideoVoiceProfile.id).limit(1)) is None:
        voices = [
            VideoVoiceProfile(
                name="Azure Prabha (English India)",
                language="English",
                provider="azure_speech",
                external_voice_id="en-IN-PrabhaNeural",
                locale="en-IN",
                speaking_rate="1.0",
                pitch="0%",
            ),
            VideoVoiceProfile(
                name="Azure Swara (Hindi India)",
                language="Hindi",
                provider="azure_speech",
                external_voice_id="hi-IN-SwaraNeural",
                locale="hi-IN",
                speaking_rate="0.98",
                pitch="0%",
            ),
            VideoVoiceProfile(
                name="Azure Madhur (Hinglish India)",
                language="Hinglish",
                provider="azure_speech",
                external_voice_id="hi-IN-MadhurNeural",
                locale="hi-IN",
                speaking_rate="1.0",
                pitch="0%",
            ),
            VideoVoiceProfile(
                name="ElevenLabs Multilingual v2 (Educator)",
                language="Hinglish",
                provider="elevenlabs",
                external_voice_id="21m00Tcm4TlvDq8ikWAM",
                locale="multilingual",
                speaking_rate="1.0",
                pitch="0%",
            ),
        ]
        db.add_all(voices)
    db.commit()


def estimate_project_cost_inr(
    target_duration_minutes: int,
    languages_count: int,
    avatar_seconds: int = 60,
    tts_provider: str = "azure_speech",
) -> float:
    # ~800 chars/minute of narration
    chars_per_lang = target_duration_minutes * 800
    total_chars = chars_per_lang * max(1, languages_count)
    tts_rate = (
        ELEVENLABS_USD_PER_CHAR if tts_provider == "elevenlabs" else AZURE_TTS_USD_PER_CHAR
    )
    tts_usd = total_chars * tts_rate
    avatar_usd = min(avatar_seconds, settings.video_max_avatar_seconds_per_lesson) * HEYGEN_USD_PER_SECOND
    llm_usd = 0.03 * max(1, languages_count)
    total_usd = tts_usd + avatar_usd + llm_usd
    return round(total_usd * settings.usd_to_inr_rate, 2)


def get_monthly_spent_inr(db: Session) -> float:
    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    spent = db.scalar(
        select(func.coalesce(func.sum(VideoProviderUsage.cost_inr), 0.0)).where(
            VideoProviderUsage.created_at >= month_start
        )
    )
    return round(float(spent or 0.0), 2)


def check_monthly_budget(db: Session) -> None:
    spent = get_monthly_spent_inr(db)
    if spent >= settings.video_monthly_budget_inr:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Monthly AI Video Studio budget (₹{settings.video_monthly_budget_inr:.0f}) reached "
                f"(₹{spent:.2f} spent). Increase VIDEO_MONTHLY_BUDGET_INR or switch to free/local TTS."
            ),
        )


def record_provider_usage(
    db: Session,
    *,
    project_id: str | None,
    job_id: str | None,
    provider: str,
    operation: str,
    units_consumed: float,
    unit_type: str,
    cost_usd: float,
    metadata: dict | None = None,
) -> VideoProviderUsage:
    cost_inr = round(cost_usd * settings.usd_to_inr_rate, 2)
    entry = VideoProviderUsage(
        project_id=project_id,
        job_id=job_id,
        provider=provider,
        operation=operation,
        units_consumed=units_consumed,
        unit_type=unit_type,
        cost_usd=round(cost_usd, 6),
        cost_inr=cost_inr,
        metadata_json=metadata or {},
    )
    db.add(entry)
    if project_id:
        project = db.get(VideoProject, project_id)
        if project:
            project.actual_cost_inr = round((project.actual_cost_inr or 0.0) + cost_inr, 2)
    db.flush()
    return entry


def build_usage_summary(db: Session) -> dict:
    spent = get_monthly_spent_inr(db)
    total_projects = db.scalar(select(func.count(VideoProject.id))) or 0
    published_videos = (
        db.scalar(select(func.count(VideoOutput.id)).where(VideoOutput.is_published.is_(True))) or 0
    )

    rows = db.execute(
        select(
            VideoProviderUsage.provider,
            func.coalesce(func.sum(VideoProviderUsage.units_consumed), 0.0),
            func.coalesce(func.sum(VideoProviderUsage.cost_usd), 0.0),
            func.coalesce(func.sum(VideoProviderUsage.cost_inr), 0.0),
        ).group_by(VideoProviderUsage.provider)
    ).all()

    by_provider = [
        {
            "provider": r[0],
            "units_consumed": round(float(r[1]), 2),
            "cost_usd": round(float(r[2]), 4),
            "cost_inr": round(float(r[3]), 2),
        }
        for r in rows
    ]

    return {
        "monthly_budget_inr": settings.video_monthly_budget_inr,
        "total_spent_inr": spent,
        "remaining_budget_inr": round(max(0.0, settings.video_monthly_budget_inr - spent), 2),
        "total_projects": int(total_projects),
        "published_videos": int(published_videos),
        "by_provider": by_provider,
    }
