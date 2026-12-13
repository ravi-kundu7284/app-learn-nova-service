from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from fastapi.responses import FileResponse
from jwt import InvalidTokenError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.security import create_access_token, decode_access_token
from app.db.session import get_db
from app.models.learning import Lesson, LessonProgress
from app.models.studio_integration import StudioSyncedRelease
from app.models.user import User, UserStatus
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

    # Prioritize synced releases from external AI Video Studio when active & published,
    # while preserving legacy Learnova VideoOutput items so existing courses keep working.
    media_token = create_access_token(current_user.id)

    def _with_media_token(raw_url: str) -> str:
        if not raw_url or not raw_url.startswith("/"):
            return raw_url
        sep = "&" if "?" in raw_url else "?"
        return f"{raw_url}{sep}media_token={media_token}"

    items: list[LessonVideoOutputItem] = []
    synced_active = db.scalars(
        select(StudioSyncedRelease)
        .where(
            StudioSyncedRelease.lesson_id == lesson.id,
            StudioSyncedRelease.is_published.is_(True),
            StudioSyncedRelease.is_current.is_(True),
        )
        .order_by(StudioSyncedRelease.version_number.desc(), StudioSyncedRelease.language.asc())
    ).all()
    synced_langs: set[str] = set()
    for rel in synced_active:
        if rel.language in synced_langs:
            continue
        synced_langs.add(rel.language)
        items.append(
            LessonVideoOutputItem(
                id=rel.id,
                language=rel.language,
                resolution=rel.resolution,
                duration_seconds=max(1, int(round(rel.duration_seconds))),
                video_url=_with_media_token(resolve_media_url(rel.video_s3_key)),
                thumbnail_url=_with_media_token(resolve_media_url(rel.thumbnail_s3_key)),
                subtitle_vtt=rel.subtitle_vtt,
                chapters=rel.chapters_json,
                version=rel.version_number,
            )
        )

    for lang, out in latest_by_lang.items():
        if lang in synced_langs:
            continue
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
                video_url=_with_media_token(resolve_media_url(out.video_s3_key)),
                thumbnail_url=_with_media_token(resolve_media_url(out.thumbnail_s3_key)),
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


def _authorize_media_user(
    *,
    db: Session,
    authorization: str | None,
    media_token: str | None,
) -> User:
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    elif media_token:
        token = media_token.strip()
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if not token:
        raise unauthorized
    try:
        user_id = decode_access_token(token).get("sub")
        if not user_id:
            raise unauthorized
    except InvalidTokenError:
        raise unauthorized from None
    user = db.get(User, user_id)
    if user is None or user.status != UserStatus.ACTIVE:
        raise unauthorized
    return user


@router.get("/media/{asset_path:path}")
def serve_local_video_media(
    asset_path: str,
    media_token: str | None = Query(default=None),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    """Serve rendered assets safely in local/dev mode via Bearer header or signed media_token."""
    _authorize_media_user(db=db, authorization=authorization, media_token=media_token)
    prefix = settings.video_s3_prefix.strip("/")
    rel = asset_path.lstrip("/")
    if rel.startswith(f"{prefix}/"):
        rel = rel[len(prefix) + 1 :]
    base_dir = Path(settings.video_work_dir).resolve()
    target = (base_dir / rel).resolve()
    if base_dir not in target.parents or not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media asset not found")
    return FileResponse(target)
