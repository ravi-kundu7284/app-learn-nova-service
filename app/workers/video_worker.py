import asyncio
import logging
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.video import (
    VideoAsset,
    VideoGenerationJob,
    VideoLanguageVersion,
    VideoOutput,
    VideoProject,
    VideoScript,
    VideoTeacherProfile,
    VideoVoiceProfile,
)
from app.services.video_assets import generate_project_slides
from app.services.video_avatar import generate_heygen_avatar_clip
from app.services.video_cost import check_monthly_budget, record_provider_usage
from app.services.video_renderer import render_lesson_mp4, validate_render_quality
from app.services.video_script import SCRIPT_SECTION_ORDER
from app.services.video_storage import build_media_s3_key, project_work_dir, upload_media_file
from app.services.video_translation import build_subtitles, translate_script_sections
from app.services.video_tts import merge_audio_segments, synthesize_segment

logger = logging.getLogger("learnova.video_worker")


async def _run_translate_job(db: Session, job: VideoGenerationJob, project: VideoProject) -> dict:
    script = db.scalar(
        select(VideoScript)
        .where(VideoScript.project_id == project.id)
        .order_by(VideoScript.version.desc())
    )
    if script is None:
        raise ValueError("Generate a base script before translating.")

    languages = job.payload_json.get("languages") or project.target_languages
    created_langs: list[str] = []
    for lang in languages:
        sections, full_text, srt, vtt = await translate_script_sections(
            sections=script.sections_json,
            target_language=lang,
            branch=project.branch,
            topic=project.topic,
        )
        existing = db.scalar(
            select(VideoLanguageVersion).where(
                VideoLanguageVersion.project_id == project.id,
                VideoLanguageVersion.script_id == script.id,
                VideoLanguageVersion.language == lang,
            )
        )
        if existing is None:
            existing = VideoLanguageVersion(
                project_id=project.id,
                script_id=script.id,
                language=lang,
            )
            db.add(existing)
        existing.sections_json = sections
        existing.translated_narration_text = full_text
        existing.subtitle_srt = srt
        existing.subtitle_vtt = vtt
        created_langs.append(lang)

        if lang != "English":
            record_provider_usage(
                db,
                project_id=project.id,
                job_id=job.id,
                provider="llm",
                operation=f"translate_{lang.lower()}",
                units_consumed=float(len(full_text.split())),
                unit_type="words",
                cost_usd=0.015,
            )

    project.status = "translating"
    return {"languages_generated": created_langs}


async def _run_audio_job(db: Session, job: VideoGenerationJob, project: VideoProject) -> dict:
    check_monthly_budget(db)
    lang = job.language or "English"
    lang_ver = db.scalar(
        select(VideoLanguageVersion)
        .where(VideoLanguageVersion.project_id == project.id, VideoLanguageVersion.language == lang)
        .order_by(VideoLanguageVersion.updated_at.desc())
    )
    if lang_ver is None:
        raise ValueError(f"Language version '{lang}' not found. Run translate first.")

    voice = (
        db.get(VideoVoiceProfile, job.payload_json.get("voice_profile_id") or project.voice_profile_id)
        if (job.payload_json.get("voice_profile_id") or project.voice_profile_id)
        else None
    )
    if voice is None:
        voice = db.scalar(
            select(VideoVoiceProfile).where(VideoVoiceProfile.language == lang, VideoVoiceProfile.is_active.is_(True))
        )
    provider = voice.provider if voice else settings.video_tts_provider
    voice_id = voice.external_voice_id if voice else "en-IN-PrabhaNeural"
    locale = voice.locale if voice else "en-IN"
    rate = voice.speaking_rate if voice else "1.0"
    pitch = voice.pitch if voice else "0%"

    work_dir = project_work_dir(project.id)
    segment_paths: list[Path] = []
    total_chars = 0
    total_cost_usd = 0.0
    total_duration = 0.0

    for idx, (sec_key, sec_label) in enumerate(SCRIPT_SECTION_ORDER, start=1):
        sec_text = str(lang_ver.sections_json.get(sec_key) or "").strip()
        if not sec_text:
            continue
        seg_path = work_dir / "audio" / lang.lower() / f"{idx:02d}_{sec_key}.mp3"
        res = await synthesize_segment(
            text=sec_text,
            out_path=seg_path,
            provider=provider,
            voice_id=voice_id,
            locale=locale,
            speaking_rate=rate,
            pitch=pitch,
        )
        segment_paths.append(res.audio_path)
        total_chars += res.characters_used
        total_cost_usd += res.cost_usd
        total_duration += res.duration_seconds
        s3_key = build_media_s3_key(project.id, f"audio/{lang.lower()}/{idx:02d}_{sec_key}.mp3")
        upload_media_file(res.audio_path, s3_key, "audio/mpeg")
        db.add(
            VideoAsset(
                project_id=project.id,
                language=lang,
                asset_type="audio_segment",
                title=f"{lang} Audio — {sec_label}",
                section_key=sec_key,
                s3_key=s3_key,
                local_path=str(res.audio_path),
                duration_seconds=res.duration_seconds,
                metadata_json={"provider": provider, "characters": res.characters_used},
            )
        )

    merged_path = work_dir / "audio" / lang.lower() / "narration_merged.mp3"
    merge_audio_segments(segment_paths, merged_path)
    merged_s3 = build_media_s3_key(project.id, f"audio/{lang.lower()}/narration_merged.mp3")
    upload_media_file(merged_path, merged_s3, "audio/mpeg")
    db.add(
        VideoAsset(
            project_id=project.id,
            language=lang,
            asset_type="merged_audio",
            title=f"{lang} Merged Narration",
            section_key="full",
            s3_key=merged_s3,
            local_path=str(merged_path),
            duration_seconds=round(total_duration, 2),
            metadata_json={"segments": len(segment_paths)},
        )
    )
    record_provider_usage(
        db,
        project_id=project.id,
        job_id=job.id,
        provider=provider,
        operation=f"tts_{lang.lower()}",
        units_consumed=float(total_chars),
        unit_type="characters",
        cost_usd=total_cost_usd,
    )
    project.status = "audio_ready"
    return {"language": lang, "characters": total_chars, "duration_seconds": round(total_duration, 2)}


async def _run_avatar_job(db: Session, job: VideoGenerationJob, project: VideoProject) -> dict:
    check_monthly_budget(db)
    lang = job.language or "English"
    lang_ver = db.scalar(
        select(VideoLanguageVersion).where(
            VideoLanguageVersion.project_id == project.id, VideoLanguageVersion.language == lang
        )
    )
    if lang_ver is None:
        raise ValueError(f"Language version '{lang}' not found.")

    teacher = (
        db.get(VideoTeacherProfile, job.payload_json.get("teacher_profile_id") or project.teacher_profile_id)
        if (job.payload_json.get("teacher_profile_id") or project.teacher_profile_id)
        else db.scalar(select(VideoTeacherProfile).where(VideoTeacherProfile.is_active.is_(True)))
    )
    avatar_id = teacher.external_avatar_id if teacher else "avatar_aarav_edu_v1"

    budget_secs = min(
        int(job.payload_json.get("avatar_seconds_budget") or 60),
        settings.video_max_avatar_seconds_per_lesson,
    )
    half_budget = max(15, budget_secs // 2)
    work_dir = project_work_dir(project.id)

    clips_meta: list[dict] = []
    for sec_key in ("introduction", "conclusion"):
        text = str(lang_ver.sections_json.get(sec_key) or "").strip()
        if not text:
            continue
        out_mp4 = work_dir / "avatar" / lang.lower() / f"{sec_key}.mp4"
        res = await generate_heygen_avatar_clip(
            avatar_id=avatar_id,
            script_text=text,
            voice_id="default",
            out_path=out_mp4,
            max_seconds=half_budget,
        )
        s3_key = build_media_s3_key(project.id, f"avatar/{lang.lower()}/{sec_key}.mp4")
        upload_media_file(res.video_path, s3_key, "video/mp4")
        db.add(
            VideoAsset(
                project_id=project.id,
                language=lang,
                asset_type="avatar_clip",
                title=f"AI Teacher {sec_key.title()} ({lang})",
                section_key=sec_key,
                s3_key=s3_key,
                local_path=str(res.video_path),
                duration_seconds=res.duration_seconds,
                metadata_json={"provider": res.provider, "external_job_id": res.external_job_id},
            )
        )
        record_provider_usage(
            db,
            project_id=project.id,
            job_id=job.id,
            provider=res.provider,
            operation=f"avatar_{sec_key}",
            units_consumed=res.duration_seconds,
            unit_type="seconds",
            cost_usd=res.cost_usd,
        )
        clips_meta.append({"section": sec_key, "duration_seconds": res.duration_seconds})

    project.status = "avatar_ready"
    return {"language": lang, "avatar_clips": clips_meta}


def _run_visuals_job(db: Session, job: VideoGenerationJob, project: VideoProject) -> dict:
    lang = job.language or "English"
    lang_ver = db.scalar(
        select(VideoLanguageVersion).where(
            VideoLanguageVersion.project_id == project.id, VideoLanguageVersion.language == lang
        )
    )
    sections = lang_ver.sections_json if lang_ver else {}
    if not sections:
        script = db.scalar(
            select(VideoScript).where(VideoScript.project_id == project.id).order_by(VideoScript.version.desc())
        )
        sections = script.sections_json if script else {}

    work_dir = project_work_dir(project.id)
    slides = generate_project_slides(
        work_dir=work_dir,
        topic=project.topic,
        branch=project.branch,
        language=lang,
        sections=sections,
    )
    for item in slides:
        s3_key = build_media_s3_key(project.id, item["relative_s3"])
        upload_media_file(item["local_path"], s3_key, "image/svg+xml")
        db.add(
            VideoAsset(
                project_id=project.id,
                language=lang,
                asset_type="slide_svg",
                title=f"Slide: {item['title']}",
                section_key=item["section_key"],
                s3_key=s3_key,
                local_path=str(item["local_path"]),
                duration_seconds=0.0,
            )
        )
    return {"language": lang, "slides_count": len(slides)}


def _run_render_job(db: Session, job: VideoGenerationJob, project: VideoProject) -> dict:
    lang = job.language or "English"
    lang_ver = db.scalar(
        select(VideoLanguageVersion).where(
            VideoLanguageVersion.project_id == project.id, VideoLanguageVersion.language == lang
        )
    )
    if lang_ver is None:
        raise ValueError(f"Language version '{lang}' not found.")

    work_dir = project_work_dir(project.id)
    slide_assets = db.scalars(
        select(VideoAsset).where(
            VideoAsset.project_id == project.id,
            VideoAsset.language == lang,
            VideoAsset.asset_type == "slide_svg",
        )
    ).all()
    if not slide_assets:
        _run_visuals_job(db, job, project)
        db.flush()
        slide_assets = db.scalars(
            select(VideoAsset).where(
                VideoAsset.project_id == project.id,
                VideoAsset.language == lang,
                VideoAsset.asset_type == "slide_svg",
            )
        ).all()

    merged_audio = db.scalar(
        select(VideoAsset)
        .where(
            VideoAsset.project_id == project.id,
            VideoAsset.language == lang,
            VideoAsset.asset_type == "merged_audio",
        )
        .order_by(VideoAsset.created_at.desc())
    )
    avatar_assets = db.scalars(
        select(VideoAsset).where(
            VideoAsset.project_id == project.id,
            VideoAsset.language == lang,
            VideoAsset.asset_type == "avatar_clip",
        )
    ).all()

    vtt_text = lang_ver.subtitle_vtt
    if not vtt_text:
        _, vtt_text = build_subtitles(lang_ver.translated_narration_text)
        lang_ver.subtitle_vtt = vtt_text

    vtt_path = work_dir / "outputs" / lang.lower() / "subtitles.vtt"
    vtt_path.parent.mkdir(parents=True, exist_ok=True)
    vtt_path.write_text(vtt_text, encoding="utf-8")

    duration_sec = int(merged_audio.duration_seconds) if merged_audio and merged_audio.duration_seconds > 0 else project.target_duration_minutes * 60
    mp4_path, thumb_path, render_logs = render_lesson_mp4(
        work_dir=work_dir,
        language=lang,
        slide_paths=[Path(a.local_path) for a in slide_assets if a.local_path],
        audio_path=Path(merged_audio.local_path) if merged_audio and merged_audio.local_path else None,
        avatar_paths=[Path(a.local_path) for a in avatar_assets if a.local_path],
        subtitle_vtt_path=vtt_path,
        duration_seconds=duration_sec,
    )

    qc_report = validate_render_quality(
        video_path=mp4_path,
        thumbnail_path=thumb_path,
        subtitle_vtt=vtt_text,
        duration_seconds=duration_sec,
        target_duration_minutes=project.target_duration_minutes,
    )

    v_key = build_media_s3_key(project.id, f"outputs/{lang.lower()}/v{project.current_version}_1080p.mp4")
    t_key = build_media_s3_key(project.id, f"outputs/{lang.lower()}/v{project.current_version}_thumb.jpg")
    s_key = build_media_s3_key(project.id, f"outputs/{lang.lower()}/v{project.current_version}_subtitles.vtt")
    upload_media_file(mp4_path, v_key, "video/mp4")
    upload_media_file(thumb_path, t_key, "image/jpeg")
    upload_media_file(vtt_path, s_key, "text/vtt")

    chapters = project.production_plan_json.get("chapters", [])
    db.add(
        VideoOutput(
            project_id=project.id,
            lesson_id=project.lesson_id,
            version=project.current_version,
            language=lang,
            resolution="1080p",
            duration_seconds=duration_sec,
            video_s3_key=v_key,
            thumbnail_s3_key=t_key,
            subtitle_vtt_s3_key=s_key,
            chapters_json=chapters,
            qc_report_json=qc_report,
            is_published=False,
        )
    )
    job.logs_text = render_logs
    project.status = "review_pending" if qc_report["passed"] else "failed"
    return {"language": lang, "qc_report": qc_report, "video_s3_key": v_key}


async def process_job(db: Session, job: VideoGenerationJob) -> VideoGenerationJob:
    project = db.get(VideoProject, job.project_id)
    if project is None:
        job.status = "failed"
        job.error_message = "Parent VideoProject not found."
        db.commit()
        return job

    job.status = "running"
    job.started_at = datetime.now(timezone.utc)
    job.progress_pct = 15
    db.commit()

    try:
        if job.job_type == "translate":
            result = await _run_translate_job(db, job, project)
        elif job.job_type == "generate_audio":
            result = await _run_audio_job(db, job, project)
        elif job.job_type == "generate_avatar":
            result = await _run_avatar_job(db, job, project)
        elif job.job_type == "generate_visuals":
            result = _run_visuals_job(db, job, project)
        elif job.job_type == "render_video":
            result = _run_render_job(db, job, project)
        else:
            raise ValueError(f"Unknown job_type '{job.job_type}'")

        job.status = "completed"
        job.progress_pct = 100
        job.result_json = result
        job.finished_at = datetime.now(timezone.utc)
        db.commit()
    except Exception as exc:
        logger.exception("Video job %s failed", job.id)
        job.status = "failed"
        job.error_message = str(exc)[:1000]
        job.finished_at = datetime.now(timezone.utc)
        project.status = "failed"
        db.commit()

    db.refresh(job)
    return job


async def worker_loop(poll_seconds: float = 5.0) -> None:
    """Standalone K3s worker loop processing queued video generation & FFmpeg jobs."""
    logger.info("Learnova video worker started (poll=%.1fs)", poll_seconds)
    while True:
        db = SessionLocal()
        try:
            job = db.scalar(
                select(VideoGenerationJob)
                .where(VideoGenerationJob.status == "queued")
                .order_by(VideoGenerationJob.created_at.asc())
                .limit(1)
            )
            if job is not None:
                await process_job(db, job)
                continue
        finally:
            db.close()
        await asyncio.sleep(poll_seconds)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(worker_loop())
