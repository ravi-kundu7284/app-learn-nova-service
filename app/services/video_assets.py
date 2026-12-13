import textwrap
from html import escape
from pathlib import Path
from typing import Any

from app.services.video_script import SCRIPT_SECTION_ORDER


def render_section_slide_svg(
    *,
    topic: str,
    branch: str,
    section_key: str,
    section_title: str,
    body_text: str,
    language: str,
    out_path: Path,
) -> Path:
    """Create a 1920x1080 Learnova-branded educational SVG slide for a script section."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wrapped = textwrap.wrap(body_text.strip(), width=68)[:10]
    if not wrapped:
        wrapped = [f"Lesson walkthrough: {topic}"]

    tspans = "\n".join(
        f'<text x="120" y="{370 + idx * 54}" font-family="Inter, Arial, sans-serif" '
        f'font-size="34" fill="#18233b">{escape(line)}</text>'
        for idx, line in enumerate(wrapped)
    )

    badge_color = "#5367e8"
    if section_key in ("examples", "practical_demonstrations"):
        badge_color = "#39a881"
    elif section_key in ("quiz", "revision"):
        badge_color = "#8b6cda"

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="1920" height="1080" viewBox="0 0 1920 1080">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#f7f8fc"/>
      <stop offset="100%" stop-color="#eef0ff"/>
    </linearGradient>
  </defs>
  <rect width="1920" height="1080" fill="url(#bg)"/>
  <rect x="70" y="60" width="1780" height="960" rx="28" fill="#ffffff" stroke="#e3e7f4" stroke-width="3"/>
  <rect x="120" y="110" width="320" height="44" rx="22" fill="{badge_color}"/>
  <text x="280" y="140" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="20" font-weight="700" fill="#ffffff">{escape(branch.upper())} · {escape(language.upper())}</text>
  <text x="1790" y="140" text-anchor="end" font-family="Inter, Arial, sans-serif" font-size="24" font-weight="800" fill="#5367e8">learnova studio</text>
  <text x="120" y="230" font-family="Inter, Arial, sans-serif" font-size="54" font-weight="800" fill="#18233b">{escape(section_title)}</text>
  <text x="120" y="286" font-family="Inter, Arial, sans-serif" font-size="26" font-weight="600" fill="#6573d9">{escape(topic)}</text>
  <line x1="120" y1="315" x2="1800" y2="315" stroke="#edf0f5" stroke-width="3"/>
  {tspans}
  <rect x="120" y="925" width="1680" height="58" rx="14" fill="#f5f6ff"/>
  <text x="150" y="962" font-family="Inter, Arial, sans-serif" font-size="22" fill="#58647c">Learnova AI Video Studio · Personalized Multi-Branch Learning</text>
</svg>
"""
    out_path.write_text(svg, encoding="utf-8")
    return out_path


def generate_project_slides(
    *,
    work_dir: Path,
    topic: str,
    branch: str,
    language: str,
    sections: dict[str, Any],
) -> list[dict[str, Any]]:
    slides: list[dict[str, Any]] = []
    for idx, (key, title) in enumerate(SCRIPT_SECTION_ORDER, start=1):
        out_svg = work_dir / "slides" / language.lower() / f"{idx:02d}_{key}.svg"
        render_section_slide_svg(
            topic=topic,
            branch=branch,
            section_key=key,
            section_title=title,
            body_text=str(sections.get(key) or ""),
            language=language,
            out_path=out_svg,
        )
        slides.append(
            {
                "section_key": key,
                "title": title,
                "local_path": out_svg,
                "relative_s3": f"slides/{language.lower()}/{idx:02d}_{key}.svg",
            }
        )
    return slides
