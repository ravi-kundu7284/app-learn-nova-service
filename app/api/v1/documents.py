from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.db.session import get_db
from app.models.document import DocumentAsset
from app.models.user import User, UserRole
from app.services import s3_storage

router = APIRouter(prefix="/documents", tags=["documents"])


class PresignUploadRequest(BaseModel):
    title: str = Field(min_length=2, max_length=180)
    filename: str = Field(min_length=1, max_length=120)
    category: Literal["course_pdf", "learner_doc", "generated_note", "resource"] = "learner_doc"
    content_type: str = Field(min_length=3, max_length=120)
    size_bytes: int = Field(ge=1)
    is_public_course_resource: bool = False


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_id: str
    title: str
    category: str
    content_type: str
    size_bytes: int
    is_public_course_resource: bool
    created_at: datetime


class PresignUploadResponse(BaseModel):
    document: DocumentResponse
    upload_url: str
    expires_in: int


class PresignDownloadResponse(BaseModel):
    document_id: str
    download_url: str
    expires_in: int


@router.post(
    "/presign-upload",
    response_model=PresignUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
def presign_document_upload(
    payload: PresignUploadRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    s3_storage.validate_upload_metadata(payload.content_type, payload.size_bytes)
    if payload.is_public_course_resource and current_user.role not in (
        UserRole.ADMIN,
        UserRole.INSTRUCTOR,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only instructors or admins can publish shared course resources.",
        )

    s3_key = s3_storage.build_document_s3_key(
        owner_id=current_user.id,
        category=payload.category,
        filename=payload.filename,
    )
    upload_url = s3_storage.create_presigned_upload_url(
        s3_key=s3_key,
        content_type=payload.content_type,
        size_bytes=payload.size_bytes,
    )
    asset = DocumentAsset(
        owner_id=current_user.id,
        title=payload.title.strip(),
        category=payload.category,
        s3_key=s3_key,
        content_type=payload.content_type,
        size_bytes=payload.size_bytes,
        is_public_course_resource=payload.is_public_course_resource,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return PresignUploadResponse(
        document=DocumentResponse.model_validate(asset),
        upload_url=upload_url,
        expires_in=settings.s3_presigned_expire_seconds,
    )


@router.get("", response_model=list[DocumentResponse])
def list_accessible_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(DocumentAsset).order_by(DocumentAsset.created_at.desc())
    if current_user.role != UserRole.ADMIN:
        stmt = stmt.where(
            or_(
                DocumentAsset.owner_id == current_user.id,
                DocumentAsset.is_public_course_resource.is_(True),
            )
        )
    return db.scalars(stmt).all()


@router.get("/{document_id}/download-url", response_model=PresignDownloadResponse)
def get_presigned_download_url(
    document_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    asset = db.get(DocumentAsset, document_id)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")

    is_authorized = (
        asset.owner_id == current_user.id
        or asset.is_public_course_resource
        or current_user.role == UserRole.ADMIN
    )
    if not is_authorized:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to access this document.",
        )

    download_url = s3_storage.create_presigned_download_url(asset.s3_key)
    return PresignDownloadResponse(
        document_id=asset.id,
        download_url=download_url,
        expires_in=settings.s3_presigned_expire_seconds,
    )
