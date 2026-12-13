import re
from typing import Any

from app.services.ai_learning import extract_json_object
from app.services.ai_provider import generate_completion
from app.services.video_script import SCRIPT_SECTION_ORDER, combine_sections_text


def _format_ts(seconds: float, vtt: bool = True) -> str:
    ms = int(round((seconds - int(seconds)) * 1000))
    total = int(seconds)
    hrs = total // 3600
    mins = (total % 3600) // 60
    secs = total % 60
    sep = "." if vtt else ","
    return f"{hrs:02d}:{mins:02d}:{secs:02d}{sep}{ms:03d}"


def build_subtitles(narration_text: str, total_duration_seconds: int | None = None) -> tuple[str, str]:
    """Split narration into sentence cues and generate aligned SRT and WebVTT tracks."""
    clean_lines = [
        line.strip()
        for line in re.split(r"(?<=[.!?।])\s+|\n+", narration_text)
        if line.strip() and not (line.strip().startswith("[") and line.strip().endswith("]"))
    ]
    if not clean_lines:
        clean_lines = ["Welcome to Learnova AI Video Studio."]

    words_total = max(1, sum(len(line.split()) for line in clean_lines))
    duration = total_duration_seconds or max(15, int((words_total / 135.0) * 60))

    srt_blocks: list[str] = []
    vtt_blocks: list[str] = ["WEBVTT", ""]
    cursor = 0.0
    for idx, line in enumerate(clean_lines, start=1):
        share = len(line.split()) / words_total
        cue_dur = max(2.0, duration * share)
        start = cursor
        end = cursor + cue_dur
        cursor = end

        srt_blocks.append(
            f"{idx}\n{_format_ts(start, vtt=False)} --> {_format_ts(end, vtt=False)}\n{line}\n"
        )
        vtt_blocks.append(
            f"{idx}\n{_format_ts(start, vtt=True)} --> {_format_ts(end, vtt=True)}\n{line}\n"
        )

    return "\n".join(srt_blocks), "\n".join(vtt_blocks)


async def translate_script_sections(
    *,
    sections: dict[str, Any],
    target_language: str,
    branch: str,
    topic: str,
) -> tuple[dict[str, str], str, str, str]:
    if target_language == "English":
        normalized = {key: str(sections.get(key) or "").strip() for key, _ in SCRIPT_SECTION_ORDER}
        full_text = combine_sections_text(normalized)
        srt, vtt = build_subtitles(full_text)
        return normalized, full_text, srt, vtt

    style_note = (
        "Natural conversational Hindi in Devanagari script, keeping English technical terms (like API, Recursion, Pointer, Spring Boot, O(n)) accurate."
        if target_language == "Hindi"
        else "Natural conversational Hinglish (Roman script Hindi + English technical terms as spoken in Indian engineering classrooms)."
    )
    system_prompt = (
        "You translate educational scripts for Learnova Video Studio. "
        "Preserve exact JSON keys and all technical accuracy. Return ONLY valid JSON."
    )
    user_prompt = (
        f"Translate this {branch} lesson script about '{topic}' into {target_language}.\n"
        f"Style guidance: {style_note}\n\n"
        f"Source sections JSON:\n{sections}"
    )
    raw = await generate_completion(
        [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
        max_tokens=3200,
    )
    parsed = extract_json_object(raw)
    translated = {
        key: str(parsed.get(key) or sections.get(key) or "").strip()
        for key, _ in SCRIPT_SECTION_ORDER
    }
    full_text = combine_sections_text(translated)
    srt, vtt = build_subtitles(full_text)
    return translated, full_text, srt, vtt
