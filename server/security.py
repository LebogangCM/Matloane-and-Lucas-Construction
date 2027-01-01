"""Security primitives for the Matloane and Lucas Construction backend.

Uses only Python standard library + argon2-cffi. No passwords or secrets are
ever logged, returned by an API, or stored in plaintext.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import os
import re
import secrets
import struct
import time
from collections import defaultdict, deque
from http.cookies import SimpleCookie
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

PH = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=2, hash_len=32, salt_len=16)

SESSION_COOKIE = "mlc_session"
CSRF_COOKIE = "mlc_csrf"
SESSION_TTL = 8 * 3600          # 8 hours idle/absolute expiry
MFA_CHALLENGE_TTL = 300         # 5 minutes

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "owner": {
        "enquiries:read", "enquiries:write", "enquiries:delete",
        "content:read", "content:write", "settings:read", "settings:write",
        "users:read", "users:write", "audit:read", "backup:write",
    },
    "admin": {
        "enquiries:read", "enquiries:write", "enquiries:delete",
        "content:read", "content:write", "settings:read", "settings:write",
        "audit:read",
    },
    "manager": {
        "enquiries:read", "enquiries:write",
        "content:read", "content:write",
    },
    "enquiry_staff": {
        "enquiries:read", "enquiries:write",
    },
}


# ---------------------------------------------------------------------------
# Password hashing
# ---------------------------------------------------------------------------
def hash_password(password: str) -> str:
    return PH.hash(password)


def verify_password(stored_hash: str, password: str) -> bool:
    try:
        return PH.verify(stored_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError, ValueError):
        return False


def password_strength_ok(password: str) -> tuple[bool, str]:
    if len(password) < 12:
        return False, "Password must be at least 12 characters."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return False, "Password must include letters and numbers."
    return True, ""


# ---------------------------------------------------------------------------
# TOTP MFA (RFC 6238, SHA-1, 30s step, 6 digits)
# ---------------------------------------------------------------------------
def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def totp_code(secret: str, counter: int) -> str:
    key = base64.b32decode(secret.upper() + "=" * (-len(secret) % 8))
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{code % 1_000_000:06d}"


def verify_totp(secret: str, code: str, window: int = 1) -> bool:
    if not secret or not re.fullmatch(r"\d{6}", str(code or "")):
        return False
    current = int(time.time()) // 30
    for delta in range(-window, window + 1):
        if hmac.compare_digest(totp_code(secret, current + delta), str(code)):
            return True
    return False


# ---------------------------------------------------------------------------
# Rate limiting (in-memory sliding window per key; restarted on process restart)
# ---------------------------------------------------------------------------
class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str, limit: int, window: int) -> bool:
        now = time.time()
        q = self._hits[key]
        while q and q[0] < now - window:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True

    def reset(self, key: str) -> None:
        self._hits.pop(key, None)


# ---------------------------------------------------------------------------
# Cookies / CSRF
# ---------------------------------------------------------------------------
def parse_cookies(headers: Any) -> dict[str, str]:
    raw = headers.get("Cookie", "")
    c = SimpleCookie()
    try:
        c.load(raw)
    except Exception:
        return {}
    return {k: v.value for k, v in c.items()}


def set_cookie(name: str, value: str, *, httponly: bool, secure: bool, max_age: int | None = None,
               samesite: str = "Strict", path: str = "/") -> str:
    parts = [f"{name}={value}", f"Path={path}", f"SameSite={samesite}"]
    if httponly:
        parts.append("HttpOnly")
    if secure:
        parts.append("Secure")
    if max_age is not None:
        parts.append(f"Max-Age={max_age}")
    return "; ".join(parts)


def csrf_valid(headers: Any, cookies: dict[str, str]) -> bool:
    token = headers.get("X-CSRF-Token", "")
    cookie_token = cookies.get(CSRF_COOKIE, "")
    return bool(token and cookie_token and hmac.compare_digest(token, cookie_token))


# ---------------------------------------------------------------------------
# Input validation / output encoding helpers
# ---------------------------------------------------------------------------
def clean_str(value: Any, max_len: int = 500) -> str:
    return str(value or "").strip()[:max_len]


def valid_email(email: str) -> bool:
    return bool(re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]{2,}", email or "")) and len(email) <= 254


def valid_phone(phone: str) -> bool:
    digits = re.sub(r"\D", "", phone or "")
    return 7 <= len(digits) <= 15


def safe_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def escape_html(text: str) -> str:
    return html.escape(text, quote=True)


# Allowed magic-byte signatures for uploaded files (never trust Content-Type or extension)
UPLOAD_SIGNATURES = (
    (b"\xff\xd8\xff", ".jpg", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", ".png", "image/png"),
    (b"RIFF", ".webp", "image/webp"),
    (b"%PDF-", ".pdf", "application/pdf"),
)


def inspect_upload(data: bytes) -> tuple[str, str] | None:
    """Return (safe_extension, mime_type) if data matches an allowed signature."""
    for sig, ext, mime in UPLOAD_SIGNATURES:
        if data.startswith(sig):
            if ext == ".webp" and not (len(data) > 12 and data[8:12] == b"WEBP"):
                continue
            return ext, mime
    return None


def security_headers(secure: bool) -> dict[str, str]:
    csp = (
        "default-src 'self'; "
        "script-src 'self' https://cdnjs.cloudflare.com; "
        "style-src 'self' https://fonts.googleapis.com 'unsafe-inline'; "
        "font-src 'self' https://fonts.gstatic.com data:; "
        "img-src 'self' data: https://maps.google.com https://*.googleapis.com https://*.gstatic.com; "
        "frame-src https://maps.google.com https://www.google.com; "
        "connect-src 'self'; base-uri 'self'; form-action 'self'; "
        "frame-ancestors 'self'; object-src 'none'"
    )
    headers = {
        "Content-Security-Policy": csp,
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "X-Frame-Options": "SAMEORIGIN",
        "Permissions-Policy": "geolocation=(self), camera=(), microphone=()",
        "Cross-Origin-Opener-Policy": "same-origin",
    }
    if secure:
        headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return headers
