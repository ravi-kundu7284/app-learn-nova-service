import asyncio
from dataclasses import dataclass
from pathlib import Path

import httpx
from fastapi import HTTPException, status

from app.core.config import settings
from app.services.video_cost import HEYGEN_USD_PER_SECOND


@dataclass
class AvatarSegmentResult:
    video_path: Path
    duration_seconds: float
    provider: str
    external_job_id: str
    cost_usd: float


async def generate_heygen_avatar_clip(
    *,
    avatar_id: str,
    script_text: str,
    voice_id: str,
    out_path: Path,
    max_seconds: int = 30,
) -> AvatarSegmentResult:
    """Generate a short AI teacher segment via HeyGen v2 API (intro, key concept, or outro)."""
    if not settings.heygen_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="HeyGen Avatar provider is not configured. Set HEYGEN_API_KEY on the backend/worker.",
        )

    # Trim segment text to enforce cost-control duration cap (~2.2 words/sec)
    words = script_text.split()
    max_words = max(15, int(max_seconds * 2.2))
    trimmed = " ".join(words[:max_words])

    headers = {"X-Api-Key": settings.heygen_api_key, "Content-Type": "application/json"}
    payload = {
        "video_inputs": [
            {
                "character": {"type": "avatar", "avatar_id": avatar_id, "avatar_style": "normal"},
                "voice": {"type": "text", "input_text": trimmed, "voice_id": voice_id},
            }
        ],
        "dimension": {"width": 1920, "height": 1080},
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        create_resp = await client.post(
            "https://api.heygen.com/v2/video/generate",
            headers=headers,
            json=payload,
        )
        create_resp.raise_for_status()
        video_id = create_resp.json()["data"]["video_id"]

        video_url = ""
        duration = float(min(max_seconds, max(8, int(len(trimmed.split()) / 2.2))))
        for _ in range(60):
            await asyncio.sleep(5)
            status_resp = await client.get(
                "https://api.heygen.com/v1/video_status.get",
                headers=headers,
                params={"video_id": video_id},
            )
            status_resp.raise_for_status()
            data = status_resp.json().get("data", {})
            state = data.get("status")
            if state == "completed":
                video_url = data.get("video_url", "")
                duration = float(data.get("duration") or duration)
                break
            if state == "failed":
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=f"HeyGen avatar render failed: {data.get('error', 'unknown error')}",
                )

        if not video_url:
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail="HeyGen avatar generation timed out while polling.",
            )

        out_path.parent.mkdir(parents=True, exist_ok=True)
        dl = await client.get(video_url)
        dl.raise_for_status()
        out_path.write_bytes(dl.content)

    return AvatarSegmentResult(
        video_path=out_path,
        duration_seconds=round(duration, 2),
        provider="heygen",
        external_job_id=video_id,
        cost_usd=round(duration * HEYGEN_USD_PER_SECOND, 4),
    )
