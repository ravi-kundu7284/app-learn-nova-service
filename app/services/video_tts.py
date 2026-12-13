import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

import httpx
from fastapi import HTTPException, status

from app.core.config import settings
from app.services.video_cost import AZURE_TTS_USD_PER_CHAR, ELEVENLABS_USD_PER_CHAR


@dataclass
class TTSResult:
    audio_path: Path
    characters_used: int
    duration_seconds: float
    provider: str
    cost_usd: float


def _build_azure_ssml(text: str, voice_id: str, locale: str, rate: str, pitch: str) -> str:
    safe_text = escape(text)
    return (
        f"<speak version='1.0' xml:lang='{escape(locale)}'>"
        f"<voice name='{escape(voice_id)}'>"
        f"<prosody rate='{escape(rate)}' pitch='{escape(pitch)}'>{safe_text}</prosody>"
        "</voice></speak>"
    )


async def synthesize_segment(
    *,
    text: str,
    out_path: Path,
    provider: str,
    voice_id: str,
    locale: str = "en-IN",
    speaking_rate: str = "1.0",
    pitch: str = "0%",
) -> TTSResult:
    clean_text = text.strip()
    chars = len(clean_text)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if provider == "azure_speech":
        if not settings.azure_speech_key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Azure Speech TTS is not configured. Set AZURE_SPEECH_KEY on the backend/worker.",
            )
        endpoint = f"https://{settings.azure_speech_region}.tts.speech.microsoft.com/cognitiveservices/v1"
        headers = {
            "Ocp-Apim-Subscription-Key": settings.azure_speech_key,
            "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": "audio-24khz-48kbitrate-mono-mp3",
            "User-Agent": "LearnovaVideoStudio/1.0",
        }
        ssml = _build_azure_ssml(clean_text, voice_id, locale, speaking_rate, pitch)
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(endpoint, headers=headers, content=ssml.encode("utf-8"))
            resp.raise_for_status()
            out_path.write_bytes(resp.content)
        cost_usd = chars * AZURE_TTS_USD_PER_CHAR
    elif provider == "elevenlabs":
        if not settings.elevenlabs_api_key:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="ElevenLabs TTS is not configured. Set ELEVENLABS_API_KEY on the backend/worker.",
            )
        endpoint = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
        headers = {
            "xi-api-key": settings.elevenlabs_api_key,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        }
        payload = {
            "text": clean_text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {"stability": 0.5, "similarity_boost": 0.75},
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(endpoint, headers=headers, json=payload)
            resp.raise_for_status()
            out_path.write_bytes(resp.content)
        cost_usd = chars * ELEVENLABS_USD_PER_CHAR
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported TTS provider '{provider}'. Configure azure_speech or elevenlabs.",
        )

    est_duration = max(2.0, (len(clean_text.split()) / 135.0) * 60.0)
    return TTSResult(
        audio_path=out_path,
        characters_used=chars,
        duration_seconds=round(est_duration, 2),
        provider=provider,
        cost_usd=round(cost_usd, 6),
    )


def merge_audio_segments(segment_paths: list[Path], merged_path: Path) -> Path:
    """Merge segmented MP3/WAV narration files using FFmpeg concat demuxer."""
    merged_path.parent.mkdir(parents=True, exist_ok=True)
    if len(segment_paths) == 1 and segment_paths[0].exists():
        shutil.copy2(segment_paths[0], merged_path)
        return merged_path

    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        # Concatenate raw bytes fallback if ffmpeg is not installed on host
        with merged_path.open("wb") as out_fh:
            for p in segment_paths:
                if p.exists():
                    out_fh.write(p.read_bytes())
        return merged_path

    concat_list = merged_path.parent / f"{merged_path.stem}_concat.txt"
    concat_list.write_text(
        "\n".join(f"file '{p.resolve()}'" for p in segment_paths if p.exists()),
        encoding="utf-8",
    )
    subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
            "-c:a",
            "libmp3lame",
            "-b:a",
            "128k",
            str(merged_path),
        ],
        check=True,
        capture_output=True,
    )
    return merged_path
