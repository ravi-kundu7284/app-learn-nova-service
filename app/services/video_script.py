from typing import Any

from app.services.ai_learning import extract_json_object
from app.services.ai_provider import generate_completion

SCRIPT_SECTION_ORDER = [
    ("introduction", "Introduction"),
    ("learning_objectives", "Learning Objectives"),
    ("concept_explanations", "Concept Explanations"),
    ("examples", "Worked Examples"),
    ("practical_demonstrations", "Practical Demonstration"),
    ("real_world_applications", "Real-World Applications"),
    ("revision", "Quick Revision"),
    ("quiz", "Check Your Understanding Quiz"),
    ("conclusion", "Conclusion & Next Step"),
]


def build_production_plan(
    *,
    branch: str,
    topic: str,
    target_duration_minutes: int,
    languages: list[str],
    estimated_cost_inr: float,
) -> dict[str, Any]:
    total_sec = target_duration_minutes * 60
    ratios = {
        "introduction": 0.06,
        "learning_objectives": 0.05,
        "concept_explanations": 0.28,
        "examples": 0.20,
        "practical_demonstrations": 0.18,
        "real_world_applications": 0.09,
        "revision": 0.06,
        "quiz": 0.04,
        "conclusion": 0.04,
    }
    chapters = []
    cursor = 0
    for key, label in SCRIPT_SECTION_ORDER:
        dur = max(30, int(total_sec * ratios[key]))
        chapters.append(
            {
                "section_key": key,
                "title": label,
                "start_seconds": cursor,
                "duration_seconds": dur,
                "visual_mode": "avatar_and_slide"
                if key in ("introduction", "concept_explanations", "conclusion")
                else "slide_and_narration",
            }
        )
        cursor += dur

    return {
        "branch": branch,
        "topic": topic,
        "target_duration_minutes": target_duration_minutes,
        "target_word_count": target_duration_minutes * 135,
        "languages": languages,
        "avatar_strategy": "cost_optimized_segments (intro + key concept + outro <= 90s)",
        "estimated_cost_inr": estimated_cost_inr,
        "chapters": chapters,
    }


def combine_sections_text(sections: dict[str, Any]) -> str:
    parts: list[str] = []
    for key, label in SCRIPT_SECTION_ORDER:
        val = str(sections.get(key) or "").strip()
        if val:
            parts.append(f"[{label}]\n{val}")
    return "\n\n".join(parts)


async def generate_structured_script(
    *,
    branch: str,
    topic: str,
    lesson_title: str,
    lesson_summary: str,
    target_duration_minutes: int,
) -> tuple[dict[str, str], str, int, int]:
    target_words = target_duration_minutes * 135
    system_prompt = (
        "You are an expert educational scriptwriter for Learnova Video Studio. "
        "Return ONLY valid JSON with the exact 9 section keys requested. "
        "Write in a natural, spoken teaching voice tailored to Indian college and professional learners."
    )
    user_prompt = (
        f"Create a structured {target_duration_minutes}-minute video lesson script.\n"
        f"Academic branch: {branch}\n"
        f"Lesson title: {lesson_title}\n"
        f"Lesson topic: {topic}\n"
        f"Context summary: {lesson_summary}\n"
        f"Target narration length: ~{target_words} words.\n\n"
        "Return JSON with exact keys:\n"
        "introduction, learning_objectives, concept_explanations, examples, "
        "practical_demonstrations, real_world_applications, revision, quiz, conclusion.\n"
        "Each value must be clear spoken narration text (include code walkthroughs or math steps verbally where helpful)."
    )
    raw = await generate_completion(
        [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}],
        max_tokens=3200,
    )
    parsed = extract_json_object(raw)
    sections = {key: str(parsed.get(key) or "").strip() for key, _ in SCRIPT_SECTION_ORDER}
    full_text = combine_sections_text(sections)
    word_count = len(full_text.split())
    estimated_seconds = max(60, int((word_count / 135.0) * 60))
    return sections, full_text, word_count, estimated_seconds
