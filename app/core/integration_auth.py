"""HMAC-SHA256 service-to-service and webhook authentication helpers for Sprint 8."""

import hashlib
import hmac
import time

MAX_CLOCK_SKEW_SECONDS = 300


def compute_s2s_signature(
    secret: str,
    *,
    timestamp: str,
    method: str,
    path: str,
    body_bytes: bytes = b"",
) -> str:
    body_hash = hashlib.sha256(body_bytes).hexdigest()
    canonical = f"{timestamp}.{method.upper()}.{path}.{body_hash}".encode()
    return hmac.new(secret.encode("utf-8"), canonical, hashlib.sha256).hexdigest()


def build_s2s_headers(
    secret: str,
    *,
    service_id: str,
    method: str,
    path: str,
    body_bytes: bytes = b"",
) -> dict[str, str]:
    ts = str(int(time.time()))
    sig = compute_s2s_signature(
        secret, timestamp=ts, method=method, path=path, body_bytes=body_bytes
    )
    return {
        "X-Service-Id": service_id,
        "X-Service-Timestamp": ts,
        "X-Service-Signature": sig,
    }


def verify_s2s_signature(
    secret: str,
    *,
    method: str,
    path: str,
    body_bytes: bytes,
    timestamp_str: str | None,
    signature: str | None,
) -> bool:
    if not secret or not timestamp_str or not signature:
        return False
    try:
        ts = int(timestamp_str)
    except ValueError:
        return False
    if abs(int(time.time()) - ts) > MAX_CLOCK_SKEW_SECONDS:
        return False
    expected = compute_s2s_signature(
        secret, timestamp=timestamp_str, method=method, path=path, body_bytes=body_bytes
    )
    clean_sig = signature.removeprefix("sha256=").strip()
    return hmac.compare_digest(expected, clean_sig)


def verify_webhook_signature(
    secret: str,
    *,
    body_bytes: bytes,
    timestamp_str: str | None,
    signature: str | None,
) -> bool:
    if not secret or not timestamp_str or not signature:
        return False
    try:
        ts = int(timestamp_str)
    except ValueError:
        return False
    if abs(int(time.time()) - ts) > MAX_CLOCK_SKEW_SECONDS:
        return False
    signed_payload = f"{timestamp_str}.".encode() + body_bytes
    expected = hmac.new(secret.encode("utf-8"), signed_payload, hashlib.sha256).hexdigest()
    clean_sig = signature.removeprefix("sha256=").strip()
    return hmac.compare_digest(expected, clean_sig)
