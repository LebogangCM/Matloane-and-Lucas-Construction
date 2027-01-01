"""SQLite database layer with parameterised queries and least-privilege defaults.

All SQL uses bound parameters. The database file and uploaded files live in
`data/`, which is never exposed by the static file handler.
"""
from __future__ import annotations

import json
import os
import secrets
import sqlite3
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import build

from security import hash_password

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('owner','admin','manager','enquiry_staff')),
    active INTEGER NOT NULL DEFAULT 1,
    must_change_password INTEGER NOT NULL DEFAULT 0,
    mfa_secret TEXT,
    mfa_enabled INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    last_login_at TEXT
);

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    revoked_at INTEGER,
    ip TEXT,
    user_agent TEXT
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

CREATE TABLE IF NOT EXISTS mfa_challenges (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS services (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    short TEXT NOT NULL,
    description TEXT NOT NULL,
    meta TEXT NOT NULL,
    keywords TEXT NOT NULL DEFAULT '',
    benefits_json TEXT NOT NULL DEFAULT '[]',
    applications_json TEXT NOT NULL DEFAULT '[]',
    image TEXT NOT NULL DEFAULT 'general.jpg',
    alt TEXT NOT NULL DEFAULT '',
    enabled INTEGER NOT NULL DEFAULT 1,
    sort_order INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS faqs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    sort_order INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL DEFAULT 'Illustrative example',
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'Illustrative — not a verified company project',
    location TEXT NOT NULL DEFAULT '',
    image TEXT NOT NULL DEFAULT 'illustrative-home.jpg',
    gallery_json TEXT NOT NULL DEFAULT '[]',
    illustrative INTEGER NOT NULL DEFAULT 1,
    enabled INTEGER NOT NULL DEFAULT 1,
    sort_order INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS enquiries (
    id TEXT PRIMARY KEY,
    type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'New',
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    email TEXT NOT NULL DEFAULT '',
    project_type TEXT NOT NULL DEFAULT '',
    location TEXT NOT NULL DEFAULT '',
    budget TEXT NOT NULL DEFAULT '',
    contact_method TEXT NOT NULL DEFAULT '',
    consultation_date TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL DEFAULT '',
    attachments_json TEXT NOT NULL DEFAULT '[]',
    notes TEXT NOT NULL DEFAULT '',
    ip_hash TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_enquiries_created ON enquiries(created_at DESC);

CREATE TABLE IF NOT EXISTS attachments (
    id TEXT PRIMARY KEY,
    enquiry_id TEXT NOT NULL REFERENCES enquiries(id) ON DELETE CASCADE,
    original_name TEXT NOT NULL,
    stored_name TEXT NOT NULL UNIQUE,
    mime TEXT NOT NULL,
    size INTEGER NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    actor TEXT NOT NULL,
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    ip TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_log(ts DESC);
"""

DEFAULT_SETTINGS = {
    "company_name": "Matloane and Lucas Construction (Pty) Ltd",
    "phone_display": "073 196 9968",
    "phone_intl": "+27731969968",
    "whatsapp_number": "27731969968",
    "whatsapp_confirmed": "false",
    "address": "1 Keats Place, Dassen Road, Bloubosrand, Randburg, 2188, South Africa",
    "hours": "Open 24 hours, Monday to Sunday",
    "hours_note": "Our business listing shows 24-hour availability, Monday to Sunday. Hours may differ — please confirm when you contact us.",
    "hero_headline": "Building with Purpose. Constructing with Confidence.",
    "hero_subtext": "Matloane and Lucas Construction (Pty) Ltd — bringing construction projects to life through professional service, attention to detail and a commitment to quality.",
    "seo_title": "Matloane and Lucas Construction (Pty) Ltd | Construction Company in Randburg, Johannesburg",
    "seo_description": "Matloane and Lucas Construction (Pty) Ltd is a construction company based in Bloubosrand, Randburg, Johannesburg. Request a quotation today.",
    "base_url": "https://www.matloaneandlucas.co.za",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(db_path: str) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    con = sqlite3.connect(db_path, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA busy_timeout = 10000")
    return con


def init_db(db_path: str, owner_password: str | None = None) -> str | None:
    """Create schema and seed initial data. Returns generated owner password if any."""
    con = connect(db_path)
    try:
        con.executescript(SCHEMA)
        ts = now_iso()
        for k, v in DEFAULT_SETTINGS.items():
            con.execute("INSERT OR IGNORE INTO settings(key,value,updated_at) VALUES (?,?,?)", (k, v, ts))

        for i, s in enumerate(build.SERVICES):
            con.execute("""
                INSERT OR IGNORE INTO services
                (slug,name,short,description,meta,keywords,benefits_json,applications_json,image,alt,enabled,sort_order,updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?,1,?,?)
            """, (
                s["slug"], s["name"], s["short"], s["description"], s["meta"],
                s.get("keywords", ""),
                json.dumps(s["benefits"]), json.dumps(s["applications"]),
                s["image"], s["alt"], i, ts,
            ))

        for i, (q, a) in enumerate(build.FAQS):
            con.execute("INSERT OR IGNORE INTO faqs(question,answer,enabled,sort_order,updated_at) VALUES (?,?,1,?,?)",
                        (q, a, i, ts))

        count = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        generated = None
        if count == 0:
            username = os.environ.get("MLC_OWNER_USERNAME", "owner").strip() or "owner"
            generated = owner_password or os.environ.get("MLC_OWNER_PASSWORD") or secrets.token_urlsafe(18)
            con.execute("""
                INSERT INTO users(username,password_hash,role,active,must_change_password,created_at)
                VALUES (?,?, 'owner', 1, ?, ?)
            """, (username, hash_password(generated), 1 if owner_password is None else 0, ts))
            con.execute("INSERT INTO audit_log(ts,actor,action,detail,ip) VALUES (?,?,?,?,?)",
                        (ts, "system", "Initial setup", f"Created owner account '{username}'.", ""))
        con.commit()
        return generated
    finally:
        con.close()
