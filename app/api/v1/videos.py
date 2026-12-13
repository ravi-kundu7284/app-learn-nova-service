from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.db.session import get_db
from app.models.learning import Lesson, LessonProgress
from app.models.user import User
from app.models.video import VideoLanguageVersion, VideoLearnerPlayback, VideoOutput
from app.schemas.video import (
    LessonVideoOutputItem,
    LessonVideosResponse,
    PlaybackUpdateRequest,
)
from app.services.seed import ensure_seeded
from app.services.video_storage import resolve_media_url

router = APIRouter(prefix="/videos", tags=["video learning"])


def _resolve_lesson(db: Session, lesson_id_or_slug: str) -> Lesson:
    ensure_seeded(db)
    lesson = db.get(Lesson, lesson_id_or_slug)
    if lesson is None:
        lesson = db.scalar(select(Lesson).where(Lesson.slug == lesson_id_or_slug))
    if lesson is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lesson not found")
    return lesson


@router.get("/lessons/{lesson_id}", response_model=LessonVideosResponse)
def get_lesson_videos(
    lesson_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lesson = _resolve_lesson(db, lesson_id)
    outputs = db.scalars(
        select(VideoOutput)
        .where(VideoOutput.lesson_id == lesson.id, VideoOutput.is_published.is_(True))
        .order_by(VideoOutput.version.desc(), VideoOutput.language.asc())
    ).all()

    # Keep latest published version per language
    latest_by_lang: dict[str, VideoOutput] = {}
    for out in outputs:
        if out.language not in latest_by_lang:
            latest_by_lang[out.language] = out

    items: list[LessonVideoOutputItem] = []
    for lang, out in latest_by_lang.items():
        lang_ver = db.scalar(
            select(VideoLanguageVersion)
            .where(
                VideoLanguageVersion.project_id == out.project_id,
                VideoLanguageVersion.language == lang,
            )
            .order_by(VideoLanguageVersion.updated_at.desc())
        )
        items.append(
            LessonVideoOutputItem(
                id=out.id,
                language=out.language,
                resolution=out.resolution,
                duration_seconds=out.duration_seconds,
                video_url=resolve_media_url(out.video_s3_key),
                thumbnail_url=resolve_media_url(out.thumbnail_s3_key),
                subtitle_vtt=lang_ver.subtitle_vtt if lang_ver else "",
                chapters=out.chapters_json,
                version=out.version,
            )
        )

    playback = db.scalar(
        select(VideoLearnerPlayback).where(
            VideoLearnerPlayback.user_id == current_user.id,
            VideoLearnerPlayback.lesson_id == lesson.id,
        )
    )
    return LessonVideosResponse(
        lesson_id=lesson.id,
        lesson_slug=lesson.slug,
        lesson_title=lesson.title,
        outputs=items,
        last_language=playback.language if playback else "English",
        last_position_seconds=playback.last_position_seconds if playback else 0,
        completed=playback.completed if playback else False,
    )


@router.post("/lessons/{lesson_id}/playback")
def update_lesson_playback(
    lesson_id: str,
    payload: PlaybackUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lesson = _resolve_lesson(db, lesson_id)
    playback = db.scalar(
        select(VideoLearnerPlayback).where(
            VideoLearnerPlayback.user_id == current_user.id,
            VideoLearnerPlayback.lesson_id == lesson.id,
        )
    )
    if playback is None:
        playback = VideoLearnerPlayback(user_id=current_user.id, lesson_id=lesson.id)
        db.add(playback)

    playback.language = payload.language
    playback.last_position_seconds = payload.last_position_seconds
    playback.completed = payload.completed or playback.completed

    if payload.completed:
        lp = db.scalar(
            select(LessonProgress).where(
                LessonProgress.user_id == current_user.id,
                LessonProgress.lesson_id == lesson.id,
            )
        )
        if lp is None:
            lp = LessonProgress(user_id=current_user.id, lesson_id=lesson.id)
            db.add(lp)
        lp.status = "completed"

    db.commit()
    return {
        "lesson_id": lesson.id,
        "language": playback.language,
        "last_position_seconds": playback.last_position_seconds,
        "completed": playback.completed,
    }


@router.get("/media/{asset_path:path}")
def serve_local_video_media(
    asset_path: str,
    current_user: User = Depends(get_current_user),
):
    """Serve rendered assets safely in local/dev mode when S3_BUCKET_NAME is unset."""
    prefix = settings.video_s3_prefix.strip("/")
    rel = asset_path.lstrip("/")
    if rel.startswith(f"{prefix}/"):
        rel = rel[len(prefix) + 1 :]
    base_dir = Path(settings.video_work_dir).resolve()
    target = (base_dir / rel).resolve()
    if base_dir not in target.parents or not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media asset not found")
    return FileResponse(target)
