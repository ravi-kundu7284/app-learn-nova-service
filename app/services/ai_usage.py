import math
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.ai_config import AIUsageLog
from app.models.learning import AIDailyUsage, LearnerSubscription
from app.models.user import User
from app.services.ai_learning import get_quota_status
from app.services.ai_provider import ActiveAIConfig, consume_last_ai_usage, get_active_ai_config

# USD per 1M tokens (input_usd_per_1m, output_usd_per_1m)
MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4o": (2.50, 10.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1-nano": (0.10, 0.40),
    "gpt-4.1": (2.00, 8.00),
    "o3-mini": (1.10, 4.40),
    "o4-mini": (1.10, 4.40),
    "llama-3.3-70b-versatile": (0.59, 0.79),
}
DEFAULT_MODEL_PRICING = (0.30, 1.20)


def estimate_text_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


def estimate_messages_tokens(messages: list[dict[str, str]]) -> int:
    total_chars = sum(len(str(m.get("role", ""))) + len(str(m.get("content", ""))) for m in messages)
    return max(1, math.ceil(total_chars / 4)) if total_chars else 0


def calculate_ai_cost(
    *,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    provider: str = "openai",
) -> tuple[float, float]:
    normalized = model.lower().strip()
    if provider == "local" or "ollama" in normalized:
        return 0.0, 0.0
    if "/" in normalized:
        normalized = normalized.split("/", 1)[1]

    in_rate, out_rate = DEFAULT_MODEL_PRICING
    for known_name, rates in MODEL_PRICING_PER_1M.items():
        if normalized.startswith(known_name):
            in_rate, out_rate = rates
            break

    usd = (prompt_tokens / 1_000_000.0) * in_rate + (completion_tokens / 1_000_000.0) * out_rate
    usd_rounded = round(usd, 6)
    inr_rounded = round(usd * settings.usd_to_inr_rate, 4)
    return usd_rounded, inr_rounded


def record_ai_usage(
    db: Session,
    *,
    user_id: str,
    operation: str,
    messages: list[dict[str, str]] | None = None,
    completion_text: str = "",
    config: ActiveAIConfig | None = None,
    explicit_usage: dict | None = None,
) -> AIUsageLog:
    """Persist token and cost metrics for a single user AI invocation."""
    captured = explicit_usage if explicit_usage is not None else consume_last_ai_usage()
    cfg = config or get_active_ai_config(db)

    model_name = (captured or {}).get("model") or cfg.model or settings.ai_model or "gpt-4o-mini"
    provider_name = (captured or {}).get("provider") or cfg.provider or "openai"

    if captured and (captured.get("total_tokens", 0) > 0 or captured.get("prompt_tokens", 0) > 0):
        prompt_tokens = int(captured.get("prompt_tokens") or 0)
        completion_tokens = int(captured.get("completion_tokens") or 0)
        total_tokens = int(captured.get("total_tokens") or (prompt_tokens + completion_tokens))
        is_estimated = bool(captured.get("is_estimated_tokens", False))
    else:
        prompt_tokens = estimate_messages_tokens(messages or [])
        completion_tokens = estimate_text_tokens(completion_text)
        total_tokens = prompt_tokens + completion_tokens
        is_estimated = True

    cost_usd, cost_inr = calculate_ai_cost(
        model=model_name,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        provider=provider_name,
    )

    log = AIUsageLog(
        user_id=user_id,
        operation=operation,
        provider=provider_name,
        model=model_name,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
        estimated_cost_usd=cost_usd,
        estimated_cost_inr=cost_inr,
        is_estimated_tokens=is_estimated,
    )
    db.add(log)
    db.flush()
    return log


def get_user_ai_usage_summary(db: Session, user_id: str, days: int = 30) -> dict:
    _, quota = get_quota_status(db, user_id)
    since_dt = datetime.now(timezone.utc) - timedelta(days=days)
    since_date = date.today() - timedelta(days=days)

    logs = db.scalars(
        select(AIUsageLog)
        .where(AIUsageLog.user_id == user_id, AIUsageLog.created_at >= since_dt)
        .order_by(AIUsageLog.created_at.desc())
    ).all()

    daily_rows = db.scalars(
        select(AIDailyUsage).where(
            AIDailyUsage.user_id == user_id, AIDailyUsage.usage_date >= since_date
        )
    ).all()

    by_op: dict[str, dict] = {}
    prompt_total = 0
    completion_total = 0
    tokens_total = 0
    usd_total = 0.0
    inr_total = 0.0

    for item in logs:
        prompt_total += item.prompt_tokens
        completion_total += item.completion_tokens
        tokens_total += item.total_tokens
        usd_total += item.estimated_cost_usd
        inr_total += item.estimated_cost_inr

        bucket = by_op.setdefault(
            item.operation,
            {
                "operation": item.operation,
                "requests_count": 0,
                "total_tokens": 0,
                "estimated_cost_usd": 0.0,
                "estimated_cost_inr": 0.0,
            },
        )
        bucket["requests_count"] += 1
        bucket["total_tokens"] += item.total_tokens
        bucket["estimated_cost_usd"] = round(bucket["estimated_cost_usd"] + item.estimated_cost_usd, 6)
        bucket["estimated_cost_inr"] = round(bucket["estimated_cost_inr"] + item.estimated_cost_inr, 4)

    return {
        "days": days,
        "quota": quota.model_dump(),
        "total_requests": len(logs),
        "period_tutor_turns": sum(d.tutor_turns for d in daily_rows),
        "period_generations": sum(d.generations_count for d in daily_rows),
        "prompt_tokens": prompt_total,
        "completion_tokens": completion_total,
        "total_tokens": tokens_total,
        "estimated_cost_usd": round(usd_total, 6),
        "estimated_cost_inr": round(inr_total, 4),
        "by_operation": list(by_op.values()),
        "recent_logs": [
            {
                "id": item.id,
                "operation": item.operation,
                "provider": item.provider,
                "model": item.model,
                "prompt_tokens": item.prompt_tokens,
                "completion_tokens": item.completion_tokens,
                "total_tokens": item.total_tokens,
                "estimated_cost_usd": item.estimated_cost_usd,
                "estimated_cost_inr": item.estimated_cost_inr,
                "is_estimated_tokens": item.is_estimated_tokens,
                "created_at": item.created_at,
            }
            for item in logs[:20]
        ],
    }


def get_admin_ai_usage_report(db: Session, days: int = 30) -> dict:
    since_dt = datetime.now(timezone.utc) - timedelta(days=days)
    since_date = date.today() - timedelta(days=days)

    users = db.scalars(select(User).order_by(User.created_at.desc())).all()
    subs = {
        s.user_id: s.plan for s in db.scalars(select(LearnerSubscription)).all()
    }

    log_aggs = db.execute(
        select(
            AIUsageLog.user_id,
            func.count(AIUsageLog.id),
            func.coalesce(func.sum(AIUsageLog.prompt_tokens), 0),
            func.coalesce(func.sum(AIUsageLog.completion_tokens), 0),
            func.coalesce(func.sum(AIUsageLog.total_tokens), 0),
            func.coalesce(func.sum(AIUsageLog.estimated_cost_usd), 0.0),
            func.coalesce(func.sum(AIUsageLog.estimated_cost_inr), 0.0),
            func.max(AIUsageLog.created_at),
        )
        .where(AIUsageLog.created_at >= since_dt)
        .group_by(AIUsageLog.user_id)
    ).all()
    logs_by_user = {row[0]: row for row in log_aggs}

    daily_aggs = db.execute(
        select(
            AIDailyUsage.user_id,
            func.coalesce(func.sum(AIDailyUsage.tutor_turns), 0),
            func.coalesce(func.sum(AIDailyUsage.generations_count), 0),
        )
        .where(AIDailyUsage.usage_date >= since_date)
        .group_by(AIDailyUsage.user_id)
    ).all()
    daily_by_user = {row[0]: row for row in daily_aggs}

    op_aggs = db.execute(
        select(
            AIUsageLog.operation,
            func.count(AIUsageLog.id),
            func.coalesce(func.sum(AIUsageLog.total_tokens), 0),
            func.coalesce(func.sum(AIUsageLog.estimated_cost_usd), 0.0),
            func.coalesce(func.sum(AIUsageLog.estimated_cost_inr), 0.0),
        )
        .where(AIUsageLog.created_at >= since_dt)
        .group_by(AIUsageLog.operation)
        .order_by(func.sum(AIUsageLog.total_tokens).desc())
    ).all()

    user_rows = []
    total_requests = 0
    total_prompt = 0
    total_completion = 0
    total_tokens = 0
    total_usd = 0.0
    total_inr = 0.0
    active_ai_users = 0

    for u in users:
        la = logs_by_user.get(u.id)
        da = daily_by_user.get(u.id)
        req_count = int(la[1]) if la else 0
        p_tok = int(la[2]) if la else 0
        c_tok = int(la[3]) if la else 0
        t_tok = int(la[4]) if la else 0
        u_usd = round(float(la[5]), 6) if la else 0.0
        u_inr = round(float(la[6]), 4) if la else 0.0
        last_at = la[7] if la else None
        t_turns = int(da[1]) if da else 0
        g_count = int(da[2]) if da else 0

        if req_count > 0 or t_turns > 0 or g_count > 0:
            active_ai_users += 1

        total_requests += req_count
        total_prompt += p_tok
        total_completion += c_tok
        total_tokens += t_tok
        total_usd += u_usd
        total_inr += u_inr

        user_rows.append(
            {
                "user_id": u.id,
                "email": u.email,
                "full_name": u.full_name,
                "role": u.role.value,
                "plan": subs.get(u.id, "free"),
                "requests_count": req_count,
                "tutor_turns": t_turns,
                "generations_count": g_count,
                "prompt_tokens": p_tok,
                "completion_tokens": c_tok,
                "total_tokens": t_tok,
                "estimated_cost_usd": u_usd,
                "estimated_cost_inr": u_inr,
                "last_active_at": last_at,
            }
        )

    user_rows.sort(
        key=lambda r: (r["total_tokens"], r["requests_count"], r["tutor_turns"] + r["generations_count"]),
        reverse=True,
    )

    return {
        "days": days,
        "total_users": len(users),
        "active_ai_users": active_ai_users,
        "total_requests": total_requests,
        "prompt_tokens": total_prompt,
        "completion_tokens": total_completion,
        "total_tokens": total_tokens,
        "total_cost_usd": round(total_usd, 6),
        "total_cost_inr": round(total_inr, 4),
        "by_operation": [
            {
                "operation": row[0],
                "requests_count": int(row[1]),
                "total_tokens": int(row[2]),
                "estimated_cost_usd": round(float(row[3]), 6),
                "estimated_cost_inr": round(float(row[4]), 4),
            }
            for row in op_aggs
        ],
        "users": user_rows,
    }
