"""Sprint 8 integration APIs connecting Learnova with the independent AI Video Studio."""

import json
from datetime import UTC, datetime
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.config import settings
from app.core.integration_auth import (
    build_s2s_headers,
    verify_s2s_signature,
    verify_webhook_signature,
)
from app.db.session import get_db
from app.models.document import DocumentAsset
from app.models.learning import Lesson, Module, Track
from app.models.studio_integration import StudioLessonLink, StudioSyncedRelease
from app.models.user import User, UserRole
from app.services.seed import ensure_seeded
from app.services.video_storage import build_media_s3_key, project_work_dir, upload_media_file

router = APIRouter(prefix="/integration", tags=["ai video studio integration"])
_learnova_admin = require_roles(UserRole.ADMIN, UserRole.INSTRUCTOR)


class ProvisionStudioProjectRequest(BaseModel):
    studio_tenant_id: str | None = None
    target_languages: list[str] = Field(default_factory=lambda: ["English", "Hindi", "Hinglish"])
    document_ids: list[str] = Field(default_factory=list)
    production_mode: str = "avatar_hybrid"


class MapLessonFromStudioRequest(BaseModel):
    lesson_id: str
    studio_tenant_id: str = ""
    studio_project_id: str
    studio_project_title: str = ""


class WebhookReleasePayload(BaseModel):
    event_id: str
    event: str  # release.published | release.activated | release.unpublished
    sent_at: str = ""
    studio_tenant_id: str = ""
    studio_project_id: str
    learnova_lesson_id: str
    learnova_track_id: str | None = None
    learnova_module_id: str | None = None
    release_id: str
    release_tag: str
    version_number: int = 1
    language: str = "English"
    title: str = ""
    duration_seconds: float = 0.0
    resolution: str = "720p"
    manifest_sha256: str = ""
    publishing_status: str = "published"
    is_current: bool = True
    published_at: str | None = None
    chapters: list[dict[str, Any]] = Field(default_factory=list)
    subtitle_vtt_text: str = ""
    video_download_path: str = ""
    thumbnail_download_path: str = ""


async def require_s2s_studio_auth(request: Request) -> bytes:
    """Authenticate service-to-service calls from AI Video Studio via HMAC-SHA256."""
    body = await request.body()
    ts = request.headers.get("X-Service-Timestamp")
    sig = request.headers.get("X-Service-Signature")
    path = request.url.path
    if not verify_s2s_signature(
        settings.studio_integration_secret,
        method=request.method,
        path=path,
        body_bytes=body,
        timestamp_str=ts,
        signature=sig,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired service-to-service HMAC signature",
        )
    return body


def _pull_studio_media_bytes(relative_or_full_path: str) -> bytes | None:
    if not relative_or_full_path:
        return None
    if relative_or_full_path.startswith(("http://", "https://")):
        url = relative_or_full_path
        from urllib.parse import urlparse

        sign_path = urlparse(url).path
    else:
        base = settings.studio_api_base_url.rstrip("/")
        if relative_or_full_path.startswith("/api/v1"):
            origin = base.removesuffix("/api/v1")
            url = f"{origin}{relative_or_full_path}"
            sign_path = relative_or_full_path
        else:
            rel = (
                relative_or_full_path
                if relative_or_full_path.startswith("/")
                else f"/{relative_or_full_path}"
            )
            url = f"{base}{rel}"
            from urllib.parse import urlparse

            sign_path = urlparse(url).path

    headers = build_s2s_headers(
        settings.studio_integration_secret,
        service_id="learnova",
        method="GET",
        path=sign_path,
    )
    try:
        resp = httpx.get(url, headers=headers, timeout=30.0)
        if resp.status_code == 200:
            return resp.content
    except httpx.HTTPError:
        return None
    return None


def _sync_release_record(
    db: Session,
    *,
    link: StudioLessonLink,
    lesson: Lesson,
    payload: WebhookReleasePayload,
    video_bytes: bytes | None = None,
    thumb_bytes: bytes | None = None,
) -> StudioSyncedRelease:
    release = db.scalar(
        select(StudioSyncedRelease).where(
            StudioSyncedRelease.studio_release_id == payload.release_id
        )
    )
    if release is None:
        release = StudioSyncedRelease(
            link_id=link.id,
            lesson_id=lesson.id,
            studio_release_id=payload.release_id,
            version_number=payload.version_number,
            release_tag=payload.release_tag,
            language=payload.language,
            title=payload.title or lesson.title,
            resolution=payload.resolution,
            duration_seconds=payload.duration_seconds,
            chapters_json=payload.chapters,
            manifest_sha256=payload.manifest_sha256,
        )
        db.add(release)

    is_unpub = payload.event == "release.unpublished" or payload.publishing_status == "unpublished"
    if not is_unpub:
        # Demote older synced releases on the same lesson for clean active versioning
        existing_all = db.scalars(
            select(StudioSyncedRelease).where(
                StudioSyncedRelease.lesson_id == lesson.id,
                StudioSyncedRelease.studio_release_id != payload.release_id,
            )
        ).all()
        for item in existing_all:
            if item.language == payload.language:
                item.is_current = False

        # Save local/S3 copies so Learnova learner player serves directly with zero tight coupling
        work = project_work_dir(f"studio_sync_{lesson.id}") / payload.release_tag
        work.mkdir(parents=True, exist_ok=True)
        if video_bytes:
            mp4_path = work / "release.mp4"
            mp4_path.write_bytes(video_bytes)
            video_key = build_media_s3_key(
                f"studio_sync_{lesson.id}", f"{payload.release_tag}/release.mp4"
            )
            upload_media_file(mp4_path, video_key, content_type="video/mp4")
            release.video_s3_key = video_key

        if thumb_bytes:
            thumb_path = work / "thumbnail.png"
            thumb_path.write_bytes(thumb_bytes)
            thumb_key = build_media_s3_key(
                f"studio_sync_{lesson.id}", f"{payload.release_tag}/thumbnail.png"
            )
            upload_media_file(thumb_path, thumb_key, content_type="image/png")
            release.thumbnail_s3_key = thumb_key

        if payload.subtitle_vtt_text:
            release.subtitle_vtt = payload.subtitle_vtt_text
        release.chapters_json = payload.chapters
        release.duration_seconds = payload.duration_seconds
        release.resolution = payload.resolution
        release.manifest_sha256 = payload.manifest_sha256
        release.is_published = True
        release.is_current = bool(payload.is_current)
        if payload.published_at:
            try:
                release.published_at = datetime.fromisoformat(payload.published_at)
            except ValueError:
                release.published_at = datetime.now(UTC)
        link.active_release_id = payload.release_id
        link.active_release_tag = payload.release_tag
        link.sync_status = "published"
    else:
        release.is_published = False
        release.is_current = False
        if link.active_release_id == payload.release_id:
            link.active_release_id = ""
            link.active_release_tag = ""
            link.sync_status = "unpublished"

    release.synced_at = datetime.now(UTC)
    link.last_synced_at = datetime.now(UTC)
    db.add(link)
    db.add(release)
    return release


# ---------------------------------------------------------------------------
# Service-to-Service Endpoints (called by AI Video Studio)
# ---------------------------------------------------------------------------


@router.get("/catalog")
def s2s_get_catalog(
    _: bytes = Depends(require_s2s_studio_auth),
    db: Session = Depends(get_db),
):
    ensure_seeded(db)
    tracks = db.scalars(select(Track).order_by(Track.branch.asc(), Track.title.asc())).all()
    modules = db.scalars(select(Module).order_by(Module.order_index.asc())).all()
    lessons = db.scalars(select(Lesson).order_by(Lesson.order_index.asc())).all()
    docs = db.scalars(select(DocumentAsset).order_by(DocumentAsset.created_at.desc())).all()
    links = {lnk.lesson_id: lnk for lnk in db.scalars(select(StudioLessonLink)).all()}

    return {
        "courses": [
            {
                "id": t.id,
                "slug": t.slug,
                "title": t.title,
                "branch": t.branch,
                "category": t.category,
                "level": t.level,
            }
            for t in tracks
        ],
        "modules": [
            {
                "id": m.id,
                "course_id": m.track_id,
                "order_index": m.order_index,
                "title": m.title,
                "summary": m.summary,
            }
            for m in modules
        ],
        "lessons": [
            {
                "id": les.id,
                "module_id": les.module_id,
                "slug": les.slug,
                "order_index": les.order_index,
                "lesson_type": les.lesson_type,
                "title": les.title,
                "summary": les.summary,
                "estimated_minutes": les.estimated_minutes,
                "studio_project_id": links[les.id].studio_project_id if les.id in links else None,
                "active_release_tag": links[les.id].active_release_tag if les.id in links else None,
                "sync_status": links[les.id].sync_status if les.id in links else None,
            }
            for les in lessons
        ],
        "documents": [
            {
                "id": d.id,
                "title": d.title,
                "category": d.category,
                "content_type": d.content_type,
                "size_bytes": d.size_bytes,
                "is_public_course_resource": d.is_public_course_resource,
            }
            for d in docs
        ],
    }


@router.get("/lessons/{lesson_id}/source-bundle")
def s2s_get_lesson_source_bundle(
    lesson_id: str,
    _: bytes = Depends(require_s2s_studio_auth),
    db: Session = Depends(get_db),
):
    ensure_seeded(db)
    lesson = db.get(Lesson, lesson_id) or db.scalar(select(Lesson).where(Lesson.slug == lesson_id))
    if lesson is None:
        raise HTTPException(status_code=404, detail="Lesson not found")
    module = db.get(Module, lesson.module_id)
    track = db.get(Track, module.track_id) if module else None
    docs = db.scalars(
        select(DocumentAsset).order_by(DocumentAsset.created_at.desc()).limit(25)
    ).all()

    return {
        "course": (
            {
                "id": track.id,
                "slug": track.slug,
                "title": track.title,
                "branch": track.branch,
            }
            if track
            else None
        ),
        "module": (
            {"id": module.id, "title": module.title, "summary": module.summary} if module else None
        ),
        "lesson": {
            "id": lesson.id,
            "slug": lesson.slug,
            "title": lesson.title,
            "summary": lesson.summary,
            "lesson_type": lesson.lesson_type,
            "estimated_minutes": lesson.estimated_minutes,
            "content_md": lesson.content_md,
            "tasks": lesson.tasks_json,
        },
        "documents": [
            {
                "id": d.id,
                "title": d.title,
                "category": d.category,
                "content_type": d.content_type,
                "size_bytes": d.size_bytes,
            }
            for d in docs
        ],
    }


@router.post("/lesson-links")
def s2s_upsert_lesson_link(
    payload: MapLessonFromStudioRequest,
    _: bytes = Depends(require_s2s_studio_auth),
    db: Session = Depends(get_db),
):
    """Record Studio <-> Learnova lesson mapping initiated from Studio UI."""
    ensure_seeded(db)
    lesson = db.get(Lesson, payload.lesson_id) or db.scalar(
        select(Lesson).where(Lesson.slug == payload.lesson_id)
    )
    if lesson is None:
        raise HTTPException(status_code=404, detail="Lesson not found")
    module = db.get(Module, lesson.module_id)
    track_id = module.track_id if module else None

    link = db.scalar(select(StudioLessonLink).where(StudioLessonLink.lesson_id == lesson.id))
    if link is None:
        link = StudioLessonLink(
            lesson_id=lesson.id,
            track_id=track_id,
            module_id=lesson.module_id,
            studio_tenant_id=payload.studio_tenant_id,
            studio_project_id=payload.studio_project_id,
            studio_project_title=payload.studio_project_title or lesson.title,
            sync_status="linked",
        )
    else:
        link.track_id = track_id
        link.module_id = lesson.module_id
        link.studio_tenant_id = payload.studio_tenant_id
        link.studio_project_id = payload.studio_project_id
        link.studio_project_title = payload.studio_project_title or link.studio_project_title
    db.add(link)
    db.commit()
    db.refresh(link)
    return {"id": link.id, "lesson_id": link.lesson_id, "studio_project_id": link.studio_project_id}


@router.post("/webhooks/studio")
async def receive_studio_webhook(
    request: Request,
    db: Session = Depends(get_db),
):
    """Receive signed immutable release events from AI Video Studio."""
    body = await request.body()
    ts = request.headers.get("X-Webhook-Timestamp")
    sig = request.headers.get("X-Webhook-Signature")
    if not verify_webhook_signature(
        settings.studio_webhook_secret,
        body_bytes=body,
        timestamp_str=ts,
        signature=sig,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook HMAC signature",
        )

    try:
        payload = WebhookReleasePayload.model_validate(json.loads(body.decode("utf-8")))
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid webhook payload: {exc}") from exc

    ensure_seeded(db)
    lesson = db.get(Lesson, payload.learnova_lesson_id) or db.scalar(
        select(Lesson).where(Lesson.slug == payload.learnova_lesson_id)
    )
    if lesson is None:
        raise HTTPException(status_code=404, detail="Target Learnova lesson not found")

    link = db.scalar(select(StudioLessonLink).where(StudioLessonLink.lesson_id == lesson.id))
    if link is None:
        link = StudioLessonLink(
            lesson_id=lesson.id,
            track_id=payload.learnova_track_id,
            module_id=payload.learnova_module_id or lesson.module_id,
            studio_tenant_id=payload.studio_tenant_id,
            studio_project_id=payload.studio_project_id,
            studio_project_title=payload.title or lesson.title,
        )
        db.add(link)
        db.flush()

    video_bytes = None
    thumb_bytes = None
    if payload.event != "release.unpublished":
        video_bytes = _pull_studio_media_bytes(payload.video_download_path)
        thumb_bytes = _pull_studio_media_bytes(payload.thumbnail_download_path)

    release = _sync_release_record(
        db,
        link=link,
        lesson=lesson,
        payload=payload,
        video_bytes=video_bytes,
        thumb_bytes=thumb_bytes,
    )
    db.commit()
    db.refresh(release)
    return {
        "status": "synced",
        "event_id": payload.event_id,
        "lesson_id": lesson.id,
        "release_tag": release.release_tag,
        "is_published": release.is_published,
        "is_current": release.is_current,
        "has_video_file": bool(release.video_s3_key),
    }


# ---------------------------------------------------------------------------
# Admin UI-facing Integration Endpoints (called by Learnova Admin)
# ---------------------------------------------------------------------------


@router.get("/studio/status")
def get_studio_integration_status(
    current_user: User = Depends(_learnova_admin),
    db: Session = Depends(get_db),
):
    links = db.scalars(select(StudioLessonLink).order_by(StudioLessonLink.updated_at.desc())).all()
    return {
        "studio_api_base_url": settings.studio_api_base_url,
        "studio_ui_base_url": settings.studio_ui_base_url,
        "s2s_configured": bool(settings.studio_integration_secret),
        "webhook_configured": bool(settings.studio_webhook_secret),
        "linked_lessons_count": len(links),
    }


@router.get("/studio/links")
def list_studio_lesson_links(
    current_user: User = Depends(_learnova_admin),
    db: Session = Depends(get_db),
):
    ensure_seeded(db)
    links = db.scalars(select(StudioLessonLink).order_by(StudioLessonLink.updated_at.desc())).all()
    lessons = {les.id: les for les in db.scalars(select(Lesson)).all()}
    releases_by_link: dict[str, list[dict[str, Any]]] = {}
    for r in db.scalars(
        select(StudioSyncedRelease).order_by(StudioSyncedRelease.version_number.desc())
    ).all():
        releases_by_link.setdefault(r.link_id, []).append(
            {
                "id": r.id,
                "studio_release_id": r.studio_release_id,
                "version_number": r.version_number,
                "release_tag": r.release_tag,
                "language": r.language,
                "duration_seconds": r.duration_seconds,
                "resolution": r.resolution,
                "is_published": r.is_published,
                "is_current": r.is_current,
                "manifest_sha256": r.manifest_sha256,
            }
        )

    return [
        {
            "id": lnk.id,
            "lesson_id": lnk.lesson_id,
            "lesson_slug": lessons[lnk.lesson_id].slug if lnk.lesson_id in lessons else "",
            "lesson_title": lessons[lnk.lesson_id].title if lnk.lesson_id in lessons else "",
            "track_id": lnk.track_id,
            "module_id": lnk.module_id,
            "studio_tenant_id": lnk.studio_tenant_id,
            "studio_project_id": lnk.studio_project_id,
            "studio_project_title": lnk.studio_project_title,
            "active_release_id": lnk.active_release_id,
            "active_release_tag": lnk.active_release_tag,
            "sync_status": lnk.sync_status,
            "studio_project_url": (
                f"{settings.studio_ui_base_url.rstrip('/')}/projects/{lnk.studio_project_id}"
            ),
            "releases": releases_by_link.get(lnk.id, []),
        }
        for lnk in links
    ]


@router.post("/studio/lessons/{lesson_id}/provision", status_code=status.HTTP_201_CREATED)
def provision_studio_project_for_lesson(
    lesson_id: str,
    payload: ProvisionStudioProjectRequest,
    current_user: User = Depends(_learnova_admin),
    db: Session = Depends(get_db),
):
    """Create/link a mapped AI Video Studio project and transfer canonical lesson sources."""
    ensure_seeded(db)
    lesson = db.get(Lesson, lesson_id) or db.scalar(select(Lesson).where(Lesson.slug == lesson_id))
    if lesson is None:
        raise HTTPException(status_code=404, detail="Lesson not found")
    module = db.get(Module, lesson.module_id)
    track = db.get(Track, module.track_id) if module else None

    docs = []
    if payload.document_ids:
        docs = db.scalars(
            select(DocumentAsset).where(DocumentAsset.id.in_(payload.document_ids))
        ).all()

    req_body = {
        "studio_tenant_id": payload.studio_tenant_id,
        "requested_by_email": current_user.email,
        "requested_by_name": current_user.full_name,
        "course": (
            {
                "id": track.id,
                "slug": track.slug,
                "title": track.title,
                "branch": track.branch,
            }
            if track
            else {"id": "", "slug": "general", "title": "General", "branch": "General"}
        ),
        "module": (
            {"id": module.id, "title": module.title} if module else {"id": "", "title": "Module"}
        ),
        "lesson": {
            "id": lesson.id,
            "slug": lesson.slug,
            "title": lesson.title,
            "summary": lesson.summary,
            "estimated_minutes": lesson.estimated_minutes,
            "content_md": lesson.content_md,
            "tasks": lesson.tasks_json,
        },
        "documents": [
            {
                "id": d.id,
                "title": d.title,
                "category": d.category,
                "content_type": d.content_type,
                "size_bytes": d.size_bytes,
            }
            for d in docs
        ],
        "target_languages": payload.target_languages,
        "production_mode": payload.production_mode,
    }
    body_bytes = json.dumps(req_body).encode("utf-8")
    base = settings.studio_api_base_url.rstrip("/")
    target_url = f"{base}/integration/learnova/provision"
    from urllib.parse import urlparse

    sign_path = urlparse(target_url).path
    headers = {
        **build_s2s_headers(
            settings.studio_integration_secret,
            service_id="learnova",
            method="POST",
            path=sign_path,
            body_bytes=body_bytes,
        ),
        "Content-Type": "application/json",
    }

    try:
        resp = httpx.post(target_url, content=body_bytes, headers=headers, timeout=20.0)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Cannot reach AI Video Studio at {target_url}: {exc}",
        ) from exc

    if resp.status_code >= 400:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI Video Studio returned {resp.status_code}: {resp.text[:300]}",
        )

    data = resp.json()
    link = db.scalar(select(StudioLessonLink).where(StudioLessonLink.lesson_id == lesson.id))
    if link is None:
        link = StudioLessonLink(
            lesson_id=lesson.id,
            track_id=track.id if track else None,
            module_id=lesson.module_id,
            studio_tenant_id=data["studio_tenant_id"],
            studio_project_id=data["studio_project_id"],
            studio_project_title=data.get("studio_project_title") or lesson.title,
            sync_status="linked",
            created_by=current_user.id,
        )
        db.add(link)
    else:
        link.studio_tenant_id = data["studio_tenant_id"]
        link.studio_project_id = data["studio_project_id"]
        link.studio_project_title = data.get("studio_project_title") or link.studio_project_title

    db.commit()
    db.refresh(link)
    return {
        "link_id": link.id,
        "lesson_id": lesson.id,
        "studio_tenant_id": link.studio_tenant_id,
        "studio_project_id": link.studio_project_id,
        "studio_project_url": (
            f"{settings.studio_ui_base_url.rstrip('/')}/projects/{link.studio_project_id}"
        ),
        "sources_transferred": data.get("sources_imported", 0),
    }


@router.post("/studio/lessons/{lesson_id}/sync")
def pull_sync_latest_from_studio(
    lesson_id: str,
    current_user: User = Depends(_learnova_admin),
    db: Session = Depends(get_db),
):
    """Manual fallback pull-sync of immutable published releases from AI Video Studio."""
    link = db.scalar(select(StudioLessonLink).where(StudioLessonLink.lesson_id == lesson_id))
    if link is None:
        raise HTTPException(
            status_code=404, detail="Lesson is not linked to an AI Video Studio project."
        )
    lesson = db.get(Lesson, lesson_id)
    if lesson is None:
        raise HTTPException(status_code=404, detail="Lesson not found")

    base = settings.studio_api_base_url.rstrip("/")
    url = f"{base}/integration/learnova/projects/{link.studio_project_id}/releases"
    from urllib.parse import urlparse

    headers = build_s2s_headers(
        settings.studio_integration_secret,
        service_id="learnova",
        method="GET",
        path=urlparse(url).path,
    )
    try:
        resp = httpx.get(url, headers=headers, timeout=20.0)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"Failed to contact Studio: {exc}") from exc
    if resp.status_code >= 400:
        raise HTTPException(status_code=502, detail=f"Studio returned {resp.status_code}")

    releases = resp.json().get("releases", [])
    synced_count = 0
    for rel in releases:
        wh = WebhookReleasePayload(
            event_id=f"pull-{rel['id']}",
            event="release.published"
            if rel.get("publishing_status") == "published"
            else "release.unpublished",
            studio_tenant_id=link.studio_tenant_id,
            studio_project_id=link.studio_project_id,
            learnova_lesson_id=lesson.id,
            release_id=rel["id"],
            release_tag=rel["release_tag"],
            version_number=rel["version_number"],
            language=rel.get("language", "English"),
            title=rel.get("title", lesson.title),
            duration_seconds=float(rel.get("duration_seconds") or 0.0),
            resolution=rel.get("resolution", "720p"),
            manifest_sha256=rel.get("manifest_sha256", ""),
            publishing_status=rel.get("publishing_status", "published"),
            is_current=bool(rel.get("is_current", False)),
            published_at=rel.get("published_at"),
            chapters=rel.get("chapters", []),
            subtitle_vtt_text=rel.get("subtitle_vtt_text", ""),
            video_download_path=rel.get("video_download_path", ""),
            thumbnail_download_path=rel.get("thumbnail_download_path", ""),
        )
        vbytes = (
            _pull_studio_media_bytes(wh.video_download_path)
            if wh.event != "release.unpublished"
            else None
        )
        tbytes = (
            _pull_studio_media_bytes(wh.thumbnail_download_path)
            if wh.event != "release.unpublished"
            else None
        )
        _sync_release_record(
            db, link=link, lesson=lesson, payload=wh, video_bytes=vbytes, thumb_bytes=tbytes
        )
        synced_count += 1

    db.commit()
    return {
        "lesson_id": lesson.id,
        "synced_releases": synced_count,
        "active_release_tag": link.active_release_tag,
    }
