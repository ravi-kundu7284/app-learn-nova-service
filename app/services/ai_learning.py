import json
import re
from datetime import date
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.learner import LearnerProfile, LearningPreference
from app.models.learning import (
    AIDailyUsage,
    LearnerSubscription,
    SkillMastery,
)
from app.schemas.learning import AIQuotaResponse, DSADraftPayload
from app.services.dsa_runner import validate_dsa_draft_payload

PLAN_QUOTAS: dict[str, tuple[int, int]] = {
    "free": (20, 5),
    "plus": (200, 50),
    "scholarship": (200, 50),
}


def build_learner_context(db: Session, user_id: str) -> str:
    profile = db.get(LearnerProfile, user_id)
    preference = db.get(LearningPreference, user_id)
    weak_skills = db.scalars(
        select(SkillMastery.skill_name).where(
            SkillMastery.user_id == user_id, SkillMastery.weak_flag.is_(True)
        )
    ).all()

    details: list[str] = []
    if profile:
        for label, value in (
            ("Education level", profile.education_level),
            ("Degree", profile.degree),
            ("Field", profile.field_of_study),
            ("Branch", profile.branch),
            ("Semester", str(profile.semester) if profile.semester else None),
            ("Experience", profile.experience_level),
            ("Primary goal", profile.primary_goal),
            ("Career goal", profile.career_goal),
        ):
            if value:
                details.append(f"{label}: {value}")
        if profile.interests:
            details.append(f"Interests: {', '.join(profile.interests)}")
    if preference:
        details.extend([
            f"Preferred language: {preference.preferred_language}",
            f"Explanation style: {preference.explanation_style}",
            f"Daily study budget: {preference.daily_study_minutes} min",
            f"Budget preference: {preference.budget_preference}",
        ])
    if weak_skills:
        details.append(f"Weak areas needing reinforcement: {', '.join(weak_skills)}")
    return "\n".join(details) if details else "No learner profile has been provided yet."


def get_quota_status(db: Session, user_id: str) -> tuple[AIDailyUsage, AIQuotaResponse]:
    sub = db.get(LearnerSubscription, user_id)
    plan = sub.plan if sub else "free"
    tutor_limit, gen_limit = PLAN_QUOTAS.get(plan, PLAN_QUOTAS["free"])

    today = date.today()
    usage = db.scalar(
        select(AIDailyUsage).where(
            AIDailyUsage.user_id == user_id, AIDailyUsage.usage_date == today
        )
    )
    if usage is None:
        usage = AIDailyUsage(user_id=user_id, usage_date=today, tutor_turns=0, generations_count=0)
        db.add(usage)
        db.flush()

    quota = AIQuotaResponse(
        plan=plan,
        tutor_turns_used=usage.tutor_turns,
        tutor_turns_limit=tutor_limit,
        generations_used=usage.generations_count,
        generations_limit=gen_limit,
    )
    return usage, quota


def consume_quota(db: Session, user_id: str, kind: str) -> AIQuotaResponse:
    usage, quota = get_quota_status(db, user_id)
    if kind == "tutor":
        if usage.tutor_turns >= quota.tutor_turns_limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    f"Daily AI Tutor limit ({quota.tutor_turns_limit}) reached for the {quota.plan} plan. "
                    "Upgrade to Learnova Plus or apply for a free student scholarship in Settings."
                ),
            )
        usage.tutor_turns += 1
        quota.tutor_turns_used = usage.tutor_turns
    elif kind == "generate":
        if usage.generations_count >= quota.generations_limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    f"Daily AI generation limit ({quota.generations_limit}) reached for the {quota.plan} plan."
                ),
            )
        usage.generations_count += 1
        quota.generations_used = usage.generations_count
    db.flush()
    return quota


def extract_json_object(raw_text: str) -> dict[str, Any]:
    cleaned = raw_text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.DOTALL)
    if fence:
        cleaned = fence.group(1)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="AI generator did not return valid JSON structure.",
        ) from exc
    if not isinstance(parsed, dict):
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="AI generator returned an unexpected JSON shape.",
        )
    return parsed


async def build_verified_dsa_draft(
    completion_fn,
    topic: str,
    pattern: str,
    difficulty: str,
    branch: str,
    trend_focus: str,
    learner_context: str,
) -> tuple[dict[str, Any], str, str]:
    system_prompt = (
        "You are an expert competitive-programming & technical-interview problem author for Learnova. "
        "Return ONLY valid JSON matching the exact schema requested—no markdown prose outside JSON. "
        "Every problem must have an accurate Python reference_solution matching function_name and "
        "passing all public_tests and hidden_tests."
    )
    user_prompt = (
        f"Create a trending DSA problem tailored for {branch} learners.\n"
        f"Topic: {topic}\nPattern: {pattern}\nDifficulty: {difficulty}\nTrend focus: {trend_focus}\n"
        f"Learner context:\n{learner_context}\n\n"
        "Return JSON with keys:\n"
        "title, slug (kebab-case), pattern, difficulty (easy|medium|hard), trend_tags (array of strings), "
        "branch_tags (array of strings), statement_md, constraints_md, "
        "examples (array of {input, output, explanation}), edge_cases (array of strings), "
        "hints (3 progressive strings), function_name (snake_case), "
        "starter_code ({python: str, javascript: str}), reference_solution (working Python function), "
        "public_tests (array of {args: list, expected: any}), hidden_tests (array of {args: list, expected: any}), "
        "expected_time_complexity, expected_space_complexity."
    )
    raw = await completion_fn(
        [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
        max_tokens=2200,
    )
    parsed = extract_json_object(raw)
    try:
        validated = DSADraftPayload.model_validate(parsed)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI DSA draft failed schema validation: {exc}",
        ) from exc

    payload_dict = validated.model_dump()
    v_status, v_log = validate_dsa_draft_payload(payload_dict)
    return payload_dict, v_status, v_log
