import httpx
from fastapi import HTTPException, status

from app.core.config import settings


async def generate_completion(messages: list[dict[str, str]], max_tokens: int = 1200) -> str:
    """Call an OpenAI-compatible chat-completions endpoint without exposing secrets to clients."""
    if not settings.ai_api_key or not settings.ai_model:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI is not configured. Add AI_API_KEY and AI_MODEL to the backend environment.",
        )

    endpoint = f"{settings.ai_base_url.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.ai_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.ai_model,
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
            raise HTTPException(status_code=503, detail="AI capacity is temporarily limited. Try again shortly.") from None
        raise HTTPException(status_code=502, detail="The AI provider returned an error.") from None
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
        raise HTTPException(status_code=502, detail="Could not get a valid response from the AI provider.") from None

    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise HTTPException(status_code=502, detail="The AI provider returned an unsupported response.") from None

    if not isinstance(content, str) or not content.strip():
        raise HTTPException(status_code=502, detail="The AI provider returned an empty response.")
    return content.strip()
