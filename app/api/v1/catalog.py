from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.learning import (
    Lesson,
    LessonProgress,
    Module,
    SkillMastery,
    StudyActivityLog,
    Track,
)
from app.models.user import User
from app.schemas.learning import (
    LessonDetailResponse,
    LessonProgressUpdateRequest,
    LessonSummaryResponse,
    ModuleDetailResponse,
    TrackDetailResponse,
    TrackSummaryResponse,
)
from app.services.roadmap_engine import build_track_summary
from app.services.seed import ensure_seeded

router = APIRouter(tags=["catalog"])


@router.get("/tracks", response_model=list[TrackSummaryResponse])
def list_tracks(
    branch: str | None = Query(default=None),
    access_tier: str | None = Query(default=None),
    level: str | None = Query(default=None),
    q: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ensure_seeded(db)
    stmt = select(Track).where(Track.is_published.is_(True))
    if branch and branch.lower() != "all":
        stmt = stmt.where(Track.branch.ilike(f"%{branch}%"))
    if access_tier and access_tier.lower() != "all":
        stmt = stmt.where(Track.access_tier == access_tier.lower())
    if level and level.lower() != "all":
        stmt = stmt.where(Track.level == level.lower())
    tracks = db.scalars(stmt.order_by(Track.access_tier.asc(), Track.title.asc())).all()
    if q:
        needle = q.lower().strip()
        tracks = [
            t
            for t in tracks
            if needle in t.title.lower() or needle in t.description.lower() or needle in t.branch.lower()
        ]
    return [build_track_summary(db, t, current_user.id) for t in tracks]


@router.get("/tracks/{slug}", response_model=TrackDetailResponse)
def get_track(
    slug: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ensure_seeded(db)
    track = db.scalar(select(Track).where(Track.slug == slug, Track.is_published.is_(True)))
    if track is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Track not found")

    summary = build_track_summary(db, track, current_user.id)
    modules = db.scalars(
        select(Module).where(Module.track_id == track.id).order_by(Module.order_index.asc())
    ).all()

    module_details: list[ModuleDetailResponse] = []
    for mod in modules:
        lessons = db.scalars(
            select(Lesson).where(Lesson.module_id == mod.id).order_by(Lesson.order_index.asc())
        ).all()
        progress_map = {
            lp.lesson_id: lp
            for lp in db.scalars(
                select(LessonProgress).where(
                    LessonProgress.user_id == current_user.id,
                    LessonProgress.lesson_id.in_([l.id for l in lessons]) if lessons else False,
                )
            ).all()
        }
        lesson_items = [
            LessonSummaryResponse(
                id=l.id,
                slug=l.slug,
                order_index=l.order_index,
                lesson_type=l.lesson_type,
                title=l.title,
                summary=l.summary,
                estimated_minutes=l.estimated_minutes,
                status=progress_map[l.id].status if l.id in progress_map else "not_started",
                completed_tasks=progress_map[l.id].completed_tasks_json if l.id in progress_map else [],
            )
            for l in lessons
        ]
        module_details.append(
            ModuleDetailResponse(
                id=mod.id,
                order_index=mod.order_index,
                title=mod.title,
                summary=mod.summary,
                lessons=lesson_items,
            )
        )

    return TrackDetailResponse(**summary.model_dump(), modules=module_details)


def _find_lesson(db: Session, slug_or_id: str) -> Lesson:
    lesson = db.scalar(select(Lesson).where(Lesson.slug == slug_or_id))
    if lesson is None:
        lesson = db.get(Lesson, slug_or_id)
    if lesson is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found")
    return lesson


@router.get("/lessons/{slug_or_id}", response_model=LessonDetailResponse)
def get_lesson(
    slug_or_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ensure_seeded(db)
    lesson = _find_lesson(db, slug_or_id)
    module = db.get(Module, lesson.module_id)
    track = db.get(Track, module.track_id) if module else None

    siblings_raw = db.scalars(
        select(Lesson).where(Lesson.module_id == lesson.module_id).order_by(Lesson.order_index.asc())
    ).all()
    progress_map = {
        lp.lesson_id: lp
        for lp in db.scalars(
            select(LessonProgress).where(
                LessonProgress.user_id == current_user.id,
                LessonProgress.lesson_id.in_([l.id for l in siblings_raw]),
            )
        ).all()
    }
    lp = progress_map.get(lesson.id)

    siblings = [
        LessonSummaryResponse(
            id=item.id,
            slug=item.slug,
            order_index=item.order_index,
            lesson_type=item.lesson_type,
            title=item.title,
            summary=item.summary,
            estimated_minutes=item.estimated_minutes,
            status=progress_map[item.id].status if item.id in progress_map else "not_started",
            completed_tasks=progress_map[item.id].completed_tasks_json if item.id in progress_map else [],
        )
        for item in siblings_raw
    ]

    return LessonDetailResponse(
        id=lesson.id,
        slug=lesson.slug,
        track_slug=track.slug if track else "",
        track_title=track.title if track else "Learning Track",
        branch=track.branch if track else "General",
        lesson_type=lesson.lesson_type,
        title=lesson.title,
        summary=lesson.summary,
        content_md=lesson.content_md,
        tasks=lesson.tasks_json,
        starter_code=lesson.starter_code,
        estimated_minutes=lesson.estimated_minutes,
        status=lp.status if lp else "not_started",
        completed_tasks=lp.completed_tasks_json if lp else [],
        submission_notes=lp.submission_notes if lp else "",
        siblings=siblings,
    )


@router.post("/lessons/{slug_or_id}/progress", response_model=LessonSummaryResponse)
def update_lesson_progress(
    slug_or_id: str,
    payload: LessonProgressUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ensure_seeded(db)
    lesson = _find_lesson(db, slug_or_id)
    module = db.get(Module, lesson.module_id)
    track = db.get(Track, module.track_id) if module else None

    lp = db.scalar(
        select(LessonProgress).where(
            LessonProgress.user_id == current_user.id, LessonProgress.lesson_id == lesson.id
        )
    )
    if lp is None:
        lp = LessonProgress(user_id=current_user.id, lesson_id=lesson.id)
        db.add(lp)

    task_ids = {t.get("id") for t in lesson.tasks_json if t.get("id")}
    completed = [tid for tid in payload.completed_tasks if tid in task_ids]
    all_done = bool(task_ids) and len(set(completed)) >= len(task_ids)

    lp.completed_tasks_json = completed
    lp.submission_notes = payload.submission_notes
    lp.status = "completed" if (payload.mark_completed or all_done) else "started"

    db.add(
        StudyActivityLog(
            user_id=current_user.id,
            activity_date=date.today(),
            minutes_spent=payload.minutes_spent,
            source="lesson",
        )
    )

    branch = track.branch if track else "General"
    skill_name = f"{branch} Core Lab"
    mastery = db.scalar(
        select(SkillMastery).where(
            SkillMastery.user_id == current_user.id, SkillMastery.skill_name == skill_name
        )
    )
    if mastery is None:
        mastery = SkillMastery(user_id=current_user.id, skill_name=skill_name, branch=branch, mastery_pct=30)
        db.add(mastery)
    mastery.mastery_pct = min(100, mastery.mastery_pct + (15 if lp.status == "completed" else 5))
    mastery.weak_flag = mastery.mastery_pct < 45

    db.commit()
    db.refresh(lp)
    return LessonSummaryResponse(
        id=lesson.id,
        slug=lesson.slug,
        order_index=lesson.order_index,
        lesson_type=lesson.lesson_type,
        title=lesson.title,
        summary=lesson.summary,
        estimated_minutes=lesson.estimated_minutes,
        status=lp.status,
        completed_tasks=lp.completed_tasks_json,
    )
