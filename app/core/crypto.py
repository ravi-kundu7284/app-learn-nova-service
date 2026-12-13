import base64
import hashlib
import hmac
import os

from app.core.config import settings


def _derive_keys(secret: str) -> tuple[bytes, bytes]:
    master = hashlib.sha256(secret.encode("utf-8")).digest()
    enc_key = hmac.new(master, b"learnova-ai-key-enc-v1", hashlib.sha256).digest()
    mac_key = hmac.new(master, b"learnova-ai-key-mac-v1", hashlib.sha256).digest()
    return enc_key, mac_key


def _keystream(enc_key: bytes, nonce: bytes, length: int) -> bytes:
    blocks: list[bytes] = []
    counter = 0
    while sum(len(b) for b in blocks) < length:
        blocks.append(hmac.new(enc_key, nonce + counter.to_bytes(4, "big"), hashlib.sha256).digest())
        counter += 1
    return b"".join(blocks)[:length]


def encrypt_secret(plaintext: str) -> str:
    """Encrypt a secret using authenticated HMAC-SHA256-CTR (EtM) without extra dependencies."""
    if not plaintext:
        return ""
    enc_key, mac_key = _derive_keys(settings.jwt_secret_key)
    nonce = os.urandom(16)
    raw = plaintext.encode("utf-8")
    stream = _keystream(enc_key, nonce, len(raw))
    ciphertext = bytes(a ^ b for a, b in zip(raw, stream, strict=True))
    tag = hmac.new(mac_key, b"v1:" + nonce + ciphertext, hashlib.sha256).digest()
    token = base64.urlsafe_b64encode(nonce + ciphertext + tag).decode("ascii")
    return f"v1:{token}"


def decrypt_secret(token: str) -> str:
    """Decrypt and verify a secret created by encrypt_secret."""
    if not token:
        return ""
    if not token.startswith("v1:"):
        raise ValueError("Unsupported encrypted secret format")
    payload = base64.urlsafe_b64decode(token[3:].encode("ascii"))
    if len(payload) < 48:
        raise ValueError("Corrupted encrypted secret")
    nonce = payload[:16]
    tag = payload[-32:]
    ciphertext = payload[16:-32]
    enc_key, mac_key = _derive_keys(settings.jwt_secret_key)
    expected = hmac.new(mac_key, b"v1:" + nonce + ciphertext, hashlib.sha256).digest()
    if not hmac.compare_digest(tag, expected):
        raise ValueError("Secret integrity verification failed")
    stream = _keystream(enc_key, nonce, len(ciphertext))
    plaintext = bytes(a ^ b for a, b in zip(ciphertext, stream, strict=True))
    return plaintext.decode("utf-8")


def mask_api_key(api_key: str) -> str:
    """Return a non-sensitive masked display string such as sk-...9aBc."""
    cleaned = api_key.strip()
    if not cleaned:
        return ""
    if len(cleaned) <= 8:
        return "*" * len(cleaned)
    prefix = cleaned[:3] if cleaned.startswith("sk-") else ""
    return f"{prefix}...{cleaned[-4:]}"
