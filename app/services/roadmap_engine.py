from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.learner import LearnerProfile, LearningPreference
from app.models.learning import (
    DSAProblem,
    DSASubmission,
    LearnerSubscription,
    Lesson,
    LessonProgress,
    Module,
    RoadmapMilestone,
    SkillMastery,
    StudyActivityLog,
    Track,
    UserRoadmap,
)
from app.schemas.learning import (
    DashboardSummaryResponse,
    PlanItemResponse,
    RoadmapMilestoneResponse,
    RoadmapResponse,
    SkillMasteryItem,
    TrackSummaryResponse,
    WeeklyBar,
)
from app.services.seed import ensure_seeded

_BRANCH_MILESTONES: dict[str, list[tuple[str, str, str | None, str | None]]] = {
    "Electronics": [
        ("Embedded Logic & Signal Smoothing", "Build a circular-buffer ADC filter for noisy hardware sensors.", "ece-embedded-iot-lab", "moving-average-sensor-filter"),
        ("Core DSA for Core + Software Placements", "Master arrays, hash maps, and sliding window algorithms.", "cs-dsa-interview-sprint", "sliding-window-blueprint"),
        ("Backend Telemetry API Byte", "Connect sensor streams to a rate-limited REST endpoint.", "cs-backend-bytes", "build-url-shortener-byte"),
        ("Trending Placement Interview Drills", "Solve verified medium-difficulty DSA challenges.", None, None),
    ],
    "Mechanical": [
        ("Computational Mechanics & Beam Lab", "Automate bending moment & factor-of-safety checks in Python.", "mech-simulation-bytes", "cantilever-beam-analyzer"),
        ("Logic & Two-Pointer Optimization", "Build algorithmic intuition with engineering-style problems.", "cs-dsa-interview-sprint", "sliding-window-blueprint"),
        ("Programming Fundamentals Byte", "Master recursion and structured problem decomposition.", "cs-backend-bytes", "understanding-recursion"),
        ("Applied Portfolio & Mock Checks", "Publish your simulation scripts and review weak topics.", None, None),
    ],
    "Civil": [
        ("Structural Load Computation Lab", "Build a verifiable cantilever & stress safety-factor script.", "mech-simulation-bytes", "cantilever-beam-analyzer"),
        ("Data & Problem-Solving Foundations", "Learn structured problem solving for technical interviews.", "cs-backend-bytes", "understanding-recursion"),
        ("Applied Quantitative Modeling", "Practice optimization and array patterns.", "cs-dsa-interview-sprint", "sliding-window-blueprint"),
    ],
    "Business": [
        ("Product & EdTech Unit Economics", "Model CAC, LTV, and free/affordable tier sustainability.", "business-unit-economics", "edtech-unit-economics-byte"),
        ("Analytical Problem Solving", "Use hash maps and DP intuition for resource allocation.", "cs-dsa-interview-sprint", "sliding-window-blueprint"),
        ("Technical Literacy for Product Roles", "Understand URLs, APIs, and recursion basics.", "cs-backend-bytes", "build-url-shortener-byte"),
    ],
}

_DEFAULT_MILESTONES: list[tuple[str, str, str | None, str | None]] = [
    ("Foundations & Recursive Thinking", "Master base cases and recursive decomposition with a real mini-build.", "cs-backend-bytes", "understanding-recursion"),
    ("Sliding Window & Two-Pointer Patterns", "Turn brute-force loops into O(n) solutions on trending DSA problems.", "cs-dsa-interview-sprint", "sliding-window-blueprint"),
    ("Build a URL Shortener Engine", "Create a Crio-style Base62 URL shortener with click tracking.", "cs-backend-bytes", "build-url-shortener-byte"),
    ("System Design & Scalable APIs", "Design burst-tolerant APIs with token-bucket rate limiting.", "system-design-micro-builds", "token-bucket-rate-limiter"),
]


def get_or_create_roadmap(
    db: Session,
    user_id: str,
    branch_override: str | None = None,
    target_role_override: str | None = None,
    daily_minutes_override: int | None = None,
    force_regenerate: bool = False,
) -> RoadmapResponse:
    ensure_seeded(db)
    profile = db.get(LearnerProfile, user_id)
    prefs = db.get(LearningPreference, user_id)

    branch = branch_override or (profile.branch if profile and profile.branch else "Computer Science")
    target_role = target_role_override or (
        profile.career_goal if profile and profile.career_goal else f"{branch} Builder"
    )
    daily_minutes = daily_minutes_override or (prefs.daily_study_minutes if prefs else 45)

    existing = db.scalar(
        select(UserRoadmap)
        .where(UserRoadmap.user_id == user_id, UserRoadmap.is_active.is_(True))
        .order_by(UserRoadmap.created_at.desc())
    )
    if existing and not force_regenerate:
        return _serialize_roadmap(db, existing)

    if existing and force_regenerate:
        existing.is_active = False

    templates = _BRANCH_MILESTONES.get(branch, _DEFAULT_MILESTONES)
    estimated_weeks = max(4, round((len(templates) * 180) / max(daily_minutes, 15) / 7))

    roadmap = UserRoadmap(
        user_id=user_id,
        title=f"Personalized {branch} Path — {target_role}",
        branch=branch,
        target_role=target_role,
        daily_minutes=daily_minutes,
        estimated_weeks=estimated_weeks,
        is_active=True,
    )
    db.add(roadmap)
    db.flush()

    for idx, (title, desc, track_slug, lesson_slug) in enumerate(templates, start=1):
        db.add(
            RoadmapMilestone(
                roadmap_id=roadmap.id,
                order_index=idx,
                title=title,
                description=desc,
                track_slug=track_slug,
                lesson_slug=lesson_slug,
                status="active" if idx == 1 else "locked",
                progress_pct=0,
            )
        )

    # Seed initial skill mastery rows if empty for this learner
    if db.scalar(select(SkillMastery.id).where(SkillMastery.user_id == user_id).limit(1)) is None:
        seed_skills = [
            ("Problem Solving", branch, 42, False),
            ("DSA Patterns", branch, 28, True),
            (f"{branch} Core Lab", branch, 35, False),
        ]
        for skill_name, sk_branch, pct, weak in seed_skills:
            db.add(
                SkillMastery(
                    user_id=user_id,
                    skill_name=skill_name,
                    branch=sk_branch,
                    mastery_pct=pct,
                    weak_flag=weak,
                )
            )

    db.commit()
    db.refresh(roadmap)
    return _serialize_roadmap(db, roadmap)


def _serialize_roadmap(db: Session, roadmap: UserRoadmap) -> RoadmapResponse:
    milestones = db.scalars(
        select(RoadmapMilestone)
        .where(RoadmapMilestone.roadmap_id == roadmap.id)
        .order_by(RoadmapMilestone.order_index.asc())
    ).all()

    # Sync milestone status with real LessonProgress
    completed_lesson_slugs = set(
        db.scalars(
            select(Lesson.slug)
            .join(LessonProgress, LessonProgress.lesson_id == Lesson.id)
            .where(LessonProgress.user_id == roadmap.user_id, LessonProgress.status == "completed")
        ).all()
    )

    items: list[RoadmapMilestoneResponse] = []
    unlock_next = True
    for m in milestones:
        status = m.status
        pct = m.progress_pct
        if m.lesson_slug and m.lesson_slug in completed_lesson_slugs:
            status = "completed"
            pct = 100
            unlock_next = True
        elif unlock_next:
            status = "active" if status != "completed" else "completed"
            unlock_next = status == "completed"
        else:
            status = "locked"

        items.append(
            RoadmapMilestoneResponse(
                id=m.id,
                order_index=m.order_index,
                title=m.title,
                description=m.description,
                track_slug=m.track_slug,
                lesson_slug=m.lesson_slug,
                status=status,
                progress_pct=pct,
            )
        )

    overall = round(sum(item.progress_pct for item in items) / len(items)) if items else 0
    return RoadmapResponse(
        id=roadmap.id,
        title=roadmap.title,
        branch=roadmap.branch,
        target_role=roadmap.target_role,
        daily_minutes=roadmap.daily_minutes,
        estimated_weeks=roadmap.estimated_weeks,
        overall_progress_pct=overall,
        milestones=items,
    )


def build_track_summary(db: Session, track: Track, user_id: str) -> TrackSummaryResponse:
    lesson_rows = db.execute(
        select(Lesson.id, Lesson.slug)
        .join(Module, Module.id == Lesson.module_id)
        .where(Module.track_id == track.id)
        .order_by(Module.order_index.asc(), Lesson.order_index.asc())
    ).all()
    lesson_ids = [row[0] for row in lesson_rows]
    completed_ids = set(
        db.scalars(
            select(LessonProgress.lesson_id).where(
                LessonProgress.user_id == user_id,
                LessonProgress.lesson_id.in_(lesson_ids) if lesson_ids else False,
                LessonProgress.status == "completed",
            )
        ).all()
    ) if lesson_ids else set()

    next_slug = None
    for lid, lslug in lesson_rows:
        if lid not in completed_ids:
            next_slug = lslug
            break
    if next_slug is None and lesson_rows:
        next_slug = lesson_rows[0][1]

    total = len(lesson_rows)
    pct = round((len(completed_ids) / total) * 100) if total else 0
    return TrackSummaryResponse(
        id=track.id,
        slug=track.slug,
        title=track.title,
        branch=track.branch,
        category=track.category,
        level=track.level,
        access_tier=track.access_tier,
        estimated_hours=track.estimated_hours,
        icon=track.icon,
        color=track.color,
        description=track.description,
        outcome=track.outcome,
        lessons_count=total,
        progress_pct=pct,
        next_lesson_slug=next_slug,
    )


def build_dashboard_summary(db: Session, user_id: str) -> DashboardSummaryResponse:
    roadmap = get_or_create_roadmap(db, user_id)
    profile = db.get(LearnerProfile, user_id)
    prefs = db.get(LearningPreference, user_id)
    sub = db.get(LearnerSubscription, user_id)

    branch = profile.branch if profile and profile.branch else roadmap.branch
    budget_pref = prefs.budget_preference if prefs else "free"
    plan = sub.plan if sub else "free"

    # Weekly activity bars (Mon..Sun of rolling 7 days)
    today = date.today()
    days = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    logs = db.scalars(
        select(StudyActivityLog).where(
            StudyActivityLog.user_id == user_id,
            StudyActivityLog.activity_date >= days[0],
        )
    ).all()
    by_day: dict[date, int] = {d: 0 for d in days}
    for log in logs:
        if log.activity_date in by_day:
            by_day[log.activity_date] += log.minutes_spent

    daily_goal = prefs.daily_study_minutes if prefs else 30
    weekly_minutes = sum(by_day.values())
    day_letters = ["M", "T", "W", "T", "F", "S", "S"]
    weekly_bars = [
        WeeklyBar(
            day=day_letters[d.weekday()],
            minutes=by_day[d],
            pct=min(100, max(8, round((by_day[d] / max(daily_goal, 15)) * 100))) if by_day[d] > 0 else 10,
        )
        for d in days
    ]

    # Streak
    streak = 0
    for d in reversed(days):
        if by_day[d] > 0:
            streak += 1
        elif d == today:
            continue
        else:
            break

    lessons_completed = len(
        db.scalars(
            select(LessonProgress.id).where(
                LessonProgress.user_id == user_id, LessonProgress.status == "completed"
            )
        ).all()
    )
    dsa_solved = len(
        set(
            db.scalars(
                select(DSASubmission.problem_id).where(
                    DSASubmission.user_id == user_id, DSASubmission.verdict == "accepted"
                )
            ).all()
        )
    )

    # Branch & budget prioritized tracks
    all_tracks = db.scalars(select(Track).where(Track.is_published.is_(True))).all()
    sorted_tracks = sorted(
        all_tracks,
        key=lambda t: (
            0 if t.branch.lower() == branch.lower() else 1,
            0 if (budget_pref == "free" and t.access_tier == "free") else 1,
        ),
    )
    recommended = [build_track_summary(db, t, user_id) for t in sorted_tracks[:3]]

    # Continue lesson from active milestone
    active_ms = next((m for m in roadmap.milestones if m.status == "active" and m.lesson_slug), None)
    continue_lesson = None
    if active_ms and active_ms.lesson_slug:
        lesson = db.scalar(select(Lesson).where(Lesson.slug == active_ms.lesson_slug))
        if lesson:
            continue_lesson = {
                "slug": lesson.slug,
                "title": lesson.title,
                "track_title": active_ms.title,
                "estimated_minutes": lesson.estimated_minutes,
                "progress_pct": roadmap.overall_progress_pct,
            }

    # Weak skills & today plan
    skill_rows = db.scalars(select(SkillMastery).where(SkillMastery.user_id == user_id)).all()
    skills = [
        SkillMasteryItem(
            skill_name=s.skill_name,
            branch=s.branch,
            mastery_pct=s.mastery_pct,
            weak_flag=s.weak_flag,
        )
        for s in skill_rows
    ]

    top_dsa = db.scalar(
        select(DSAProblem).where(DSAProblem.is_published.is_(True)).order_by(DSAProblem.trend_score.desc()).limit(1)
    )
    today_plan = [
        PlanItemResponse(
            id="p1",
            title=continue_lesson["title"] if continue_lesson else "Start your branch Byte build",
            subtitle=f"{branch} · {continue_lesson['estimated_minutes'] if continue_lesson else 15} min",
            status="ready",
            href=f"/learn/{continue_lesson['slug']}" if continue_lesson else "/discover",
        ),
        PlanItemResponse(
            id="p2",
            title=f"Trending DSA: {top_dsa.title}" if top_dsa else "Practice Trending DSA",
            subtitle=f"{top_dsa.pattern if top_dsa else 'DSA'} · {top_dsa.difficulty if top_dsa else 'easy'}",
            status="ready",
            href=f"/practice?problem={top_dsa.slug}" if top_dsa else "/practice",
        ),
        PlanItemResponse(
            id="p3",
            title="Ask AI Tutor to clarify a weak concept",
            subtitle=f"Adapted to {prefs.explanation_style if prefs else 'step_by_step'} style",
            status="ready",
            href="/ai-tutor",
        ),
    ]

    return DashboardSummaryResponse(
        branch=branch,
        plan=plan,
        budget_preference=budget_pref,
        streak_days=streak,
        weekly_minutes=weekly_minutes,
        lessons_completed=lessons_completed,
        dsa_solved=dsa_solved,
        continue_lesson=continue_lesson,
        recommended_tracks=recommended,
        today_plan=today_plan,
        weekly_bars=weekly_bars,
        skills=skills,
    )
