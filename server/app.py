#!/usr/bin/env python3
"""
Matloane and Lucas Construction (Pty) Ltd — production backend.

Pure Python standard library WSGI application (no third-party web framework):
  * Serves the built static site from dist/
  * JSON API for public content, enquiries, authentication (Argon2id + TOTP
    MFA), role-based administration, audit logging and backups
  * SQLite storage (parameterised queries only), hardened security headers,
    CSRF double-submit tokens, rate limiting and magic-byte upload checks

Run:            python3 server/app.py
Configuration:  environment variables (see DEPLOYMENT.md)
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import secrets
import sqlite3
import subprocess
import sys
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from db import connect, init_db, now_iso  # noqa: E402
from security import (  # noqa: E402
    CSRF_COOKIE, MFA_CHALLENGE_TTL, ROLE_PERMISSIONS, SESSION_COOKIE, SESSION_TTL,
    RateLimiter, clean_str, csrf_valid, escape_html, generate_totp_secret,
    hash_password, inspect_upload, parse_cookies, password_strength_ok,
    security_headers, set_cookie, valid_email, valid_phone, verify_password,
    verify_totp,
)

ROOT = Path(__file__).resolve().parent.parent
MAX_JSON_BODY = 1 * 1024 * 1024          # 1 MB
MAX_MULTIPART_BODY = 30 * 1024 * 1024    # 30 MB (enquiry + attachments)
MAX_UPLOAD_BYTES = 5 * 1024 * 1024       # 5 MB per file
MAX_UPLOAD_FILES = 5
ENQUIRY_STATUSES = ("New", "Reviewed", "Quoted", "In Progress", "Completed", "Archived")
ROLES = ("owner", "admin", "manager", "enquiry_staff")

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json",
    ".xml": "application/xml",
    ".txt": "text/plain; charset=utf-8",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".pdf": "application/pdf",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def ip_hash(ip: str) -> str:
    return hashlib.sha256((ip or "").encode()).hexdigest()[:32]


def make_enquiry_id() -> str:
    alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    stamp = ""
    n = int(time.time())
    while n:
        stamp = alphabet[n % 36] + stamp
        n //= 36
    return "ENQ-" + stamp + "-" + "".join(secrets.choice(alphabet) for _ in range(4))


def json_bytes(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def audit(con, actor: str, action: str, detail: str = "", ip: str = "") -> None:
    con.execute(
        "INSERT INTO audit_log(ts,actor,action,detail,ip) VALUES (?,?,?,?,?)",
        (now_iso(), actor, action, detail[:500], ip_hash(ip)),
    )


class ApiError(Exception):
    def __init__(self, status: int, message: str, code: str = "error"):
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code


# ---------------------------------------------------------------------------
# Request context
# ---------------------------------------------------------------------------
class Request:
    def __init__(self, environ, app):
        self.environ = environ
        self.app = app
        self.method = environ.get("REQUEST_METHOD", "GET").upper()
        self.path = environ.get("PATH_INFO", "/") or "/"
        self.query = {k: v[0] for k, v in parse_qs(environ.get("QUERY_STRING", "")).items()}
        # Case-insensitive header storage (keys lowercased)
        self._headers = {}
        for key, value in environ.items():
            if key.startswith("HTTP_"):
                self._headers[key[5:].replace("_", "-").lower()] = value
        if environ.get("CONTENT_TYPE"):
            self._headers["content-type"] = environ["CONTENT_TYPE"]
        self.cookies = parse_cookies({"Cookie": self.header("Cookie")})
        self._body = None
        self._json = None
        self._json_parsed = False
        self.user = None
        self.session = None

    def header(self, name: str) -> str:
        return self._headers.get(name.lower(), "")

    @property
    def ip(self) -> str:
        if self.app.trust_proxy:
            xff = self.header("X-Forwarded-For")
            if xff:
                return xff.split(",")[0].strip()
        return self.environ.get("REMOTE_ADDR", "")

    @property
    def body(self) -> bytes:
        if self._body is None:
            try:
                length = int(self.environ.get("CONTENT_LENGTH") or 0)
            except ValueError:
                length = 0
            length = max(0, min(length, MAX_MULTIPART_BODY))
            self._body = self.environ["wsgi.input"].read(length) if length else b""
        return self._body

    @property
    def json(self):
        if not self._json_parsed:
            self._json_parsed = True
            raw = self.body
            if len(raw) > MAX_JSON_BODY:
                raise ApiError(413, "Request body too large.", "too_large")
            if not raw:
                self._json = {}
            else:
                try:
                    self._json = json.loads(raw.decode("utf-8"))
                except (ValueError, UnicodeDecodeError):
                    raise ApiError(400, "Invalid JSON body.", "bad_json")
                if not isinstance(self._json, dict):
                    raise ApiError(400, "JSON body must be an object.", "bad_json")
        return self._json


# ---------------------------------------------------------------------------
# Application factory
# ---------------------------------------------------------------------------
def create_app(db_path: str, dist_dir: str, upload_dir: str,
               secure_cookies: bool = True, trust_proxy: bool = False):
    limiter = RateLimiter()
    pending_mfa: dict[int, tuple[str, float]] = {}

    # -- auth helpers -------------------------------------------------------
    def create_session(con, user_id: int, ip: str, ua: str) -> str:
        token = secrets.token_urlsafe(32)
        now = int(time.time())
        con.execute(
            "INSERT INTO sessions(token_hash,user_id,created_at,expires_at,ip,user_agent) VALUES (?,?,?,?,?,?)",
            (hash_token(token), user_id, now, now + SESSION_TTL, ip_hash(ip), ua[:200]),
        )
        return token

    def load_session(req: Request):
        token = req.cookies.get(SESSION_COOKIE, "")
        if not token:
            return None
        con = connect(db_path)
        try:
            row = con.execute(
                "SELECT s.*, u.id AS uid, u.username, u.role, u.active, u.must_change_password, u.mfa_enabled "
                "FROM sessions s JOIN users u ON u.id = s.user_id "
                "WHERE s.token_hash = ? AND s.revoked_at IS NULL",
                (hash_token(token),),
            ).fetchone()
            if not row:
                return None
            now = int(time.time())
            if row["expires_at"] < now or now - row["created_at"] > 24 * 3600:
                con.execute("UPDATE sessions SET revoked_at=? WHERE token_hash=?",
                            (now, hash_token(token)))
                con.commit()
                return None
            if not row["active"]:
                return None
            # Sliding idle expiry (capped at 24h absolute)
            new_expiry = min(now + SESSION_TTL, row["created_at"] + 24 * 3600)
            con.execute("UPDATE sessions SET expires_at=? WHERE token_hash=?",
                        (new_expiry, hash_token(token)))
            con.commit()
            return dict(row)
        finally:
            con.close()

    def require_auth(req: Request):
        sess = load_session(req)
        if not sess:
            raise ApiError(401, "Authentication required.", "unauthenticated")
        req.session = sess
        req.user = {
            "id": sess["uid"], "username": sess["username"], "role": sess["role"],
            "must_change_password": bool(sess["must_change_password"]),
            "mfa_enabled": bool(sess["mfa_enabled"]),
        }
        return req.user

    def require_perm(req: Request, perm: str):
        user = require_auth(req)
        if perm not in ROLE_PERMISSIONS.get(user["role"], set()):
            raise ApiError(403, "You do not have permission to perform this action.", "forbidden")
        return user

    def require_csrf(req: Request):
        if req.method in ("POST", "PATCH", "PUT", "DELETE"):
            if not csrf_valid({"X-CSRF-Token": req.header("X-CSRF-Token")}, req.cookies):
                raise ApiError(403, "Invalid or missing CSRF token.", "csrf")

    def session_cookies(token: str):
        csrf = secrets.token_urlsafe(24)
        return [
            set_cookie(SESSION_COOKIE, token, httponly=True, secure=secure_cookies, max_age=SESSION_TTL),
            set_cookie(CSRF_COOKIE, csrf, httponly=False, secure=secure_cookies, max_age=SESSION_TTL),
        ]

    def clear_cookies():
        return [
            set_cookie(SESSION_COOKIE, "", httponly=True, secure=secure_cookies, max_age=0),
            set_cookie(CSRF_COOKIE, "", httponly=False, secure=secure_cookies, max_age=0),
        ]

    def user_payload(user: dict) -> dict:
        return {
            "id": user["id"], "username": user["username"], "role": user["role"],
            "must_change_password": user["must_change_password"],
            "mfa_enabled": user["mfa_enabled"],
            "permissions": sorted(ROLE_PERMISSIONS.get(user["role"], set())),
        }

    # -- serialisers --------------------------------------------------------
    def service_row(r) -> dict:
        return {
            "id": r["id"], "slug": r["slug"], "name": r["name"], "short": r["short"],
            "description": r["description"], "meta": r["meta"], "keywords": r["keywords"],
            "benefits": json.loads(r["benefits_json"] or "[]"),
            "applications": json.loads(r["applications_json"] or "[]"),
            "image": r["image"], "alt": r["alt"], "enabled": bool(r["enabled"]),
            "sort_order": r["sort_order"], "updated_at": r["updated_at"],
        }

    def faq_row(r) -> dict:
        return {"id": r["id"], "question": r["question"], "answer": r["answer"],
                "enabled": bool(r["enabled"]), "sort_order": r["sort_order"],
                "updated_at": r["updated_at"]}

    def project_row(r) -> dict:
        return {
            "id": r["id"], "title": r["title"], "slug": r["slug"], "category": r["category"],
            "description": r["description"], "status": r["status"], "location": r["location"],
            "image": r["image"], "gallery": json.loads(r["gallery_json"] or "[]"),
            "illustrative": bool(r["illustrative"]), "enabled": bool(r["enabled"]),
            "sort_order": r["sort_order"], "updated_at": r["updated_at"],
        }

    def enquiry_row(con, r) -> dict:
        atts = con.execute(
            "SELECT id, original_name, mime, size FROM attachments WHERE enquiry_id=? ORDER BY created_at",
            (r["id"],),
        ).fetchall()
        return {
            "id": r["id"], "type": r["type"], "status": r["status"],
            "name": r["name"], "phone": r["phone"], "email": r["email"],
            "project_type": r["project_type"], "location": r["location"],
            "budget": r["budget"], "contact_method": r["contact_method"],
            "consultation_date": r["consultation_date"], "description": r["description"],
            "notes": r["notes"], "created_at": r["created_at"], "updated_at": r["updated_at"],
            "attachments": [{"id": a["id"], "name": a["original_name"], "mime": a["mime"], "size": a["size"]} for a in atts],
        }

    def settings_dict(con) -> dict:
        rows = con.execute("SELECT key, value FROM settings").fetchall()
        return {r["key"]: r["value"] for r in rows}

    # -- public handlers ----------------------------------------------------
    def h_health(req):
        return 200, {"status": "ok", "time": now_iso()}

    def h_public_settings(req):
        con = connect(db_path)
        try:
            s = settings_dict(con)
        finally:
            con.close()
        wa_confirmed = s.get("whatsapp_confirmed") == "true"
        return 200, {
            "company_name": s.get("company_name", ""),
            "phone_display": s.get("phone_display", ""),
            "phone_intl": s.get("phone_intl", ""),
            "whatsapp_number": s.get("whatsapp_number", "") if wa_confirmed else None,
            "whatsapp_confirmed": wa_confirmed,
            "address": s.get("address", ""),
            "hours": s.get("hours", ""),
            "hours_note": s.get("hours_note", ""),
            "hero_headline": s.get("hero_headline", ""),
            "hero_subtext": s.get("hero_subtext", ""),
            "seo_title": s.get("seo_title", ""),
            "seo_description": s.get("seo_description", ""),
            "base_url": s.get("base_url", ""),
        }

    def h_services(req):
        con = connect(db_path)
        try:
            rows = con.execute(
                "SELECT * FROM services WHERE enabled=1 ORDER BY sort_order, name").fetchall()
        finally:
            con.close()
        return 200, {"items": [service_row(r) for r in rows]}

    def h_service_one(req, slug):
        con = connect(db_path)
        try:
            r = con.execute("SELECT * FROM services WHERE slug=? AND enabled=1", (slug,)).fetchone()
        finally:
            con.close()
        if not r:
            raise ApiError(404, "Service not found.", "not_found")
        return 200, service_row(r)

    def h_faqs(req):
        con = connect(db_path)
        try:
            rows = con.execute("SELECT * FROM faqs WHERE enabled=1 ORDER BY sort_order, id").fetchall()
        finally:
            con.close()
        return 200, {"items": [faq_row(r) for r in rows]}

    def h_projects(req):
        con = connect(db_path)
        try:
            rows = con.execute("SELECT * FROM projects WHERE enabled=1 ORDER BY sort_order, id").fetchall()
        finally:
            con.close()
        return 200, {"items": [project_row(r) for r in rows]}

    # -- enquiry submission (public) ---------------------------------------
    def parse_multipart(req: Request):
        from email.parser import BytesParser
        from email.policy import default
        ct = req.environ.get("CONTENT_TYPE", "")
        msg = BytesParser(policy=default).parsebytes(
            ("Content-Type: %s\r\nMIME-Version: 1.0\r\n\r\n" % ct).encode() + req.body
        )
        fields, files = {}, []
        if msg.is_multipart():
            for part in msg.iter_parts():
                name = part.get_param("name", header="content-disposition")
                if not name:
                    continue
                data = part.get_payload(decode=True) or b""
                filename = part.get_filename()
                if filename:
                    files.append({"field": name, "filename": filename, "data": data})
                else:
                    fields[name] = data.decode("utf-8", "replace")
        return fields, files

    def h_create_enquiry(req):
        if not limiter.allow("enquiry:" + req.ip, 5, 3600):
            raise ApiError(429, "Too many submissions. Please try again later.", "rate_limited")
        ctype = req.environ.get("CONTENT_TYPE", "")
        if "multipart/form-data" in ctype:
            fields, files = parse_multipart(req)
        else:
            fields, files = req.json, []
        # Honeypot: silently accept and discard
        if clean_str(fields.get("company_website")):
            return 201, {"id": "ENQ-RECEIVED", "status": "New",
                         "message": "Thank you. Your enquiry has been received."}
        name = clean_str(fields.get("name"), 120)
        phone = clean_str(fields.get("phone"), 40)
        email = clean_str(fields.get("email"), 254)
        description = clean_str(fields.get("description") or fields.get("message"), 4000)
        if len(name) < 2:
            raise ApiError(400, "Please enter your name.", "validation")
        if not valid_phone(phone):
            raise ApiError(400, "Please enter a valid phone number.", "validation")
        if email and not valid_email(email):
            raise ApiError(400, "Please enter a valid email address.", "validation")
        if len(description) < 10:
            raise ApiError(400, "Please describe your project (at least 10 characters).", "validation")
        if len(files) > MAX_UPLOAD_FILES:
            raise ApiError(400, "A maximum of %d files may be attached." % MAX_UPLOAD_FILES, "validation")
        for f in files:
            if len(f["data"]) > MAX_UPLOAD_BYTES:
                raise ApiError(400, "Each file must be 5 MB or smaller.", "validation")
            if not inspect_upload(f["data"]):
                raise ApiError(400, "Only JPG, PNG, WebP or PDF files may be attached.", "validation")

        etype = clean_str(fields.get("type") or fields.get("project_type"), 80) or "General enquiry"
        con = connect(db_path)
        try:
            # Duplicate guard: identical phone + description within 60 seconds
            dup = con.execute(
                "SELECT id FROM enquiries WHERE phone=? AND description=? AND created_at >= datetime('now','-60 seconds')",
                (phone, description),
            ).fetchone()
            if dup:
                return 201, {"id": dup["id"], "status": "New", "duplicate": True,
                             "message": "This enquiry looks like a duplicate of one just sent."}
            eid = make_enquiry_id()
            ts = now_iso()
            con.execute(
                "INSERT INTO enquiries(id,type,status,name,phone,email,project_type,location,budget,"
                "contact_method,consultation_date,description,attachments_json,notes,ip_hash,created_at,updated_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (eid, etype, "New", name, phone, email,
                 clean_str(fields.get("project_type") or fields.get("type"), 80),
                 clean_str(fields.get("location"), 200),
                 clean_str(fields.get("budget"), 80),
                 clean_str(fields.get("contact_method") or fields.get("contactMethod"), 40),
                 clean_str(fields.get("consultation_date") or fields.get("consultationDate"), 20),
                 description, "[]", "", ip_hash(req.ip), ts, ts),
            )
            os.makedirs(upload_dir, exist_ok=True)
            for f in files:
                ext, mime = inspect_upload(f["data"])
                stored = secrets.token_hex(16) + ext
                with open(os.path.join(upload_dir, stored), "wb") as fh:
                    fh.write(f["data"])
                con.execute(
                    "INSERT INTO attachments(id,enquiry_id,original_name,stored_name,mime,size,created_at) "
                    "VALUES (?,?,?,?,?,?,?)",
                    (secrets.token_hex(8), eid, clean_str(f["filename"], 200), stored, mime,
                     len(f["data"]), ts),
                )
            audit(con, "public", "Enquiry submitted", "%s (%s)" % (eid, etype), req.ip)
            con.commit()
        finally:
            con.close()
        return 201, {"id": eid, "status": "New",
                     "message": "Thank you. Your enquiry has been received."}

    # -- auth handlers ------------------------------------------------------
    def h_login(req):
        if not limiter.allow("login:" + req.ip, 20, 900):
            raise ApiError(429, "Too many login attempts. Please try again later.", "rate_limited")
        data = req.json
        username = clean_str(data.get("username"), 80)
        password = str(data.get("password") or "")
        if not username or not password:
            raise ApiError(400, "Username and password are required.", "validation")
        if not limiter.allow("login:%s:%s" % (username.lower(), req.ip), 5, 900):
            raise ApiError(429, "Too many failed login attempts. Please try again later.", "rate_limited")
        con = connect(db_path)
        try:
            user = con.execute(
                "SELECT * FROM users WHERE username=? COLLATE NOCASE", (username,)).fetchone()
            if not user or not user["active"] or not verify_password(user["password_hash"], password):
                audit(con, username or "unknown", "Failed login", "", req.ip)
                con.commit()
                raise ApiError(401, "Invalid username or password.", "invalid_credentials")
            limiter.reset("login:%s:%s" % (username.lower(), req.ip))
            con.execute("UPDATE users SET last_login_at=? WHERE id=?", (now_iso(), user["id"]))
            if user["mfa_enabled"] and user["mfa_secret"]:
                token = secrets.token_urlsafe(24)
                con.execute(
                    "INSERT INTO mfa_challenges(token_hash,user_id,expires_at) VALUES (?,?,?)",
                    (hash_token(token), user["id"], int(time.time()) + MFA_CHALLENGE_TTL),
                )
                audit(con, username, "Login (MFA required)", "", req.ip)
                con.commit()
                return 200, {"mfa_required": True, "challenge": token}
            token = create_session(con, user["id"], req.ip, req.header("User-Agent"))
            audit(con, username, "Login", "", req.ip)
            con.commit()
            payload = user_payload({
                "id": user["id"], "username": user["username"], "role": user["role"],
                "must_change_password": bool(user["must_change_password"]), "mfa_enabled": bool(user["mfa_enabled"]),
            })
            return 200, payload, session_cookies(token)
        finally:
            con.close()

    def h_mfa_verify(req):
        data = req.json
        challenge = str(data.get("challenge") or "")
        code = str(data.get("code") or "")
        if not challenge or not code:
            raise ApiError(400, "Challenge and code are required.", "validation")
        if not limiter.allow("mfa:" + challenge, 10, 900):
            raise ApiError(429, "Too many attempts. Please sign in again.", "rate_limited")
        con = connect(db_path)
        try:
            ch = con.execute(
                "SELECT * FROM mfa_challenges WHERE token_hash=?", (hash_token(challenge),)).fetchone()
            if not ch or ch["expires_at"] < int(time.time()):
                raise ApiError(401, "This sign-in session has expired. Please sign in again.", "expired")
            user = con.execute("SELECT * FROM users WHERE id=?", (ch["user_id"],)).fetchone()
            if not user or not verify_totp(user["mfa_secret"] or "", code):
                raise ApiError(401, "Incorrect verification code.", "invalid_code")
            con.execute("DELETE FROM mfa_challenges WHERE token_hash=?", (hash_token(challenge),))
            token = create_session(con, user["id"], req.ip, req.header("User-Agent"))
            audit(con, user["username"], "Login (MFA verified)", "", req.ip)
            con.commit()
            return 200, user_payload({
                "id": user["id"], "username": user["username"], "role": user["role"],
                "must_change_password": bool(user["must_change_password"]), "mfa_enabled": True,
            }), session_cookies(token)
        finally:
            con.close()

    def h_logout(req):
        require_auth(req)
        token = req.cookies.get(SESSION_COOKIE, "")
        con = connect(db_path)
        try:
            con.execute("UPDATE sessions SET revoked_at=? WHERE token_hash=?",
                        (int(time.time()), hash_token(token)))
            audit(con, req.user["username"], "Logout", "", req.ip)
            con.commit()
        finally:
            con.close()
        return 200, {"ok": True}, clear_cookies()

    def h_me(req):
        return 200, user_payload(require_auth(req))

    def h_change_password(req):
        user = require_auth(req)
        require_csrf(req)
        data = req.json
        current = str(data.get("current_password") or "")
        new = str(data.get("new_password") or "")
        ok, msg = password_strength_ok(new)
        if not ok:
            raise ApiError(400, msg, "validation")
        con = connect(db_path)
        try:
            row = con.execute("SELECT password_hash FROM users WHERE id=?", (user["id"],)).fetchone()
            if not verify_password(row["password_hash"], current):
                raise ApiError(401, "Current password is incorrect.", "invalid_credentials")
            con.execute("UPDATE users SET password_hash=?, must_change_password=0 WHERE id=?",
                        (hash_password(new), user["id"]))
            audit(con, user["username"], "Password changed", "", req.ip)
            con.commit()
        finally:
            con.close()
        return 200, {"ok": True}

    def h_mfa_setup(req):
        user = require_auth(req)
        require_csrf(req)
        secret = generate_totp_secret()
        pending_mfa[user["id"]] = (secret, time.time() + 600)
        uri = ("otpauth://totp/MatloaneLucas:%s?secret=%s&issuer=Matloane%%20and%%20Lucas%%20Construction"
               % (user["username"], secret))
        return 200, {"secret": secret, "otpauth_uri": uri}

    def h_mfa_confirm(req):
        user = require_auth(req)
        require_csrf(req)
        code = str(req.json.get("code") or "")
        pending = pending_mfa.get(user["id"])
        if not pending or pending[1] < time.time():
            raise ApiError(400, "Setup session expired. Please start again.", "expired")
        if not verify_totp(pending[0], code):
            raise ApiError(401, "Incorrect verification code.", "invalid_code")
        con = connect(db_path)
        try:
            con.execute("UPDATE users SET mfa_secret=?, mfa_enabled=1 WHERE id=?", (pending[0], user["id"]))
            audit(con, user["username"], "MFA enabled", "", req.ip)
            con.commit()
        finally:
            con.close()
        pending_mfa.pop(user["id"], None)
        return 200, {"ok": True}

    def h_mfa_disable(req):
        user = require_auth(req)
        require_csrf(req)
        password = str(req.json.get("password") or "")
        con = connect(db_path)
        try:
            row = con.execute("SELECT password_hash FROM users WHERE id=?", (user["id"],)).fetchone()
            if not verify_password(row["password_hash"], password):
                raise ApiError(401, "Password is incorrect.", "invalid_credentials")
            con.execute("UPDATE users SET mfa_secret=NULL, mfa_enabled=0 WHERE id=?", (user["id"],))
            audit(con, user["username"], "MFA disabled", "", req.ip)
            con.commit()
        finally:
            con.close()
        return 200, {"ok": True}

    # -- admin: enquiries ---------------------------------------------------
    def h_admin_enquiries(req):
        require_perm(req, "enquiries:read")
        page = max(1, int(req.query.get("page", "1") or 1))
        per_page = min(100, max(1, int(req.query.get("per_page", "50") or 50)))
        status = clean_str(req.query.get("status"), 40)
        etype = clean_str(req.query.get("type"), 80)
        q = clean_str(req.query.get("q"), 120)
        where, params = [], []
        if status:
            where.append("status=?"); params.append(status)
        if etype:
            where.append("type=?"); params.append(etype)
        if q:
            where.append("(name LIKE ? OR phone LIKE ? OR email LIKE ? OR description LIKE ? OR id LIKE ?)")
            params += ["%" + q + "%"] * 5
        clause = ("WHERE " + " AND ".join(where)) if where else ""
        con = connect(db_path)
        try:
            total = con.execute("SELECT COUNT(*) FROM enquiries " + clause, params).fetchone()[0]
            rows = con.execute(
                "SELECT * FROM enquiries " + clause + " ORDER BY created_at DESC LIMIT ? OFFSET ?",
                params + [per_page, (page - 1) * per_page],
            ).fetchall()
            items = [enquiry_row(con, r) for r in rows]
        finally:
            con.close()
        return 200, {"items": items, "total": total, "page": page, "per_page": per_page}

    def h_admin_enquiry_one(req, eid):
        require_perm(req, "enquiries:read")
        con = connect(db_path)
        try:
            r = con.execute("SELECT * FROM enquiries WHERE id=?", (eid,)).fetchone()
            if not r:
                raise ApiError(404, "Enquiry not found.", "not_found")
            return 200, enquiry_row(con, r)
        finally:
            con.close()

    def h_admin_enquiry_patch(req, eid):
        user = require_perm(req, "enquiries:write")
        require_csrf(req)
        data = req.json
        con = connect(db_path)
        try:
            r = con.execute("SELECT * FROM enquiries WHERE id=?", (eid,)).fetchone()
            if not r:
                raise ApiError(404, "Enquiry not found.", "not_found")
            sets, params = [], []
            if "status" in data:
                if data["status"] not in ENQUIRY_STATUSES:
                    raise ApiError(400, "Invalid status.", "validation")
                sets.append("status=?"); params.append(data["status"])
            if "notes" in data:
                sets.append("notes=?"); params.append(clean_str(data["notes"], 4000))
            if not sets:
                raise ApiError(400, "Nothing to update.", "validation")
            sets.append("updated_at=?"); params.append(now_iso())
            params.append(eid)
            con.execute("UPDATE enquiries SET " + ", ".join(sets) + " WHERE id=?", params)
            audit(con, user["username"], "Enquiry updated", "%s -> %s" % (eid, data.get("status", "notes")), req.ip)
            con.commit()
            r = con.execute("SELECT * FROM enquiries WHERE id=?", (eid,)).fetchone()
            return 200, enquiry_row(con, r)
        finally:
            con.close()

    def h_admin_enquiry_delete(req, eid):
        user = require_perm(req, "enquiries:delete")
        require_csrf(req)
        con = connect(db_path)
        try:
            r = con.execute("SELECT id FROM enquiries WHERE id=?", (eid,)).fetchone()
            if not r:
                raise ApiError(404, "Enquiry not found.", "not_found")
            atts = con.execute("SELECT stored_name FROM attachments WHERE enquiry_id=?", (eid,)).fetchall()
            for a in atts:
                try:
                    os.remove(os.path.join(upload_dir, a["stored_name"]))
                except OSError:
                    pass
            con.execute("DELETE FROM enquiries WHERE id=?", (eid,))
            audit(con, user["username"], "Enquiry deleted", eid, req.ip)
            con.commit()
        finally:
            con.close()
        return 200, {"ok": True}

    def h_admin_attachment(req, eid, aid):
        require_perm(req, "enquiries:read")
        con = connect(db_path)
        try:
            a = con.execute(
                "SELECT * FROM attachments WHERE id=? AND enquiry_id=?", (aid, eid)).fetchone()
        finally:
            con.close()
        if not a or not re.fullmatch(r"[a-f0-9]+\.(jpg|png|webp|pdf)", a["stored_name"]):
            raise ApiError(404, "Attachment not found.", "not_found")
        path = os.path.join(upload_dir, a["stored_name"])
        if not os.path.isfile(path):
            raise ApiError(404, "Attachment file missing.", "not_found")
        with open(path, "rb") as fh:
            data = fh.read()
        safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", a["original_name"] or "attachment")
        return 200, data, {
            "Content-Type": a["mime"],
            "Content-Disposition": 'attachment; filename="%s"' % safe_name,
            "Content-Length": str(len(data)),
        }

    # -- admin: content CRUD -------------------------------------------------
    def content_handlers(table, row_fn, fields, name):
        def list_h(req):
            require_perm(req, "content:read")
            con = connect(db_path)
            try:
                rows = con.execute("SELECT * FROM %s ORDER BY sort_order, id" % table).fetchall()
            finally:
                con.close()
            return 200, {"items": [row_fn(r) for r in rows]}

        def create_h(req):
            user = require_perm(req, "content:write")
            require_csrf(req)
            data = req.json
            cols, vals = [], []
            for f in fields:
                if f in data:
                    cols.append(f); vals.append(data[f])
            if not cols:
                raise ApiError(400, "Nothing to save.", "validation")
            cols.append("updated_at"); vals.append(now_iso())
            con = connect(db_path)
            try:
                cur = con.execute(
                    "INSERT INTO %s (%s) VALUES (%s)" % (table, ",".join(cols), ",".join("?" * len(cols))),
                    vals,
                )
                audit(con, user["username"], "%s created" % name, str(cur.lastrowid), req.ip)
                con.commit()
                r = con.execute("SELECT * FROM %s WHERE id=?" % table, (cur.lastrowid,)).fetchone()
                return 201, row_fn(r)
            finally:
                con.close()

        def patch_h(req, rid):
            user = require_perm(req, "content:write")
            require_csrf(req)
            data = req.json
            sets, params = [], []
            for f in fields:
                if f in data:
                    sets.append("%s=?" % f); params.append(data[f])
            if not sets:
                raise ApiError(400, "Nothing to update.", "validation")
            sets.append("updated_at=?"); params.append(now_iso()); params.append(rid)
            con = connect(db_path)
            try:
                r = con.execute("SELECT * FROM %s WHERE id=?" % table, (rid,)).fetchone()
                if not r:
                    raise ApiError(404, "%s not found." % name, "not_found")
                con.execute("UPDATE %s SET %s WHERE id=?" % (table, ", ".join(sets)), params)
                audit(con, user["username"], "%s updated" % name, str(rid), req.ip)
                con.commit()
                r = con.execute("SELECT * FROM %s WHERE id=?" % table, (rid,)).fetchone()
                return 200, row_fn(r)
            finally:
                con.close()

        def delete_h(req, rid):
            user = require_perm(req, "content:write")
            require_csrf(req)
            con = connect(db_path)
            try:
                r = con.execute("SELECT * FROM %s WHERE id=?" % table, (rid,)).fetchone()
                if not r:
                    raise ApiError(404, "%s not found." % name, "not_found")
                con.execute("DELETE FROM %s WHERE id=?" % table, (rid,))
                audit(con, user["username"], "%s deleted" % name, str(rid), req.ip)
                con.commit()
            finally:
                con.close()
            return 200, {"ok": True}

        return list_h, create_h, patch_h, delete_h

    svc_list, svc_create, svc_patch, svc_delete = content_handlers(
        "services", service_row,
        ["slug", "name", "short", "description", "meta", "keywords", "benefits_json",
         "applications_json", "image", "alt", "enabled", "sort_order"], "Service")
    faq_list, faq_create, faq_patch, faq_delete = content_handlers(
        "faqs", faq_row, ["question", "answer", "enabled", "sort_order"], "FAQ")
    proj_list, proj_create, proj_patch, proj_delete = content_handlers(
        "projects", project_row,
        ["title", "slug", "category", "description", "status", "location", "image",
         "gallery_json", "illustrative", "enabled", "sort_order"], "Project")

    # -- admin: settings -----------------------------------------------------
    SETTINGS_KEYS = {
        "company_name", "phone_display", "phone_intl", "whatsapp_number", "whatsapp_confirmed",
        "address", "hours", "hours_note", "hero_headline", "hero_subtext",
        "seo_title", "seo_description", "base_url",
    }

    def h_admin_settings_get(req):
        require_perm(req, "settings:read")
        con = connect(db_path)
        try:
            return 200, settings_dict(con)
        finally:
            con.close()

    def h_admin_settings_patch(req):
        user = require_perm(req, "settings:write")
        require_csrf(req)
        data = req.json
        con = connect(db_path)
        try:
            changed = []
            for k, v in data.items():
                if k not in SETTINGS_KEYS:
                    continue
                if k == "whatsapp_confirmed":
                    v = "true" if v in (True, "true", "1", 1) else "false"
                else:
                    v = clean_str(v, 1000)
                con.execute(
                    "INSERT INTO settings(key,value,updated_at) VALUES (?,?,?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                    (k, v, now_iso()),
                )
                changed.append(k)
            if not changed:
                raise ApiError(400, "No recognised settings to update.", "validation")
            audit(con, user["username"], "Settings updated", ", ".join(changed), req.ip)
            con.commit()
            return 200, settings_dict(con)
        finally:
            con.close()

    # -- admin: users (owner only) -------------------------------------------
    def h_admin_users_get(req):
        require_perm(req, "users:read")
        con = connect(db_path)
        try:
            rows = con.execute(
                "SELECT id, username, role, active, must_change_password, mfa_enabled, created_at, last_login_at "
                "FROM users ORDER BY id").fetchall()
        finally:
            con.close()
        return 200, {"items": [dict(r) for r in rows]}

    def h_admin_users_create(req):
        user = require_perm(req, "users:write")
        require_csrf(req)
        data = req.json
        username = clean_str(data.get("username"), 80)
        password = str(data.get("password") or "")
        role = clean_str(data.get("role"), 30)
        if not re.fullmatch(r"[A-Za-z0-9._-]{3,80}", username or ""):
            raise ApiError(400, "Username must be 3-80 characters (letters, numbers, . _ -).", "validation")
        if role not in ROLES:
            raise ApiError(400, "Invalid role.", "validation")
        ok, msg = password_strength_ok(password)
        if not ok:
            raise ApiError(400, msg, "validation")
        con = connect(db_path)
        try:
            existing = con.execute("SELECT id FROM users WHERE username=? COLLATE NOCASE", (username,)).fetchone()
            if existing:
                raise ApiError(409, "That username is already in use.", "conflict")
            cur = con.execute(
                "INSERT INTO users(username,password_hash,role,active,must_change_password,created_at) "
                "VALUES (?,?,?,1,1,?)",
                (username, hash_password(password), role, now_iso()),
            )
            audit(con, user["username"], "User created", "%s (%s)" % (username, role), req.ip)
            con.commit()
            r = con.execute(
                "SELECT id, username, role, active, must_change_password, mfa_enabled, created_at, last_login_at "
                "FROM users WHERE id=?", (cur.lastrowid,)).fetchone()
            return 201, dict(r)
        finally:
            con.close()

    def h_admin_users_patch(req, uid):
        user = require_perm(req, "users:write")
        require_csrf(req)
        data = req.json
        con = connect(db_path)
        try:
            r = con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
            if not r:
                raise ApiError(404, "User not found.", "not_found")
            if uid == user["id"] and data.get("active") in (0, False, "0"):
                raise ApiError(400, "You cannot deactivate your own account.", "validation")
            if uid == user["id"] and "role" in data and data["role"] != "owner":
                raise ApiError(400, "You cannot change your own role.", "validation")
            sets, params = [], []
            if "role" in data:
                if data["role"] not in ROLES:
                    raise ApiError(400, "Invalid role.", "validation")
                sets.append("role=?"); params.append(data["role"])
            if "active" in data:
                sets.append("active=?"); params.append(1 if data["active"] in (1, True, "1") else 0)
            if "must_change_password" in data:
                sets.append("must_change_password=?"); params.append(1 if data["must_change_password"] else 0)
            if "password" in data and data["password"]:
                ok, msg = password_strength_ok(str(data["password"]))
                if not ok:
                    raise ApiError(400, msg, "validation")
                sets.append("password_hash=?"); params.append(hash_password(str(data["password"])))
                sets.append("must_change_password=?"); params.append(1)
            if not sets:
                raise ApiError(400, "Nothing to update.", "validation")
            params.append(uid)
            con.execute("UPDATE users SET " + ", ".join(sets) + " WHERE id=?", params)
            audit(con, user["username"], "User updated", "%s (id %s)" % (r["username"], uid), req.ip)
            con.commit()
            r = con.execute(
                "SELECT id, username, role, active, must_change_password, mfa_enabled, created_at, last_login_at "
                "FROM users WHERE id=?", (uid,)).fetchone()
            return 200, dict(r)
        finally:
            con.close()

    def h_admin_users_delete(req, uid):
        user = require_perm(req, "users:write")
        require_csrf(req)
        con = connect(db_path)
        try:
            r = con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
            if not r:
                raise ApiError(404, "User not found.", "not_found")
            if uid == user["id"]:
                raise ApiError(400, "You cannot delete your own account.", "validation")
            if r["role"] == "owner":
                others = con.execute(
                    "SELECT COUNT(*) FROM users WHERE role='owner' AND id != ?", (uid,)).fetchone()[0]
                if others == 0:
                    raise ApiError(400, "At least one owner account must remain.", "validation")
            con.execute("DELETE FROM users WHERE id=?", (uid,))
            audit(con, user["username"], "User deleted", r["username"], req.ip)
            con.commit()
        finally:
            con.close()
        return 200, {"ok": True}

    # -- admin: audit, backup, rebuild ---------------------------------------
    def h_admin_audit(req):
        require_perm(req, "audit:read")
        page = max(1, int(req.query.get("page", "1") or 1))
        per_page = min(200, max(1, int(req.query.get("per_page", "100") or 100)))
        con = connect(db_path)
        try:
            total = con.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
            rows = con.execute(
                "SELECT id, ts, actor, action, detail, ip FROM audit_log ORDER BY id DESC LIMIT ? OFFSET ?",
                (per_page, (page - 1) * per_page),
            ).fetchall()
        finally:
            con.close()
        return 200, {"items": [dict(r) for r in rows], "total": total, "page": page, "per_page": per_page}

    def h_admin_backup(req):
        user = require_perm(req, "backup:write")
        require_csrf(req)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            # Consistent DB snapshot via the SQLite backup API
            src = connect(db_path)
            mem = sqlite3.connect(":memory:")
            try:
                src.backup(mem)
                db_bytes = io.BytesIO()
                for line in mem.iterdump():
                    db_bytes.write((line + "\n").encode("utf-8"))
                zf.writestr("mlc-database.sql", db_bytes.getvalue())
            finally:
                mem.close()
                src.close()
            zf.writestr("manifest.txt",
                        "Matloane and Lucas Construction backup\nCreated: %s\nBy: %s\n"
                        % (now_iso(), user["username"]))
            if os.path.isdir(upload_dir):
                for name in os.listdir(upload_dir):
                    path = os.path.join(upload_dir, name)
                    if os.path.isfile(path) and re.fullmatch(r"[a-f0-9]+\.(jpg|png|webp|pdf)", name):
                        zf.write(path, "uploads/" + name)
        con = connect(db_path)
        try:
            audit(con, user["username"], "Backup downloaded", "", req.ip)
            con.commit()
        finally:
            con.close()
        data = buf.getvalue()
        return 200, data, {
            "Content-Type": "application/zip",
            "Content-Disposition": 'attachment; filename="mlc-backup-%s.zip"' % datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S"),
            "Content-Length": str(len(data)),
        }

    def h_admin_rebuild(req):
        user = require_perm(req, "content:write")
        require_csrf(req)
        build_script = ROOT / "build.py"
        if not build_script.is_file():
            raise ApiError(503, "Site builder not available on this server.", "unavailable")
        proc = subprocess.run(
            [sys.executable, str(build_script)], cwd=str(ROOT),
            capture_output=True, text=True, timeout=120,
        )
        con = connect(db_path)
        try:
            audit(con, user["username"], "Site rebuilt",
                  "exit %s" % proc.returncode, req.ip)
            con.commit()
        finally:
            con.close()
        if proc.returncode != 0:
            raise ApiError(500, "Site rebuild failed. Please check the server logs.", "rebuild_failed")
        return 200, {"ok": True, "message": "Website rebuilt successfully."}


    def h_admin_upload(req):
        """Upload a project photograph. Stored under data/project-images/ and
        copied into the built site (assets/images/projects/) on rebuild."""
        user = require_perm(req, "content:write")
        require_csrf(req)
        fields, files = parse_multipart(req)
        if not files:
            raise ApiError(400, "No file was provided.", "validation")
        f = files[0]
        if len(f["data"]) > MAX_UPLOAD_BYTES:
            raise ApiError(400, "File must be 5 MB or smaller.", "validation")
        info = inspect_upload(f["data"])
        if not info or info[1] == "application/pdf":
            raise ApiError(400, "Only JPG, PNG or WebP images may be uploaded.", "validation")
        ext, mime = info
        proj_dir = Path(db_path).resolve().parent / "project-images"
        proj_dir.mkdir(parents=True, exist_ok=True)
        stored = secrets.token_hex(16) + ext
        with open(proj_dir / stored, "wb") as fh:
            fh.write(f["data"])
        con = connect(db_path)
        try:
            audit(con, user["username"], "Project image uploaded", stored, req.ip)
            con.commit()
        finally:
            con.close()
        return 201, {"path": "projects/" + stored, "mime": mime, "size": len(f["data"])}

    # -- routing ---------------------------------------------------------------
    ROUTES = [
        ("GET", r"^/api/health$", h_health),
        ("GET", r"^/api/settings/public$", h_public_settings),
        ("GET", r"^/api/services$", h_services),
        ("GET", r"^/api/services/([a-z0-9-]+)$", h_service_one),
        ("GET", r"^/api/faqs$", h_faqs),
        ("GET", r"^/api/projects$", h_projects),
        ("POST", r"^/api/enquiries$", h_create_enquiry),
        ("POST", r"^/api/auth/login$", h_login),
        ("POST", r"^/api/auth/mfa/verify$", h_mfa_verify),
        ("POST", r"^/api/auth/logout$", h_logout),
        ("GET", r"^/api/auth/me$", h_me),
        ("POST", r"^/api/auth/change-password$", h_change_password),
        ("POST", r"^/api/auth/mfa/setup$", h_mfa_setup),
        ("POST", r"^/api/auth/mfa/confirm$", h_mfa_confirm),
        ("POST", r"^/api/auth/mfa/disable$", h_mfa_disable),
        ("GET", r"^/api/admin/enquiries$", h_admin_enquiries),
        ("GET", r"^/api/admin/enquiries/([A-Z0-9-]+)$", h_admin_enquiry_one),
        ("PATCH", r"^/api/admin/enquiries/([A-Z0-9-]+)$", h_admin_enquiry_patch),
        ("DELETE", r"^/api/admin/enquiries/([A-Z0-9-]+)$", h_admin_enquiry_delete),
        ("GET", r"^/api/admin/enquiries/([A-Z0-9-]+)/attachments/([a-f0-9]+)$", h_admin_attachment),
        ("GET", r"^/api/admin/services$", svc_list),
        ("POST", r"^/api/admin/services$", svc_create),
        ("PATCH", r"^/api/admin/services/(\d+)$", svc_patch),
        ("DELETE", r"^/api/admin/services/(\d+)$", svc_delete),
        ("GET", r"^/api/admin/faqs$", faq_list),
        ("POST", r"^/api/admin/faqs$", faq_create),
        ("PATCH", r"^/api/admin/faqs/(\d+)$", faq_patch),
        ("DELETE", r"^/api/admin/faqs/(\d+)$", faq_delete),
        ("GET", r"^/api/admin/projects$", proj_list),
        ("POST", r"^/api/admin/projects$", proj_create),
        ("PATCH", r"^/api/admin/projects/(\d+)$", proj_patch),
        ("DELETE", r"^/api/admin/projects/(\d+)$", proj_delete),
        ("GET", r"^/api/admin/settings$", h_admin_settings_get),
        ("PATCH", r"^/api/admin/settings$", h_admin_settings_patch),
        ("GET", r"^/api/admin/users$", h_admin_users_get),
        ("POST", r"^/api/admin/users$", h_admin_users_create),
        ("PATCH", r"^/api/admin/users/(\d+)$", h_admin_users_patch),
        ("DELETE", r"^/api/admin/users/(\d+)$", h_admin_users_delete),
        ("GET", r"^/api/admin/audit$", h_admin_audit),
        ("GET", r"^/api/admin/backup$", h_admin_backup),
        ("POST", r"^/api/admin/rebuild$", h_admin_rebuild),
        ("POST", r"^/api/admin/uploads$", h_admin_upload),
    ]
    COMPILED = [(m, re.compile(p), h) for m, p, h in ROUTES]

    def dispatch_api(req: Request):
        for method, pattern, handler in COMPILED:
            if method != req.method:
                continue
            m = pattern.match(req.path)
            if m:
                result = handler(req, *m.groups())
                if len(result) == 2:
                    status, payload = result
                    return status, json_bytes(payload), [("Content-Type", "application/json; charset=utf-8")]
                status, payload, extra = result
                if isinstance(payload, dict):
                    headers = [("Content-Type", "application/json; charset=utf-8")]
                    headers += [("Set-Cookie", c) for c in extra]
                    return status, json_bytes(payload), headers
                return status, payload, list(extra.items())
        # Path matched a known API prefix but no route -> 404; wrong method -> 405
        for method, pattern, handler in COMPILED:
            if pattern.match(req.path):
                raise ApiError(405, "Method not allowed.", "method_not_allowed")
        raise ApiError(404, "Not found.", "not_found")

    # -- static files -----------------------------------------------------------
    dist_root = Path(dist_dir).resolve()

    def serve_static(req: Request):
        rel = unquote(req.path).lstrip("/")
        if rel == "" or rel.endswith("/"):
            rel += "index.html"
        target = (dist_root / rel).resolve()
        if dist_root not in target.parents and target != dist_root:
            raise ApiError(404, "Not found.", "not_found")
        if not target.is_file() or target.name.startswith("."):
            raise ApiError(404, "Not found.", "not_found")
        ext = target.suffix.lower()
        ctype = CONTENT_TYPES.get(ext, "application/octet-stream")
        data = target.read_bytes()
        cache = "no-cache" if ext == ".html" else "public, max-age=86400"
        return 200, data, [("Content-Type", ctype), ("Cache-Control", cache),
                           ("Content-Length", str(len(data)))]

    # -- WSGI entry point -------------------------------------------------------
    def app(environ, start_response):
        req = Request(environ, app)
        req.app = app
        extra_cookies = []
        try:
            if req.path.startswith("/api/"):
                status, body, headers = dispatch_api(req)
            else:
                status, body, headers = serve_static(req)
        except ApiError as e:
            status = e.status
            body = json_bytes({"error": e.message, "code": e.code})
            headers = [("Content-Type", "application/json; charset=utf-8")]
        except Exception:
            status = 500
            body = json_bytes({"error": "An unexpected error occurred.", "code": "server_error"})
            headers = [("Content-Type", "application/json; charset=utf-8")]
        headers = list(headers) + list(security_headers(secure_cookies).items())
        headers.append(("X-Request-Id", secrets.token_hex(8)))
        status_line = "%d %s" % (status, {
            200: "OK", 201: "Created", 400: "Bad Request", 401: "Unauthorized",
            403: "Forbidden", 404: "Not Found", 405: "Method Not Allowed",
            409: "Conflict", 413: "Payload Too Large", 429: "Too Many Requests",
            500: "Internal Server Error", 503: "Service Unavailable",
        }.get(status, "Status"))
        start_response(status_line, headers)
        if req.method == "HEAD":
            return [b""]
        return [body]

    app.db_path = db_path
    app.dist_dir = dist_dir
    app.upload_dir = upload_dir
    app.secure_cookies = secure_cookies
    app.trust_proxy = trust_proxy
    return app


def main() -> None:
    db_path = os.environ.get("MLC_DB_PATH", str(ROOT / "data" / "mlc.db"))
    dist_dir = os.environ.get("MLC_DIST_DIR", str(ROOT / "dist"))
    upload_dir = os.environ.get("MLC_UPLOAD_DIR", str(ROOT / "data" / "uploads"))
    host = os.environ.get("MLC_HOST", "0.0.0.0")
    port = int(os.environ.get("MLC_PORT") or os.environ.get("PORT") or "8000")
    secure = os.environ.get("MLC_SECURE_COOKIES", "1") != "0"
    trust_proxy = os.environ.get("MLC_TRUST_PROXY", "0") == "1"

    generated = init_db(db_path)
    if generated:
        print("=" * 64)
        print("FIRST RUN — owner account created.")
        print("  Username: %s" % (os.environ.get("MLC_OWNER_USERNAME") or "owner"))
        print("  Password: %s" % generated)
        print("  Store this securely and change it after first sign-in.")
        print("=" * 64)

    from wsgiref.simple_server import WSGIServer, WSGIRequestHandler, make_server
    from socketserver import ThreadingMixIn

    class ThreadingWSGIServer(ThreadingMixIn, WSGIServer):
        daemon_threads = True

    class QuietHandler(WSGIRequestHandler):
        def log_message(self, fmt, *args):  # keep stdout clean
            pass

    app = create_app(db_path, dist_dir, upload_dir, secure_cookies=secure, trust_proxy=trust_proxy)
    with make_server(host, port, app, server_class=ThreadingWSGIServer, handler_class=QuietHandler) as httpd:
        print("Matloane and Lucas Construction backend listening on %s:%d" % (host, port))
        print("  Static site : %s" % dist_dir)
        print("  Database    : %s" % db_path)
        httpd.serve_forever()


if __name__ == "__main__":
    main()
