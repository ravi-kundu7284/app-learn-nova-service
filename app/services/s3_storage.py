import re
import uuid

from fastapi import HTTPException, status

from app.core.config import settings

ALLOWED_DOCUMENT_MIME_TYPES = {
    "application/pdf",
    "text/plain",
    "text/markdown",
    "image/png",
    "image/jpeg",
}


def build_document_s3_key(owner_id: str, category: str, filename: str) -> str:
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", filename.strip())[:80] or "document"
    prefix = settings.s3_documents_prefix.strip("/")
    return f"{prefix}/{category}/{owner_id}/{uuid.uuid4()}-{safe_name}"


def validate_upload_metadata(content_type: str, size_bytes: int) -> None:
    if content_type not in ALLOWED_DOCUMENT_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Allowed types: PDF, Markdown, plain text, PNG, JPEG.",
        )
    if size_bytes <= 0 or size_bytes > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File size must be between 1 byte and {settings.max_upload_bytes} bytes.",
        )


def _get_s3_client():
    if not settings.s3_bucket_name:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Private S3 storage is not configured. Set S3_BUCKET_NAME on the backend.",
        )
    import boto3
    from botocore.config import Config

    return boto3.client(
        "s3",
        region_name=settings.s3_region,
        config=Config(signature_version="s3v4"),
    )


def create_presigned_upload_url(s3_key: str, content_type: str, size_bytes: int) -> str:
    client = _get_s3_client()
    return client.generate_presigned_url(
        "put_object",
        Params={
            "Bucket": settings.s3_bucket_name,
            "Key": s3_key,
            "ContentType": content_type,
            "ContentLength": size_bytes,
            "ServerSideEncryption": "AES256",
        },
        ExpiresIn=settings.s3_presigned_expire_seconds,
    )


def create_presigned_download_url(s3_key: str) -> str:
    client = _get_s3_client()
    return client.generate_presigned_url(
        "get_object",
        Params={
            "Bucket": settings.s3_bucket_name,
            "Key": s3_key,
        },
        ExpiresIn=settings.s3_presigned_expire_seconds,
    )
