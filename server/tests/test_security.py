"""Unit tests for the security primitives (hashing, TOTP, rate limiting, uploads)."""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from security import (  # noqa: E402
    RateLimiter, generate_totp_secret, hash_password, inspect_upload,
    password_strength_ok, totp_code, valid_email, valid_phone, verify_password,
    verify_totp,
)


def test_password_hash_roundtrip():
    h = hash_password("CorrectHorse9")
    assert h != "CorrectHorse9"
    assert verify_password(h, "CorrectHorse9") is True
    assert verify_password(h, "WrongHorse9") is False


def test_password_strength():
    assert password_strength_ok("short")[0] is False
    assert password_strength_ok("onlylettersxx")[0] is False
    assert password_strength_ok("123456789012")[0] is False
    assert password_strength_ok("StrongPass123")[0] is True


def test_totp_roundtrip():
    secret = generate_totp_secret()
    code = totp_code(secret, int(time.time()) // 30)
    assert verify_totp(secret, code) is True
    assert verify_totp(secret, "000000") is False
    assert verify_totp(secret, "not-a-code") is False
    assert verify_totp("", code) is False


def test_rate_limiter():
    rl = RateLimiter()
    for _ in range(3):
        assert rl.allow("k", 3, 60) is True
    assert rl.allow("k", 3, 60) is False
    rl.reset("k")
    assert rl.allow("k", 3, 60) is True


def test_inspect_upload_magic_bytes():
    assert inspect_upload(b"\xff\xd8\xff\xe0" + b"\x00" * 50) == (".jpg", "image/jpeg")
    assert inspect_upload(b"\x89PNG\r\n\x1a\n" + b"\x00" * 50) == (".png", "image/png")
    assert inspect_upload(b"RIFF\x00\x00\x00\x00WEBP" + b"\x00" * 50) == (".webp", "image/webp")
    assert inspect_upload(b"%PDF-1.7 rest") == (".pdf", "application/pdf")
    # Spoofed extension / plain text must be rejected
    assert inspect_upload(b"plain text pretending to be a jpeg") is None
    assert inspect_upload(b"") is None


def test_validators():
    assert valid_email("a@b.co.za") is True
    assert valid_email("not-an-email") is False
    assert valid_phone("073 196 9968") is True
    assert valid_phone("+27731969968") is True
    assert valid_phone("123") is False
