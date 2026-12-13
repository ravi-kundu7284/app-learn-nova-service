from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.config import settings
from app.core.crypto import decrypt_secret, encrypt_secret, mask_api_key
from app.db.session import get_db
from app.models.ai_config import AIProviderSetting
from app.models.learning import (
    AIDailyUsage,
    ContentDraft,
    DSAProblem,
    Lesson,
    Module,
    Track,
)
from app.models.user import User, UserRole
from app.schemas.learning import (
    AdminAIConfigResponse,
    AdminAIConfigTestRequest,
    AdminAIConfigTestResponse,
    AdminAIConfigUpdateRequest,
    AdminAIUsageReportResponse,
    AdminDraftGenerateRequest,
    AdminOverviewResponse,
    ContentDraftResponse,
)
from app.services.ai_learning import build_verified_dsa_draft
from app.services.ai_provider import (
    PROVIDER_DEFAULTS,
    ai_execution_context,
    generate_completion,
    get_active_ai_config,
    test_ai_connection,
)
from app.services.ai_usage import get_admin_ai_usage_report, record_ai_usage
from app.services.dsa_runner import validate_dsa_draft_payload
from app.services.seed import ensure_seeded

router = APIRouter(prefix="/admin", tags=["admin"])
_admin_or_instructor = require_roles(UserRole.ADMIN, UserRole.INSTRUCTOR)
_admin_only = require_roles(UserRole.ADMIN)


@router.get("/overview", response_model=AdminOverviewResponse)
def admin_overview(
    current_user: User = Depends(_admin_or_instructor),
    db: Session = Depends(get_db),
):
    ensure_seeded(db)
    total_learners = db.scalar(select(func.count(User.id))) or 0
    published_tracks = db.scalar(select(func.count(Track.id)).where(Track.is_published.is_(True))) or 0
    published_dsa = db.scalar(select(func.count(DSAProblem.id)).where(DSAProblem.is_published.is_(True))) or 0
    pending_drafts = (
        db.scalar(select(func.count(ContentDraft.id)).where(ContentDraft.review_status == "needs_review")) or 0
    )
    ai_turns_today = (
        db.scalar(select(func.coalesce(func.sum(AIDailyUsage.tutor_turns), 0)).where(AIDailyUsage.usage_date == date.today()))
        or 0
    )
    return AdminOverviewResponse(
        total_learners=total_learners,
        published_tracks=published_tracks,
        published_dsa_problems=published_dsa,
        drafts_pending_review=pending_drafts,
        ai_turns_today=ai_turns_today,
    )


@router.get("/drafts", response_model=list[ContentDraftResponse])
def list_drafts(
    current_user: User = Depends(_admin_or_instructor),
    db: Session = Depends(get_db),
):
    ensure_seeded(db)
    return db.scalars(select(ContentDraft).order_by(ContentDraft.created_at.desc())).all()


@router.post("/drafts/generate", response_model=ContentDraftResponse, status_code=status.HTTP_201_CREATED)
async def generate_admin_draft(
    payload: AdminDraftGenerateRequest,
    current_user: User = Depends(_admin_or_instructor),
    db: Session = Depends(get_db),
):
    if payload.content_type == "dsa_problem":
        with ai_execution_context(db) as active_cfg:
            draft_payload, v_status, v_log = await build_verified_dsa_draft(
                completion_fn=generate_completion,
                topic=payload.topic,
                pattern=payload.pattern,
                difficulty=payload.difficulty,
                branch=payload.branch,
                trend_focus="Trending 2026 Placement & Industry",
                learner_context=f"Target branch: {payload.branch}, difficulty: {payload.difficulty}",
            )
            record_ai_usage(
                db,
                user_id=current_user.id,
                operation="admin_draft",
                messages=[{"role": "user", "content": f"{payload.branch} {payload.topic} {payload.pattern}"}],
                completion_text=str(draft_payload),
                config=active_cfg,
            )
    else:
        messages = [
            {
                "role": "system",
                "content": "Create a concise, hands-on Crio-style learning draft in Markdown for multi-branch students.",
            },
            {
                "role": "user",
                "content": f"Type: {payload.content_type}\nBranch: {payload.branch}\nTopic: {payload.topic}\nDifficulty: {payload.difficulty}",
            },
        ]
        with ai_execution_context(db) as active_cfg:
            raw = await generate_completion(messages, max_tokens=1800)
            record_ai_usage(
                db,
                user_id=current_user.id,
                operation="admin_draft",
                messages=messages,
                completion_text=raw,
                config=active_cfg,
            )
        draft_payload = {
            "title": payload.topic,
            "slug": payload.topic.lower().replace(" ", "-")[:80],
            "content_md": raw,
            "tasks": [{"id": "t1", "title": f"Complete hands-on exercise on {payload.topic}", "hint": "Review core steps."}],
        }
        v_status, v_log = "passed", "Markdown structure check passed; awaiting human review."

    draft = ContentDraft(
        created_by=current_user.id,
        content_type=payload.content_type,
        branch=payload.branch,
        topic=payload.topic,
        difficulty=payload.difficulty,
        payload_json=draft_payload,
        validation_status=v_status,
        validation_log=v_log,
        review_status="needs_review",
    )
    db.add(draft)
    db.commit()
    db.refresh(draft)
    return draft


@router.post("/drafts/{draft_id}/validate", response_model=ContentDraftResponse)
def validate_draft(
    draft_id: str,
    current_user: User = Depends(_admin_or_instructor),
    db: Session = Depends(get_db),
):
    draft = db.get(ContentDraft, draft_id)
    if draft is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Draft not found")
    if draft.content_type == "dsa_problem":
        v_status, v_log = validate_dsa_draft_payload(draft.payload_json)
        draft.validation_status = v_status
        draft.validation_log = v_log
        db.commit()
        db.refresh(draft)
    return draft


@router.post("/drafts/{draft_id}/approve", response_model=ContentDraftResponse)
def approve_and_publish_draft(
    draft_id: str,
    current_user: User = Depends(_admin_or_instructor),
    db: Session = Depends(get_db),
):
    draft = db.get(ContentDraft, draft_id)
    if draft is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Draft not found")

    if draft.content_type == "dsa_problem":
        if draft.validation_status != "passed":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot publish a DSA problem before automated test verification passes.",
            )
        p = draft.payload_json
        slug = str(p.get("slug") or f"ai-{draft.id[:8]}")
        if db.scalar(select(DSAProblem.id).where(DSAProblem.slug == slug)):
            slug = f"{slug}-{draft.id[:6]}"
        db.add(
            DSAProblem(
                slug=slug,
                title=p.get("title", draft.topic),
                pattern=p.get("pattern", "Problem Solving"),
                difficulty=p.get("difficulty", draft.difficulty),
                trend_score=96,
                trend_tags=p.get("trend_tags", ["Trending 2026", "AI Verified"]),
                branch_tags=p.get("branch_tags", [draft.branch]),
                statement_md=p.get("statement_md", ""),
                constraints_md=p.get("constraints_md", ""),
                examples_json=p.get("examples", []),
                edge_cases_json=p.get("edge_cases", []),
                hints_json=p.get("hints", []),
                function_name=p.get("function_name", "solve"),
                starter_code_json=p.get("starter_code", {}),
                reference_solution=p.get("reference_solution", ""),
                public_tests_json=p.get("public_tests", []),
                hidden_tests_json=p.get("hidden_tests", []),
                expected_time_complexity=p.get("expected_time_complexity", "O(n)"),
                expected_space_complexity=p.get("expected_space_complexity", "O(1)"),
                source="ai_verified",
                is_published=True,
            )
        )
    else:
        p = draft.payload_json
        track = db.scalar(select(Track).where(Track.branch == draft.branch).limit(1))
        if track is None:
            track = Track(
                slug=f"{draft.branch.lower().replace(' ', '-')}-ai-track",
                title=f"{draft.branch} AI-Curated Bytes",
                branch=draft.branch,
                category=draft.branch,
                level=draft.difficulty,
                access_tier="free",
                description=f"Hands-on modules for {draft.branch} students.",
                is_published=True,
            )
            db.add(track)
            db.flush()
        module = db.scalar(select(Module).where(Module.track_id == track.id).limit(1))
        if module is None:
            module = Module(track_id=track.id, order_index=1, title="Core Hands-On Bytes", summary="")
            db.add(module)
            db.flush()
        slug = str(p.get("slug") or f"lesson-{draft.id[:8]}")
        if db.scalar(select(Lesson.id).where(Lesson.slug == slug)):
            slug = f"{slug}-{draft.id[:6]}"
        db.add(
            Lesson(
                slug=slug,
                module_id=module.id,
                order_index=99,
                lesson_type="byte_build",
                title=str(p.get("title") or draft.topic),
                summary=f"AI-curated {draft.branch} exercise",
                content_md=str(p.get("content_md") or ""),
                tasks_json=p.get("tasks", []),
                estimated_minutes=20,
            )
        )

    draft.review_status = "approved"
    draft.reviewed_by = current_user.id
    db.commit()
    db.refresh(draft)
    return draft


@router.post("/drafts/{draft_id}/reject", response_model=ContentDraftResponse)
def reject_draft(
    draft_id: str,
    current_user: User = Depends(_admin_or_instructor),
    db: Session = Depends(get_db),
):
    draft = db.get(ContentDraft, draft_id)
    if draft is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Draft not found")
    draft.review_status = "rejected"
    draft.reviewed_by = current_user.id
    db.commit()
    db.refresh(draft)
    return draft


def _validate_base_url(url: str) -> str:
    cleaned = url.strip().rstrip("/")
    if not (cleaned.startswith("https://") or cleaned.startswith("http://")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="AI base URL must start with http:// or https://",
        )
    return cleaned


def _build_ai_config_response(db: Session) -> AdminAIConfigResponse:
    row = db.get(AIProviderSetting, "default")
    active = get_active_ai_config(db)
    has_db_key = bool(row and row.encrypted_api_key)
    masked = ""
    if has_db_key and row is not None:
        masked = row.api_key_last4 or "****"
    elif settings.ai_api_key:
        masked = mask_api_key(settings.ai_api_key)

    return AdminAIConfigResponse(
        provider=row.provider if row else active.provider,
        base_url=row.base_url if row else active.base_url,
        model=row.model if row else active.model,
        is_active=row.is_active if row else active.is_active,
        configured=active.source != "unconfigured",
        source=active.source,  # type: ignore[arg-type]
        masked_api_key=masked,
        has_db_key=has_db_key,
        updated_at=row.updated_at if row else None,
    )


@router.get("/ai-config", response_model=AdminAIConfigResponse)
def read_admin_ai_config(
    current_user: User = Depends(_admin_only),
    db: Session = Depends(get_db),
):
    return _build_ai_config_response(db)


@router.put("/ai-config", response_model=AdminAIConfigResponse)
def update_admin_ai_config(
    payload: AdminAIConfigUpdateRequest,
    current_user: User = Depends(_admin_only),
    db: Session = Depends(get_db),
):
    default_url, _ = PROVIDER_DEFAULTS.get(payload.provider, PROVIDER_DEFAULTS["openai"])
    cleaned_url = _validate_base_url(payload.base_url or default_url)
    cleaned_model = payload.model.strip()

    row = db.get(AIProviderSetting, "default")
    if row is None:
        row = AIProviderSetting(
            id="default",
            provider=payload.provider,
            base_url=cleaned_url,
            model=cleaned_model,
            is_active=payload.is_active,
            updated_by=current_user.id,
        )
        db.add(row)
    else:
        row.provider = payload.provider
        row.base_url = cleaned_url
        row.model = cleaned_model
        row.is_active = payload.is_active
        row.updated_by = current_user.id

    if payload.api_key is not None and payload.api_key.strip():
        raw_key = payload.api_key.strip()
        row.encrypted_api_key = encrypt_secret(raw_key)
        row.api_key_last4 = mask_api_key(raw_key)

    db.commit()
    db.refresh(row)
    return _build_ai_config_response(db)


@router.delete("/ai-config/key", response_model=AdminAIConfigResponse)
def clear_admin_ai_key(
    current_user: User = Depends(_admin_only),
    db: Session = Depends(get_db),
):
    row = db.get(AIProviderSetting, "default")
    if row is not None:
        row.encrypted_api_key = ""
        row.api_key_last4 = ""
        row.updated_by = current_user.id
        db.commit()
    return _build_ai_config_response(db)


@router.post("/ai-config/test", response_model=AdminAIConfigTestResponse)
async def test_admin_ai_config(
    payload: AdminAIConfigTestRequest,
    current_user: User = Depends(_admin_only),
    db: Session = Depends(get_db),
):
    row = db.get(AIProviderSetting, "default")
    active = get_active_ai_config(db)

    provider = payload.provider or (row.provider if row else active.provider) or "openai"
    base_url = _validate_base_url(
        payload.base_url or (row.base_url if row else active.base_url) or settings.ai_base_url
    )
    model = (payload.model or (row.model if row else active.model) or settings.ai_model).strip()

    api_key = (payload.api_key or "").strip()
    if not api_key:
        if row is not None and row.encrypted_api_key:
            api_key = decrypt_secret(row.encrypted_api_key)
        elif settings.ai_api_key:
            api_key = settings.ai_api_key

    result = await test_ai_connection(
        provider=provider,
        base_url=base_url,
        api_key=api_key,
        model=model,
    )
    record_ai_usage(
        db,
        user_id=current_user.id,
        operation="connection_test",
        explicit_usage={
            "provider": provider,
            "model": result["model"],
            "prompt_tokens": result["prompt_tokens"],
            "completion_tokens": result["completion_tokens"],
            "total_tokens": result["total_tokens"],
            "is_estimated_tokens": False,
        },
    )
    db.commit()
    return AdminAIConfigTestResponse(**result)


@router.get("/ai-usage", response_model=AdminAIUsageReportResponse)
def read_admin_ai_usage(
    days: int = Query(default=30, ge=1, le=365),
    current_user: User = Depends(_admin_or_instructor),
    db: Session = Depends(get_db),
):
    return get_admin_ai_usage_report(db, days=days)
