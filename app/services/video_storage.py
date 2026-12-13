from pathlib import Path

from app.core.config import settings


def project_work_dir(project_id: str) -> Path:
    root = Path(settings.video_work_dir) / project_id
    root.mkdir(parents=True, exist_ok=True)
    return root


def build_media_s3_key(project_id: str, relative_path: str) -> str:
    prefix = settings.video_s3_prefix.strip("/")
    clean_rel = relative_path.lstrip("/")
    return f"{prefix}/{project_id}/{clean_rel}"


def upload_media_file(local_path: Path, s3_key: str, content_type: str = "application/octet-stream") -> str:
    """Upload rendered media to private S3 if configured; otherwise return local storage key."""
    if not settings.s3_bucket_name:
        return s3_key

    import boto3
    from botocore.config import Config

    client = boto3.client(
        "s3",
        region_name=settings.s3_region,
        config=Config(signature_version="s3v4"),
    )
    client.upload_file(
        str(local_path),
        settings.s3_bucket_name,
        s3_key,
        ExtraArgs={"ContentType": content_type, "ServerSideEncryption": "AES256"},
    )
    return s3_key


def resolve_media_url(s3_key: str) -> str:
    """Return a presigned S3 GET URL when S3 is configured, else a backend media route."""
    if not s3_key:
        return ""
    if settings.s3_bucket_name:
        import boto3
        from botocore.config import Config

        client = boto3.client(
            "s3",
            region_name=settings.s3_region,
            config=Config(signature_version="s3v4"),
        )
        return client.generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.s3_bucket_name, "Key": s3_key},
            ExpiresIn=settings.s3_presigned_expire_seconds,
        )
    return f"{settings.api_v1_prefix}/videos/media/{s3_key}"
