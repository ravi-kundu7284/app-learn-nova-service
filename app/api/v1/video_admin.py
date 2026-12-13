from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.config import settings
from app.db.session import get_db
from app.models.learning import Lesson, Module, Track
from app.models.user import User, UserRole
from app.models.video import (
    VideoAsset,
    VideoGenerationJob,
    VideoLanguageVersion,
    VideoOutput,
    VideoProject,
    VideoReview,
    VideoScript,
    VideoTeacherProfile,
    VideoVoiceProfile,
)
from app.schemas.video import (
    JobTriggerRequest,
    ProviderStatusItem,
    TeacherProfileCreate,
    TeacherProfileResponse,
    TranslateRequest,
    UsageSummaryResponse,
    VideoGenerationJobResponse,
    VideoLanguageVersionResponse,
    VideoLanguageVersionUpdate,
    VideoOutputResponse,
    VideoProjectCreate,
    VideoProjectDetailResponse,
    VideoProjectSummaryResponse,
    VideoReviewRequest,
    VideoReviewResponse,
    VideoScriptResponse,
    VideoScriptUpdate,
    VoiceProfileCreate,
    VoiceProfileResponse,
)
from app.services.ai_provider import ai_execution_context, get_active_ai_config
from app.services.ai_usage import record_ai_usage
from app.services.seed import ensure_seeded
from app.services.video_cost import (
    build_usage_summary,
    check_monthly_budget,
    ensure_video_profiles_seeded,
    estimate_project_cost_inr,
    record_provider_usage,
)
from app.services.video_script import (
    build_production_plan,
    combine_sections_text,
    generate_structured_script,
)
from app.services.video_storage import resolve_media_url
from app.services.video_translation import build_subtitles
from app.workers.video_worker import process_job

router = APIRouter(prefix="/videos", tags=["video studio admin"])
_studio_admin = require_roles(UserRole.ADMIN, UserRole.INSTRUCTOR)


def _get_project_or_404(db: Session, project_id: str) -> VideoProject:
    project = db.get(VideoProject, project_id)
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video project not found")
    return project


@router.get("/catalog-options")
def get_studio_catalog_options(
    current_user: User = Depends(_studio_admin),
    db: Session = Depends(get_db),
):
    ensure_seeded(db)
    ensure_video_profiles_seeded(db)
    tracks = db.scalars(select(Track).order_by(Track.branch.asc(), Track.title.asc())).all()
    modules = db.scalars(select(Module).order_by(Module.order_index.asc())).all()
    lessons = db.scalars(select(Lesson).order_by(Lesson.order_index.asc())).all()
    teachers = db.scalars(
        select(VideoTeacherProfile).where(VideoTeacherProfile.is_active.is_(True))
    ).all()
    voices = db.scalars(
        select(VideoVoiceProfile).where(VideoVoiceProfile.is_active.is_(True))
    ).all()

    return {
        "tracks": [
            {"id": t.id, "slug": t.slug, "title": t.title, "branch": t.branch} for t in tracks
        ],
        "modules": [
            {"id": m.id, "track_id": m.track_id, "title": m.title} for m in modules
        ],
        "lessons": [
            {
                "id": l.id,
                "slug": l.slug,
                "module_id": l.module_id,
                "title": l.title,
                "summary": l.summary,
            }
            for l in lessons
        ],
        "teachers": [TeacherProfileResponse.model_validate(t) for t in teachers],
        "voices": [VoiceProfileResponse.model_validate(v) for v in voices],
    }


@router.get("/teachers", response_model=list[TeacherProfileResponse])
def list_teachers(
    current_user: User = Depends(_studio_admin),
    db: Session = Depends(get_db),
):
    ensure_video_profiles_seeded(db)
    return db.scalars(select(VideoTeacherProfile).order_by(VideoTeacherProfile.name.asc())).all()


@router.post("/teachers", response_model=TeacherProfileResponse, status_code=201)
def create_teacher(
    payload: TeacherProfileCreate,
    current_user: User = Depends(_studio_admin),
    db: Session = Depends(get_db),
):
    teacher = VideoTeacherProfile(**payload.model_dump())
    db.add(teacher)
    db.commit()
    db.refresh(teacher)
    return teacher


@router.get("/voices", response_model=list[VoiceProfileResponse])
def list_voices(
    current_user: User = Depends(_studio_admin),
    db: Session = Depends(get_db),
):
    ensure_video_profiles_seeded(db)
    return db.scalars(select(VideoVoiceProfile).order_by(VideoVoiceProfile.language.asc())).all()


@router.post("/voices", response_model=VoiceProfileResponse, status_code=201)
def create_voice(
    payload: VoiceProfileCreate,
    current_user: User = Depends(_studio_admin),
    db: Session = Depends(get_db),
):
    voice = VideoVoiceProfile(**payload.model_dump())
    db.add(voice)
    db.commit()
    db.refresh(voice)
    return voice


@router.get("/providers", response_model=list[ProviderStatusItem])
def list_provider_status(
    current_user: User = Depends(_studio_admin),
    db: Session = Depends(get_db),
):
    ai_cfg = get_active_ai_config(db)
    return [
        ProviderStatusItem(
            category="Script & Translation LLM",
            provider=ai_cfg.model or "OpenAI-compatible",
            configured=ai_cfg.source != "unconfigured",
            commercial_ready=True,
            pricing_summary="Pay-per-token (~₹2–₹8 per 30-min multi-language script)",
            free_tier="Depends on configured OpenAI/Gemini API tier",
            supported_languages=["English", "Hindi", "Hinglish"],
            notes=f"Active source: {ai_cfg.source} ({ai_cfg.provider} · {ai_cfg.base_url}).",
        ),
        ProviderStatusItem(
            category="Voice TTS (Primary Recommended)",
            provider="azure_speech",
            configured=bool(settings.azure_speech_key),
            commercial_ready=True,
            pricing_summary="$15.00 / 1M chars (Standard Neural)",
            free_tier="500,000 chars/month free (F0 tier)",
            supported_languages=["English (en-IN)", "Hindi (hi-IN)", "Hinglish (SSML)"],
            notes="Best cost-efficiency for 10–20 lessons/month within ₹1,000–₹3,000.",
        ),
        ProviderStatusItem(
            category="Voice TTS (Expressive Optional)",
            provider="elevenlabs",
            configured=bool(settings.elevenlabs_api_key),
            commercial_ready=bool(settings.elevenlabs_api_key),
            pricing_summary="$0.04–$0.08 / 1k chars on paid API plans",
            free_tier="10,000 chars/mo (strictly non-commercial)",
            supported_languages=["English", "Hindi", "Hinglish (Multilingual v2)"],
            notes="Reserve for flagship intros due to higher per-character rate.",
        ),
        ProviderStatusItem(
            category="AI Human Teacher Avatar",
            provider="heygen",
            configured=bool(settings.heygen_api_key),
            commercial_ready=bool(settings.heygen_api_key),
            pricing_summary="Pay-as-you-go API credits; capped to <=90s/lesson",
            free_tier="Free trial is watermarked & non-commercial",
            supported_languages=["175+ languages including English & Hindi"],
            notes=f"Capped at {settings.video_max_avatar_seconds_per_lesson}s avatar per lesson to control costs.",
        ),
        ProviderStatusItem(
            category="Visuals & 1080p Rendering",
            provider="ffmpeg + svg",
            configured=True,
            commercial_ready=True,
            pricing_summary="₹0 (100% open-source inside dedicated K3s video-worker pod)",
            free_tier="Unlimited",
            supported_languages=["English", "Hindi", "Hinglish"],
            notes="Runs off the main FastAPI pod in video-worker.",
        ),
    ]


@router.get("/usage", response_model=UsageSummaryResponse)
def get_video_usage(
    current_user: User = Depends(_studio_admin),
    db: Session = Depends(get_db),
):
    return build_usage_summary(db)


@router.post("/projects", response_model=VideoProjectSummaryResponse, status_code=201)
def create_video_project(
    payload: VideoProjectCreate,
    current_user: User = Depends(_studio_admin),
    db: Session = Depends(get_db),
):
    ensure_seeded(db)
    ensure_video_profiles_seeded(db)

    lesson = db.get(Lesson, payload.lesson_id) or db.scalar(
        select(Lesson).where(Lesson.slug == payload.lesson_id)
    )
    if lesson is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Target lesson not found")

    module = db.get(Module, lesson.module_id)
    track = db.get(Track, module.track_id) if module else None

    est_cost = estimate_project_cost_inr(
        target_duration_minutes=payload.target_duration_minutes,
        languages_count=len(payload.target_languages),
    )
    plan = build_production_plan(
        branch=payload.branch,
        topic=payload.topic,
        target_duration_minutes=payload.target_duration_minutes,
        languages=list(payload.target_languages),
        estimated_cost_inr=est_cost,
    )

    project = VideoProject(
        lesson_id=lesson.id,
        track_id=track.id if track else None,
        module_id=module.id if module else None,
        created_by=current_user.id,
        branch=payload.branch,
        topic=payload.topic.strip(),
        target_duration_minutes=payload.target_duration_minutes,
        target_languages=list(payload.target_languages),
        teacher_profile_id=payload.teacher_profile_id,
        voice_profile_id=payload.voice_profile_id,
        production_plan_json=plan,
        status="draft",
        estimated_cost_inr=est_cost,
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


@router.get("/projects", response_model=list[VideoProjectSummaryResponse])
def list_video_projects(
    current_user: User = Depends(_studio_admin),
    db: Session = Depends(get_db),
):
    return db.scalars(select(VideoProject).order_by(VideoProject.updated_at.desc())).all()


@router.get("/projects/{project_id}", response_model=VideoProjectDetailResponse)
def get_video_project(
    project_id: str,
    current_user: User = Depends(_studio_admin),
    db: Session = Depends(get_db),
):
    project = _get_project_or_404(db, project_id)
    scripts = db.scalars(
        select(VideoScript).where(VideoScript.project_id == project.id).order_by(VideoScript.version.desc())
    ).all()
    langs = db.scalars(
        select(VideoLanguageVersion).where(VideoLanguageVersion.project_id == project.id)
    ).all()
    assets = db.scalars(
        select(VideoAsset).where(VideoAsset.project_id == project.id).order_by(VideoAsset.created_at.desc())
    ).all()
    jobs = db.scalars(
        select(VideoGenerationJob)
        .where(VideoGenerationJob.project_id == project.id)
        .order_by(VideoGenerationJob.created_at.desc())
    ).all()
    outputs_raw = db.scalars(
        select(VideoOutput).where(VideoOutput.project_id == project.id).order_by(VideoOutput.version.desc())
    ).all()
    outputs = []
    for o in outputs_raw:
        item = VideoOutputResponse.model_validate(o)
        item.playback_url = resolve_media_url(o.video_s3_key)
        item.thumbnail_url = resolve_media_url(o.thumbnail_s3_key)
        item.subtitle_url = resolve_media_url(o.subtitle_vtt_s3_key)
        outputs.append(item)

    reviews = db.scalars(
        select(VideoReview).where(VideoReview.project_id == project.id).order_by(VideoReview.created_at.desc())
    ).all()

    return VideoProjectDetailResponse(
        **VideoProjectSummaryResponse.model_validate(project).model_dump(),
        scripts=[VideoScriptResponse.model_validate(s) for s in scripts],
        language_versions=[VideoLanguageVersionResponse.model_validate(lv) for lv in langs],
        assets=assets,
        jobs=[VideoGenerationJobResponse.model_validate(j) for j in jobs],
        outputs=outputs,
        reviews=[VideoReviewResponse.model_validate(r) for r in reviews],
    )


@router.post("/projects/{project_id}/generate-script", response_model=VideoScriptResponse, status_code=201)
async def generate_project_script(
    project_id: str,
    current_user: User = Depends(_studio_admin),
    db: Session = Depends(get_db),
):
    check_monthly_budget(db)
    project = _get_project_or_404(db, project_id)
    lesson = db.get(Lesson, project.lesson_id)
    with ai_execution_context(db) as active_cfg:
        sections, full_text, word_count, est_secs = await generate_structured_script(
            branch=project.branch,
            topic=project.topic,
            lesson_title=lesson.title if lesson else project.topic,
            lesson_summary=lesson.summary if lesson else "",
            target_duration_minutes=project.target_duration_minutes,
        )
        record_ai_usage(
            db,
            user_id=current_user.id,
            operation="video_script",
            messages=[{"role": "user", "content": f"{project.branch} {project.topic}"}],
            completion_text=full_text,
            config=active_cfg,
        )
    latest_ver = db.scalar(
        select(VideoScript.version)
        .where(VideoScript.project_id == project.id)
        .order_by(VideoScript.version.desc())
    )
    next_ver = (latest_ver or 0) + 1
    script = VideoScript(
        project_id=project.id,
        version=next_ver,
        sections_json=sections,
        full_narration_text=full_text,
        word_count=word_count,
        estimated_duration_seconds=est_secs,
        status="draft",
    )
    db.add(script)
    project.current_version = next_ver
    project.status = "scripted"
    record_provider_usage(
        db,
        project_id=project.id,
        job_id=None,
        provider="llm",
        operation="generate_script",
        units_consumed=float(word_count),
        unit_type="words",
        cost_usd=0.02,
    )
    db.commit()
    db.refresh(script)
    return script


@router.patch("/scripts/{script_id}", response_model=VideoScriptResponse)
def update_script(
    script_id: str,
    payload: VideoScriptUpdate,
    current_user: User = Depends(_studio_admin),
    db: Session = Depends(get_db),
):
    script = db.get(VideoScript, script_id)
    if script is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Script not found")
    if payload.sections_json is not None:
        script.sections_json = payload.sections_json
        script.full_narration_text = combine_sections_text(payload.sections_json)
    if payload.full_narration_text is not None:
        script.full_narration_text = payload.full_narration_text
    if payload.status is not None:
        script.status = payload.status
    script.word_count = len(script.full_narration_text.split())
    script.estimated_duration_seconds = max(60, int((script.word_count / 135.0) * 60))
    db.commit()
    db.refresh(script)
    return script


@router.patch("/language-versions/{lang_id}", response_model=VideoLanguageVersionResponse)
def update_language_version(
    lang_id: str,
    payload: VideoLanguageVersionUpdate,
    current_user: User = Depends(_studio_admin),
    db: Session = Depends(get_db),
):
    lv = db.get(VideoLanguageVersion, lang_id)
    if lv is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Language version not found")
    if payload.sections_json is not None:
        lv.sections_json = payload.sections_json
        lv.translated_narration_text = combine_sections_text(payload.sections_json)
    if payload.translated_narration_text is not None:
        lv.translated_narration_text = payload.translated_narration_text
    if payload.subtitle_vtt is not None:
        lv.subtitle_vtt = payload.subtitle_vtt
    elif payload.sections_json is not None or payload.translated_narration_text is not None:
        lv.subtitle_srt, lv.subtitle_vtt = build_subtitles(lv.translated_narration_text)

    if payload.approval_status is not None:
        lv.approval_status = payload.approval_status
        if payload.approval_status == "approved":
            lv.approved_by = current_user.id
            lv.approved_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(lv)
    return lv


async def _enqueue_or_run(
    db: Session,
    *,
    project: VideoProject,
    job_type: str,
    language: str | None,
    payload: dict,
    run_inline: bool,
) -> VideoGenerationJob:
    job = VideoGenerationJob(
        project_id=project.id,
        job_type=job_type,
        language=language,
        status="queued",
        payload_json=payload,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    if run_inline:
        job = await process_job(db, job)
    return job


@router.post("/projects/{project_id}/translate", response_model=VideoGenerationJobResponse, status_code=202)
async def translate_project(
    project_id: str,
    payload: TranslateRequest,
    current_user: User = Depends(_studio_admin),
    db: Session = Depends(get_db),
):
    check_monthly_budget(db)
    project = _get_project_or_404(db, project_id)
    with ai_execution_context(db) as active_cfg:
        job = await _enqueue_or_run(
            db,
            project=project,
            job_type="translate",
            language=None,
            payload={"languages": list(payload.languages)},
            run_inline=payload.run_inline,
        )
        record_ai_usage(
            db,
            user_id=current_user.id,
            operation="video_translation",
            messages=[{"role": "user", "content": ",".join(payload.languages)}],
            completion_text=str(job.result_json or {}),
            config=active_cfg,
        )
        db.commit()
    return job


@router.post("/projects/{project_id}/generate-audio", response_model=VideoGenerationJobResponse, status_code=202)
async def generate_audio_job(
    project_id: str,
    payload: JobTriggerRequest,
    current_user: User = Depends(_studio_admin),
    db: Session = Depends(get_db),
):
    check_monthly_budget(db)
    project = _get_project_or_404(db, project_id)
    return await _enqueue_or_run(
        db,
        project=project,
        job_type="generate_audio",
        language=payload.language or "English",
        payload={"voice_profile_id": payload.voice_profile_id},
        run_inline=payload.run_inline,
    )


@router.post("/projects/{project_id}/generate-avatar", response_model=VideoGenerationJobResponse, status_code=202)
async def generate_avatar_job(
    project_id: str,
    payload: JobTriggerRequest,
    current_user: User = Depends(_studio_admin),
    db: Session = Depends(get_db),
):
    check_monthly_budget(db)
    project = _get_project_or_404(db, project_id)
    return await _enqueue_or_run(
        db,
        project=project,
        job_type="generate_avatar",
        language=payload.language or "English",
        payload={
            "teacher_profile_id": payload.teacher_profile_id,
            "avatar_seconds_budget": payload.avatar_seconds_budget,
        },
        run_inline=payload.run_inline,
    )


@router.post("/projects/{project_id}/generate-visuals", response_model=VideoGenerationJobResponse, status_code=202)
async def generate_visuals_job(
    project_id: str,
    payload: JobTriggerRequest,
    current_user: User = Depends(_studio_admin),
    db: Session = Depends(get_db),
):
    project = _get_project_or_404(db, project_id)
    return await _enqueue_or_run(
        db,
        project=project,
        job_type="generate_visuals",
        language=payload.language or "English",
        payload={},
        run_inline=payload.run_inline,
    )


@router.post("/projects/{project_id}/render", response_model=VideoGenerationJobResponse, status_code=202)
async def trigger_render_job(
    project_id: str,
    payload: JobTriggerRequest,
    current_user: User = Depends(_studio_admin),
    db: Session = Depends(get_db),
):
    project = _get_project_or_404(db, project_id)
    project.status = "rendering"
    db.commit()
    return await _enqueue_or_run(
        db,
        project=project,
        job_type="render_video",
        language=payload.language or "English",
        payload={},
        run_inline=payload.run_inline,
    )


@router.get("/jobs", response_model=list[VideoGenerationJobResponse])
def list_jobs(
    current_user: User = Depends(_studio_admin),
    db: Session = Depends(get_db),
):
    return db.scalars(
        select(VideoGenerationJob).order_by(VideoGenerationJob.created_at.desc()).limit(60)
    ).all()


@router.get("/jobs/{job_id}", response_model=VideoGenerationJobResponse)
def get_job(
    job_id: str,
    current_user: User = Depends(_studio_admin),
    db: Session = Depends(get_db),
):
    job = db.get(VideoGenerationJob, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video job not found")
    return job


@router.post("/jobs/{job_id}/retry", response_model=VideoGenerationJobResponse)
def retry_job(
    job_id: str,
    current_user: User = Depends(_studio_admin),
    db: Session = Depends(get_db),
):
    job = db.get(VideoGenerationJob, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video job not found")
    if job.retry_count >= job.max_retries:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Maximum retries ({job.max_retries}) reached for this job.",
        )
    job.retry_count += 1
    job.status = "queued"
    job.progress_pct = 0
    job.error_message = ""
    db.commit()
    db.refresh(job)
    return job


@router.post("/projects/{project_id}/approve", response_model=VideoReviewResponse)
def review_video_project(
    project_id: str,
    payload: VideoReviewRequest,
    current_user: User = Depends(_studio_admin),
    db: Session = Depends(get_db),
):
    project = _get_project_or_404(db, project_id)
    outputs = db.scalars(
        select(VideoOutput).where(
            VideoOutput.project_id == project.id,
            VideoOutput.version == project.current_version,
        )
    ).all()

    qc_passed = bool(outputs) and all(o.qc_report_json.get("passed", False) for o in outputs)
    if payload.decision == "approved" and not qc_passed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot approve project before at least one rendered video passes quality checks.",
        )

    review = VideoReview(
        project_id=project.id,
        version=project.current_version,
        reviewer_id=current_user.id,
        decision=payload.decision,
        notes=payload.notes,
        qc_checks_json={
            "outputs_count": len(outputs),
            "qc_passed": qc_passed,
        },
    )
    db.add(review)
    project.status = "approved" if payload.decision == "approved" else "draft"
    db.commit()
    db.refresh(review)
    return review


@router.post("/projects/{project_id}/publish", response_model=list[VideoOutputResponse])
def publish_video_project(
    project_id: str,
    current_user: User = Depends(_studio_admin),
    db: Session = Depends(get_db),
):
    project = _get_project_or_404(db, project_id)
    approved_review = db.scalar(
        select(VideoReview).where(
            VideoReview.project_id == project.id,
            VideoReview.version == project.current_version,
            VideoReview.decision == "approved",
        )
    )
    if approved_review is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Human admin approval is required before publishing to Learnova lessons.",
        )

    outputs = db.scalars(
        select(VideoOutput).where(
            VideoOutput.project_id == project.id,
            VideoOutput.version == project.current_version,
        )
    ).all()
    if not outputs:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No rendered outputs found for current version.",
        )

    now = datetime.now(timezone.utc)
    published_items: list[VideoOutputResponse] = []
    for out in outputs:
        out.is_published = True
        out.published_at = now
        res = VideoOutputResponse.model_validate(out)
        res.playback_url = resolve_media_url(out.video_s3_key)
        res.thumbnail_url = resolve_media_url(out.thumbnail_s3_key)
        res.subtitle_url = resolve_media_url(out.subtitle_vtt_s3_key)
        published_items.append(res)

    project.status = "published"
    db.commit()
    return published_items
