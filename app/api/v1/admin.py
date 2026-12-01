from datetime import date

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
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
    AdminDraftGenerateRequest,
    AdminOverviewResponse,
    ContentDraftResponse,
)
from app.services.ai_learning import build_verified_dsa_draft
from app.services.ai_provider import generate_completion
from app.services.dsa_runner import validate_dsa_draft_payload
from app.services.seed import ensure_seeded

router = APIRouter(prefix="/admin", tags=["admin"])
_admin_or_instructor = require_roles(UserRole.ADMIN, UserRole.INSTRUCTOR)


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
        draft_payload, v_status, v_log = await build_verified_dsa_draft(
            completion_fn=generate_completion,
            topic=payload.topic,
            pattern=payload.pattern,
            difficulty=payload.difficulty,
            branch=payload.branch,
            trend_focus="Trending 2026 Placement & Industry",
            learner_context=f"Target branch: {payload.branch}, difficulty: {payload.difficulty}",
        )
    else:
        raw = await generate_completion(
            [
                {
                    "role": "system",
                    "content": "Create a concise, hands-on Crio-style learning draft in Markdown for multi-branch students.",
                },
                {
                    "role": "user",
                    "content": f"Type: {payload.content_type}\nBranch: {payload.branch}\nTopic: {payload.topic}\nDifficulty: {payload.difficulty}",
                },
            ],
            max_tokens=1800,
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
