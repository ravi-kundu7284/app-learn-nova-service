from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.learner import LearnerProfile, LearningPreference
from app.models.user import User
from app.schemas.learner import (
    LearnerBundleResponse,
    LearnerProfileInput,
    LearnerProfileResponse,
    LearningPreferenceInput,
    LearningPreferenceResponse,
    OnboardingInput,
    OnboardingStatusResponse,
)

router = APIRouter(tags=["learner"])


def _bundle(db: Session, user_id: str) -> LearnerBundleResponse:
    profile = db.get(LearnerProfile, user_id)
    preferences = db.get(LearningPreference, user_id)
    if profile is None or preferences is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Learner profile not found")
    return LearnerBundleResponse(
        profile=LearnerProfileResponse.model_validate(profile),
        preferences=LearningPreferenceResponse.model_validate(preferences),
    )


@router.get("/onboarding/status", response_model=OnboardingStatusResponse)
def onboarding_status(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    profile = db.get(LearnerProfile, current_user.id)
    return OnboardingStatusResponse(
        completed=bool(profile and profile.onboarding_completed_at),
        completed_at=profile.onboarding_completed_at if profile else None,
    )


@router.post("/onboarding", response_model=LearnerBundleResponse, status_code=201)
def save_onboarding(
    payload: OnboardingInput,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.get(LearnerProfile, current_user.id)
    if profile is None:
        profile = LearnerProfile(user_id=current_user.id)
        db.add(profile)
    for key, value in payload.profile.model_dump().items():
        setattr(profile, key, value)

    preferences = db.get(LearningPreference, current_user.id)
    if preferences is None:
        preferences = LearningPreference(user_id=current_user.id)
        db.add(preferences)
    for key, value in payload.preferences.model_dump().items():
        setattr(preferences, key, value)

    profile.onboarding_completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(profile)
    db.refresh(preferences)
    return LearnerBundleResponse(
        profile=LearnerProfileResponse.model_validate(profile),
        preferences=LearningPreferenceResponse.model_validate(preferences),
    )


@router.get("/profile", response_model=LearnerBundleResponse)
def get_profile(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    return _bundle(db, current_user.id)


@router.patch("/profile", response_model=LearnerBundleResponse)
def update_profile(
    payload: OnboardingInput,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    profile = db.get(LearnerProfile, current_user.id)
    preferences = db.get(LearningPreference, current_user.id)
    if profile is None or preferences is None:
        raise HTTPException(status_code=404, detail="Complete onboarding before updating your profile")

    for key, value in payload.profile.model_dump(exclude_unset=True).items():
        setattr(profile, key, value)
    for key, value in payload.preferences.model_dump(exclude_unset=True).items():
        setattr(preferences, key, value)
    db.commit()
    db.refresh(profile)
    db.refresh(preferences)
    return LearnerBundleResponse(
        profile=LearnerProfileResponse.model_validate(profile),
        preferences=LearningPreferenceResponse.model_validate(preferences),
    )
