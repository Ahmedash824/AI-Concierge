"""Admin password hashing (scrypt) and signed, expiring session tokens — stdlib only."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

_N, _R, _P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt:{_N}:{_R}:{_P}:{salt.hex()}:{digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        algo, n, r, p, salt, digest = stored.strip().split(":")
        if algo != "scrypt":
            return False
        candidate = hashlib.scrypt(
            password.encode(), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p), dklen=len(digest) // 2
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(candidate.hex(), digest)


def webhook_secret(secret_key: str, tenant_id: str) -> str:
    """Signing secret of one tenant's webhooks: safe to share with that client, reveals nothing about SECRET_KEY."""
    return hmac.new(secret_key.encode(), f"webhook:{tenant_id}".encode(), hashlib.sha256).hexdigest()


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def make_token(secret: str, ttl_seconds: int = 12 * 3600, *, password_hash: str = "") -> str:
    """Token bound to the current password hash, so changing the password logs everyone out."""
    payload = _b64(json.dumps({"exp": int(time.time()) + ttl_seconds, "n": secrets.token_hex(8)}).encode())
    sig = hmac.new(f"{secret}|{password_hash}".encode(), payload.encode(), hashlib.sha256).digest()
    return f"{payload}.{_b64(sig)}"


def verify_token(token: str | None, secret: str, *, password_hash: str = "") -> bool:
    if not token or "." not in token:
        return False
    payload, sig = token.rsplit(".", 1)
    expected = hmac.new(f"{secret}|{password_hash}".encode(), payload.encode(), hashlib.sha256).digest()
    try:
        if not hmac.compare_digest(expected, _unb64(sig)):
            return False
        return json.loads(_unb64(payload))["exp"] > time.time()
    except (ValueError, KeyError):
        return False
