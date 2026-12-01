from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.learning import LearnerSubscription, SkillMastery
from app.models.user import User
from app.schemas.learning import (
    DashboardSummaryResponse,
    PlanResponse,
    PlanUpdateRequest,
    RoadmapGenerateRequest,
    RoadmapResponse,
    SkillMasteryItem,
)
from app.services.roadmap_engine import build_dashboard_summary, get_or_create_roadmap

router = APIRouter(tags=["roadmaps & progress"])


@router.get("/roadmaps/current", response_model=RoadmapResponse)
def get_current_roadmap(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_or_create_roadmap(db, current_user.id)


@router.post("/roadmaps/generate", response_model=RoadmapResponse, status_code=201)
def regenerate_roadmap(
    payload: RoadmapGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_or_create_roadmap(
        db,
        current_user.id,
        branch_override=payload.branch,
        target_role_override=payload.target_role,
        daily_minutes_override=payload.daily_minutes,
        force_regenerate=True,
    )


@router.get("/dashboard/summary", response_model=DashboardSummaryResponse)
def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return build_dashboard_summary(db, current_user.id)


@router.get("/progress/skills", response_model=list[SkillMasteryItem])
def get_skill_mastery(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_or_create_roadmap(db, current_user.id)
    rows = db.scalars(
        select(SkillMastery).where(SkillMastery.user_id == current_user.id).order_by(SkillMastery.mastery_pct.desc())
    ).all()
    return [
        SkillMasteryItem(
            skill_name=r.skill_name,
            branch=r.branch,
            mastery_pct=r.mastery_pct,
            weak_flag=r.weak_flag,
        )
        for r in rows
    ]


@router.get("/plans/me", response_model=PlanResponse)
def get_my_plan(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sub = db.get(LearnerSubscription, current_user.id)
    if sub is None:
        return PlanResponse(plan="free", status="active", scholarship_note=None)
    return PlanResponse(plan=sub.plan, status=sub.status, scholarship_note=sub.scholarship_note)


@router.post("/plans/me", response_model=PlanResponse)
def update_my_plan(
    payload: PlanUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sub = db.get(LearnerSubscription, current_user.id)
    if sub is None:
        sub = LearnerSubscription(user_id=current_user.id)
        db.add(sub)
    sub.plan = payload.plan
    sub.status = "active"
    sub.scholarship_note = payload.scholarship_note
    db.commit()
    db.refresh(sub)
    return PlanResponse(plan=sub.plan, status=sub.status, scholarship_note=sub.scholarship_note)
