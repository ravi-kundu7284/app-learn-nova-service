from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.learning import DSAProblem, DSASubmission, SkillMastery, StudyActivityLog
from app.models.user import User
from app.schemas.learning import (
    DSACodeRunRequest,
    DSACodeRunResponse,
    DSAHintRequest,
    DSAHintResponse,
    DSAProblemDetail,
    DSAProblemSummary,
)
from app.services.dsa_runner import evaluate_python_solution
from app.services.seed import ensure_seeded

router = APIRouter(prefix="/dsa", tags=["DSA studio"])


@router.get("/problems", response_model=list[DSAProblemSummary])
def list_dsa_problems(
    trending: bool = Query(default=False),
    pattern: str | None = Query(default=None),
    difficulty: str | None = Query(default=None),
    branch: str | None = Query(default=None),
    q: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ensure_seeded(db)
    stmt = select(DSAProblem).where(DSAProblem.is_published.is_(True))
    if pattern and pattern.lower() != "all":
        stmt = stmt.where(DSAProblem.pattern.ilike(f"%{pattern}%"))
    if difficulty and difficulty.lower() != "all":
        stmt = stmt.where(DSAProblem.difficulty == difficulty.lower())
    stmt = stmt.order_by(DSAProblem.trend_score.desc() if trending else DSAProblem.created_at.desc())
    problems = db.scalars(stmt).all()

    if branch and branch.lower() != "all":
        b_lower = branch.lower()
        problems = [
            p
            for p in problems
            if any(b_lower in tag.lower() or tag.lower() == "all" for tag in p.branch_tags)
        ]
    if q:
        needle = q.lower().strip()
        problems = [
            p
            for p in problems
            if needle in p.title.lower()
            or needle in p.pattern.lower()
            or any(needle in t.lower() for t in p.trend_tags)
        ]

    solved_ids = set(
        db.scalars(
            select(DSASubmission.problem_id).where(
                DSASubmission.user_id == current_user.id, DSASubmission.verdict == "accepted"
            )
        ).all()
    )

    return [
        DSAProblemSummary(
            id=p.id,
            slug=p.slug,
            title=p.title,
            pattern=p.pattern,
            difficulty=p.difficulty,
            trend_score=p.trend_score,
            trend_tags=p.trend_tags,
            branch_tags=p.branch_tags,
            expected_time_complexity=p.expected_time_complexity,
            solved=p.id in solved_ids,
        )
        for p in problems
    ]


def _get_problem_or_404(db: Session, slug: str) -> DSAProblem:
    ensure_seeded(db)
    problem = db.scalar(
        select(DSAProblem).where(DSAProblem.slug == slug, DSAProblem.is_published.is_(True))
    )
    if problem is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="DSA problem not found")
    return problem


@router.get("/problems/{slug}", response_model=DSAProblemDetail)
def get_dsa_problem(
    slug: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    problem = _get_problem_or_404(db, slug)
    solved = (
        db.scalar(
            select(DSASubmission.id).where(
                DSASubmission.user_id == current_user.id,
                DSASubmission.problem_id == problem.id,
                DSASubmission.verdict == "accepted",
            )
        )
        is not None
    )
    return DSAProblemDetail(
        id=problem.id,
        slug=problem.slug,
        title=problem.title,
        pattern=problem.pattern,
        difficulty=problem.difficulty,
        trend_score=problem.trend_score,
        trend_tags=problem.trend_tags,
        branch_tags=problem.branch_tags,
        expected_time_complexity=problem.expected_time_complexity,
        expected_space_complexity=problem.expected_space_complexity,
        solved=solved,
        statement_md=problem.statement_md,
        constraints_md=problem.constraints_md,
        examples=problem.examples_json,
        edge_cases=problem.edge_cases_json,
        hints_count=len(problem.hints_json),
        function_name=problem.function_name,
        starter_code=problem.starter_code_json,
        source=problem.source,
    )


def _execute_code(problem: DSAProblem, payload: DSACodeRunRequest, include_hidden: bool) -> dict:
    if payload.language != "python":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only Python execution is enabled in the local MVP sandbox; multi-language runner is queued for Phase 4.",
        )
    tests = list(problem.public_tests_json)
    if include_hidden:
        tests.extend(list(problem.hidden_tests_json))
    return evaluate_python_solution(
        code=payload.code,
        function_name=problem.function_name,
        tests=tests,
        reveal_inputs=not include_hidden,
    )


@router.post("/problems/{slug}/run", response_model=DSACodeRunResponse)
def run_dsa_sample_tests(
    slug: str,
    payload: DSACodeRunRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    problem = _get_problem_or_404(db, slug)
    result = _execute_code(problem, payload, include_hidden=False)
    return DSACodeRunResponse(**result)


@router.post("/problems/{slug}/submit", response_model=DSACodeRunResponse)
def submit_dsa_solution(
    slug: str,
    payload: DSACodeRunRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    problem = _get_problem_or_404(db, slug)
    result = _execute_code(problem, payload, include_hidden=True)

    db.add(
        DSASubmission(
            user_id=current_user.id,
            problem_id=problem.id,
            language=payload.language,
            code=payload.code,
            verdict=result["verdict"],
            passed_tests=result["passed_tests"],
            total_tests=result["total_tests"],
            runtime_ms=result["runtime_ms"],
            feedback=result["feedback"],
        )
    )
    db.add(
        StudyActivityLog(
            user_id=current_user.id,
            activity_date=date.today(),
            minutes_spent=10,
            source="dsa",
        )
    )

    skill_name = f"DSA: {problem.pattern}"
    mastery = db.scalar(
        select(SkillMastery).where(
            SkillMastery.user_id == current_user.id, SkillMastery.skill_name == skill_name
        )
    )
    if mastery is None:
        mastery = SkillMastery(
            user_id=current_user.id,
            skill_name=skill_name,
            branch="Computer Science",
            mastery_pct=25,
        )
        db.add(mastery)

    if result["verdict"] == "accepted":
        mastery.mastery_pct = min(100, mastery.mastery_pct + 20)
        mastery.weak_flag = False
    else:
        mastery.weak_flag = mastery.mastery_pct < 50

    db.commit()
    return DSACodeRunResponse(**result)


@router.post("/problems/{slug}/hint", response_model=DSAHintResponse)
def get_dsa_hint(
    slug: str,
    payload: DSAHintRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    problem = _get_problem_or_404(db, slug)
    hints = problem.hints_json or ["Think about the time-space tradeoff for this pattern."]
    idx = min(payload.hint_level, len(hints)) - 1
    return DSAHintResponse(hint_level=idx + 1, hint=hints[idx], total_hints=len(hints))
