import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

import httpx
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.crypto import decrypt_secret
from app.models.ai_config import AIProviderSetting

PROVIDER_DEFAULTS: dict[str, tuple[str, str]] = {
    "openai": ("https://api.openai.com/v1", "gpt-4o-mini"),
    "openrouter": ("https://openrouter.ai/api/v1", "openai/gpt-4o-mini"),
    "groq": ("https://api.groq.com/openai/v1", "llama-3.3-70b-versatile"),
    "custom": ("https://api.openai.com/v1", "gpt-4o-mini"),
}


@dataclass(frozen=True)
class ActiveAIConfig:
    provider: str
    base_url: str
    model: str
    api_key: str
    source: str  # "admin_db" | "env" | "unconfigured"
    is_active: bool = True


_runtime_ai_config: ContextVar[ActiveAIConfig | None] = ContextVar("runtime_ai_config", default=None)
_last_ai_usage: ContextVar[dict | None] = ContextVar("last_ai_usage", default=None)


def get_active_ai_config(db: Session | None = None) -> ActiveAIConfig:
    """Resolve the active AI configuration (Admin DB setting first, then .env fallback)."""
    if db is not None:
        row = db.get(AIProviderSetting, "default")
        if row is not None and row.is_active and row.encrypted_api_key and row.model:
            try:
                api_key = decrypt_secret(row.encrypted_api_key)
            except ValueError:
                api_key = ""
            if api_key:
                return ActiveAIConfig(
                    provider=row.provider or "openai",
                    base_url=row.base_url or settings.ai_base_url,
                    model=row.model,
                    api_key=api_key,
                    source="admin_db",
                    is_active=True,
                )

    if settings.ai_api_key and settings.ai_model:
        return ActiveAIConfig(
            provider="openai",
            base_url=settings.ai_base_url,
            model=settings.ai_model,
            api_key=settings.ai_api_key,
            source="env",
            is_active=True,
        )

    return ActiveAIConfig(
        provider="openai",
        base_url=settings.ai_base_url,
        model=settings.ai_model or "gpt-4o-mini",
        api_key="",
        source="unconfigured",
        is_active=False,
    )


@contextmanager
def ai_execution_context(db: Session):
    """Bind the DB-resolved AI configuration for the current async execution context."""
    config = get_active_ai_config(db)
    cfg_token = _runtime_ai_config.set(config)
    usage_token = _last_ai_usage.set(None)
    try:
        yield config
    finally:
        _runtime_ai_config.reset(cfg_token)
        _last_ai_usage.reset(usage_token)


def consume_last_ai_usage() -> dict | None:
    usage = _last_ai_usage.get()
    _last_ai_usage.set(None)
    return usage


async def _call_chat_completions(
    *,
    base_url: str,
    api_key: str,
    model: str,
    provider: str,
    messages: list[dict[str, str]],
    max_tokens: int,
) -> tuple[str, dict]:
    endpoint = f"{base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.4,
        "max_tokens": max_tokens,
    }

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(45.0, connect=10.0)) as client:
            response = await client.post(endpoint, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="The AI provider took too long to respond.") from None
    except httpx.HTTPStatusError as exc:
        # Do not pass provider response bodies or credentials through to the browser.
        if exc.response.status_code == 429:
            raise HTTPException(
                status_code=503, detail="AI capacity is temporarily limited. Try again shortly."
            ) from None
        if exc.response.status_code in (401, 403):
            raise HTTPException(
                status_code=502,
                detail="The configured AI API key was rejected by the provider.",
            ) from None
        raise HTTPException(status_code=502, detail="The AI provider returned an error.") from None
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
        raise HTTPException(
            status_code=502, detail="Could not get a valid response from the AI provider."
        ) from None

    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise HTTPException(
            status_code=502, detail="The AI provider returned an unsupported response."
        ) from None

    if not isinstance(content, str) or not content.strip():
        raise HTTPException(status_code=502, detail="The AI provider returned an empty response.")

    raw_usage = data.get("usage") if isinstance(data, dict) else None
    usage_info: dict = {"provider": provider, "model": data.get("model") or model}
    if isinstance(raw_usage, dict):
        p_tok = int(raw_usage.get("prompt_tokens") or 0)
        c_tok = int(raw_usage.get("completion_tokens") or 0)
        t_tok = int(raw_usage.get("total_tokens") or (p_tok + c_tok))
        usage_info.update(
            {
                "prompt_tokens": p_tok,
                "completion_tokens": c_tok,
                "total_tokens": t_tok,
                "is_estimated_tokens": False,
            }
        )
    return content.strip(), usage_info


async def generate_completion(messages: list[dict[str, str]], max_tokens: int = 1200) -> str:
    """Call an OpenAI-compatible chat-completions endpoint without exposing secrets to clients."""
    cfg = _runtime_ai_config.get() or get_active_ai_config(None)
    if not cfg.api_key or not cfg.model:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI is not configured. Configure an API key in Admin AI Settings or backend .env.",
        )

    content, usage_info = await _call_chat_completions(
        base_url=cfg.base_url,
        api_key=cfg.api_key,
        model=cfg.model,
        provider=cfg.provider,
        messages=messages,
        max_tokens=max_tokens,
    )
    _last_ai_usage.set(usage_info)
    return content


async def test_ai_connection(
    *,
    provider: str,
    base_url: str,
    api_key: str,
    model: str,
) -> dict:
    """Validate credentials with a minimal chat-completion request and return latency + usage."""
    if not api_key or not model:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide both an API key and a model before testing the AI connection.",
        )
    started = time.perf_counter()
    reply, usage_info = await _call_chat_completions(
        base_url=base_url,
        api_key=api_key,
        model=model,
        provider=provider,
        messages=[
            {"role": "system", "content": "Reply with a short confirmation."},
            {"role": "user", "content": "Say OK."},
        ],
        max_tokens=16,
    )
    latency_ms = int((time.perf_counter() - started) * 1000)
    return {
        "ok": True,
        "provider": provider,
        "model": usage_info.get("model") or model,
        "latency_ms": latency_ms,
        "reply_preview": reply[:80],
        "prompt_tokens": int(usage_info.get("prompt_tokens") or 0),
        "completion_tokens": int(usage_info.get("completion_tokens") or 0),
        "total_tokens": int(usage_info.get("total_tokens") or 0),
    }
