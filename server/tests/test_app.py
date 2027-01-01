"""End-to-end API tests for the Matloane and Lucas Construction backend.

Runs the real WSGI app against a temporary SQLite database — no network.
"""
import io
import json
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app import create_app          # noqa: E402
from db import connect, init_db     # noqa: E402
from security import totp_code      # noqa: E402

OWNER_PASSWORD = "TestPassword123"


class Response:
    def __init__(self, status, headers, body):
        self.status = status
        self.headers = headers
        self.body = body

    @property
    def json(self):
        return json.loads(self.body.decode("utf-8"))

    def header(self, name):
        for k, v in self.headers:
            if k.lower() == name.lower():
                return v
        return None

    def cookies(self):
        out = {}
        for k, v in self.headers:
            if k.lower() == "set-cookie":
                pair = v.split(";", 1)[0]
                if "=" in pair:
                    name, value = pair.split("=", 1)
                    out[name.strip()] = value.strip()
        return out


class Client:
    def __init__(self, app):
        self.app = app
        self.cookies = {}

    def request(self, method, path, json_body=None, raw=None, content_type=None,
                headers=None, use_cookies=True):
        if "?" in path:
            path_info, query = path.split("?", 1)
        else:
            path_info, query = path, ""
        body = b""
        if json_body is not None:
            body = json.dumps(json_body).encode("utf-8")
            content_type = "application/json"
        elif raw is not None:
            body = raw
        environ = {
            "REQUEST_METHOD": method,
            "PATH_INFO": path_info,
            "QUERY_STRING": query,
            "SERVER_NAME": "localhost",
            "SERVER_PORT": "80",
            "wsgi.input": io.BytesIO(body),
            "CONTENT_LENGTH": str(len(body)),
            "REMOTE_ADDR": "127.0.0.1",
            "wsgi.errors": io.StringIO(),
            "wsgi.version": (1, 0),
            "wsgi.multithread": False,
            "wsgi.multiprocess": False,
            "wsgi.run_once": True,
            "wsgi.url_scheme": "http",
        }
        if content_type:
            environ["CONTENT_TYPE"] = content_type
        if use_cookies and self.cookies:
            environ["HTTP_COOKIE"] = "; ".join("%s=%s" % kv for kv in self.cookies.items())
        for k, v in (headers or {}).items():
            environ["HTTP_" + k.upper().replace("-", "_")] = v

        captured = {}

        def start_response(status, response_headers, exc_info=None):
            captured["status"] = int(status.split(" ", 1)[0])
            captured["headers"] = response_headers

        result = self.app(environ, start_response)
        body_bytes = b"".join(result)
        resp = Response(captured["status"], captured["headers"], body_bytes)
        if use_cookies:
            for name, value in resp.cookies().items():
                if value:
                    self.cookies[name] = value
                else:
                    self.cookies.pop(name, None)
        return resp

    def get(self, path, **kw):
        return self.request("GET", path, **kw)

    def post(self, path, **kw):
        return self.request("POST", path, **kw)

    def patch(self, path, **kw):
        return self.request("PATCH", path, **kw)

    def delete(self, path, **kw):
        return self.request("DELETE", path, **kw)

    def csrf_headers(self):
        return {"X-CSRF-Token": self.cookies.get("mlc_csrf", "")}


@pytest.fixture()
def client(tmp_path):
    db_path = str(tmp_path / "test.db")
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html><body>Home</body></html>")
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    init_db(db_path, owner_password=OWNER_PASSWORD)
    app = create_app(db_path, str(dist), str(uploads), secure_cookies=False)
    return Client(app)


def login(client, username="owner", password=OWNER_PASSWORD):
    resp = client.post("/api/auth/login", json_body={"username": username, "password": password})
    assert resp.status == 200, resp.body
    return resp


# ---------------------------------------------------------------------------
# Public endpoints
# ---------------------------------------------------------------------------
def test_health(client):
    resp = client.get("/api/health")
    assert resp.status == 200
    assert resp.json["status"] == "ok"


def test_public_settings_hide_whatsapp_until_confirmed(client):
    resp = client.get("/api/settings/public")
    assert resp.status == 200
    data = resp.json
    assert data["whatsapp_confirmed"] is False
    assert data["whatsapp_number"] is None
    assert data["phone_display"] == "073 196 9968"


def test_services_seeded(client):
    resp = client.get("/api/services")
    assert resp.status == 200
    assert len(resp.json["items"]) == 9
    slugs = [s["slug"] for s in resp.json["items"]]
    assert "service-roofing" in slugs


def test_service_detail(client):
    resp = client.get("/api/services/service-roofing")
    assert resp.status == 200
    assert resp.json["name"] == "Roofing"
    assert client.get("/api/services/nope").status == 404


def test_faqs_seeded(client):
    resp = client.get("/api/faqs")
    assert resp.status == 200
    assert len(resp.json["items"]) >= 10


def test_static_index_and_404(client):
    resp = client.get("/")
    assert resp.status == 200
    assert "text/html" in resp.header("Content-Type")
    assert client.get("/does-not-exist.html").status == 404
    assert client.get("/../server/app.py").status == 404


def test_security_headers_present(client):
    resp = client.get("/api/health")
    assert resp.header("X-Content-Type-Options") == "nosniff"
    assert "default-src 'self'" in resp.header("Content-Security-Policy")
    assert resp.header("X-Frame-Options") == "SAMEORIGIN"


# ---------------------------------------------------------------------------
# Enquiries
# ---------------------------------------------------------------------------
def test_create_enquiry_json(client):
    resp = client.post("/api/enquiries", json_body={
        "name": "Test User", "phone": "0821234567", "email": "test@example.com",
        "type": "Renovations, extensions & additions", "location": "Randburg",
        "description": "We would like to renovate our kitchen and add a room.",
    })
    assert resp.status == 201, resp.body
    assert resp.json["id"].startswith("ENQ-")
    con = connect(client.app.db_path)
    row = con.execute("SELECT status, name FROM enquiries WHERE id=?", (resp.json["id"],)).fetchone()
    con.close()
    assert row["status"] == "New"
    assert row["name"] == "Test User"


def test_create_enquiry_validation(client):
    resp = client.post("/api/enquiries", json_body={
        "name": "X", "phone": "123", "description": "short",
    })
    assert resp.status == 400
    assert resp.json["code"] == "validation"


def test_honeypot_discards(client):
    resp = client.post("/api/enquiries", json_body={
        "name": "Bot", "phone": "0821234567", "description": "Spam spam spam spam",
        "company_website": "http://spam.example",
    })
    assert resp.status == 201
    con = connect(client.app.db_path)
    count = con.execute("SELECT COUNT(*) FROM enquiries").fetchone()[0]
    con.close()
    assert count == 0


JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 200 + b"\xff\xd9"


def multipart_body(fields, files, boundary="----TestBoundary1234"):
    out = io.BytesIO()
    for name, value in fields.items():
        out.write(("--%s\r\n" % boundary).encode())
        out.write(('Content-Disposition: form-data; name="%s"\r\n\r\n' % name).encode())
        out.write(str(value).encode())
        out.write(b"\r\n")
    for field, filename, data, ctype in files:
        out.write(("--%s\r\n" % boundary).encode())
        out.write(('Content-Disposition: form-data; name="%s"; filename="%s"\r\n' % (field, filename)).encode())
        out.write(("Content-Type: %s\r\n\r\n" % ctype).encode())
        out.write(data)
        out.write(b"\r\n")
    out.write(("--%s--\r\n" % boundary).encode())
    return out.getvalue(), "multipart/form-data; boundary=%s" % boundary


def test_enquiry_with_attachment(client):
    body, ctype = multipart_body(
        {"name": "Photo User", "phone": "0821234567",
         "description": "Please see the attached photo of the roof."},
        [("attachments", "roof.jpg", JPEG_BYTES, "image/jpeg")],
    )
    resp = client.post("/api/enquiries", raw=body, content_type=ctype)
    assert resp.status == 201, resp.body
    con = connect(client.app.db_path)
    att = con.execute("SELECT * FROM attachments WHERE enquiry_id=?", (resp.json["id"],)).fetchone()
    con.close()
    assert att is not None
    assert att["mime"] == "image/jpeg"
    assert os.path.isfile(os.path.join(client.app.upload_dir, att["stored_name"]))


def test_enquiry_rejects_fake_image(client):
    body, ctype = multipart_body(
        {"name": "Fake User", "phone": "0821234567",
         "description": "This is not really an image file at all."},
        [("attachments", "evil.jpg", b"this is plain text, not a jpeg", "image/jpeg")],
    )
    resp = client.post("/api/enquiries", raw=body, content_type=ctype)
    assert resp.status == 400


# ---------------------------------------------------------------------------
# Authentication & authorisation
# ---------------------------------------------------------------------------
def test_login_wrong_password(client):
    resp = client.post("/api/auth/login", json_body={"username": "owner", "password": "WrongPassword1"})
    assert resp.status == 401
    assert resp.json["code"] == "invalid_credentials"


def test_login_and_me(client):
    login(client)
    resp = client.get("/api/auth/me")
    assert resp.status == 200
    assert resp.json["username"] == "owner"
    assert resp.json["role"] == "owner"
    assert "enquiries:read" in resp.json["permissions"]


def test_admin_requires_auth(client):
    assert client.get("/api/admin/enquiries").status == 401


def test_admin_enquiries_flow(client):
    client.post("/api/enquiries", json_body={
        "name": "Flow User", "phone": "0821234567",
        "description": "Flow test enquiry description here.",
    })
    login(client)
    resp = client.get("/api/admin/enquiries")
    assert resp.status == 200
    assert resp.json["total"] == 1
    eid = resp.json["items"][0]["id"]
    # CSRF required for mutation
    assert client.patch("/api/admin/enquiries/" + eid, json_body={"status": "Reviewed"}).status == 403
    resp = client.patch("/api/admin/enquiries/" + eid,
                        json_body={"status": "Reviewed"}, headers=client.csrf_headers())
    assert resp.status == 200
    assert resp.json["status"] == "Reviewed"
    # Invalid status rejected
    resp = client.patch("/api/admin/enquiries/" + eid,
                        json_body={"status": "Bogus"}, headers=client.csrf_headers())
    assert resp.status == 400


def test_logout_revokes_session(client):
    login(client)
    assert client.post("/api/auth/logout", headers=client.csrf_headers()).status == 200
    assert client.get("/api/auth/me").status == 401


def test_change_password(client):
    login(client)
    resp = client.post("/api/auth/change-password",
                       json_body={"current_password": OWNER_PASSWORD, "new_password": "NewPassword456"},
                       headers=client.csrf_headers())
    assert resp.status == 200
    client.cookies.clear()
    assert client.post("/api/auth/login",
                       json_body={"username": "owner", "password": OWNER_PASSWORD}).status == 401
    assert client.post("/api/auth/login",
                       json_body={"username": "owner", "password": "NewPassword456"}).status == 200


def test_weak_password_rejected(client):
    login(client)
    resp = client.post("/api/auth/change-password",
                       json_body={"current_password": OWNER_PASSWORD, "new_password": "short"},
                       headers=client.csrf_headers())
    assert resp.status == 400


def test_role_permissions_enquiry_staff(client):
    login(client)
    resp = client.post("/api/admin/users",
                       json_body={"username": "staff1", "password": "StaffPassword1", "role": "enquiry_staff"},
                       headers=client.csrf_headers())
    assert resp.status == 201, resp.body
    client.cookies.clear()
    login(client, "staff1", "StaffPassword1")
    # Can read enquiries but not settings or users
    assert client.get("/api/admin/enquiries").status == 200
    assert client.get("/api/admin/settings").status == 403
    assert client.get("/api/admin/users").status == 403


def test_cannot_delete_self(client):
    login(client)
    me = client.get("/api/auth/me").json
    resp = client.delete("/api/admin/users/%d" % me["id"], headers=client.csrf_headers())
    assert resp.status == 400


def test_login_rate_limit(client):
    for _ in range(5):
        client.post("/api/auth/login", json_body={"username": "owner", "password": "WrongPassword1"})
    resp = client.post("/api/auth/login", json_body={"username": "owner", "password": "WrongPassword1"})
    assert resp.status == 429


# ---------------------------------------------------------------------------
# MFA
# ---------------------------------------------------------------------------
def test_mfa_flow(client):
    login(client)
    setup = client.post("/api/auth/mfa/setup", headers=client.csrf_headers())
    assert setup.status == 200
    secret = setup.json["secret"]
    code = totp_code(secret, int(time.time()) // 30)
    confirm = client.post("/api/auth/mfa/confirm", json_body={"code": code},
                          headers=client.csrf_headers())
    assert confirm.status == 200, confirm.body
    client.cookies.clear()
    resp = client.post("/api/auth/login", json_body={"username": "owner", "password": OWNER_PASSWORD})
    assert resp.status == 200
    assert resp.json["mfa_required"] is True
    challenge = resp.json["challenge"]
    # No session yet
    assert client.get("/api/auth/me").status == 401
    verify = client.post("/api/auth/mfa/verify",
                         json_body={"challenge": challenge, "code": totp_code(secret, int(time.time()) // 30)})
    assert verify.status == 200, verify.body
    assert client.get("/api/auth/me").status == 200


# ---------------------------------------------------------------------------
# Settings, content, audit, backup
# ---------------------------------------------------------------------------
def test_settings_patch_reveals_whatsapp(client):
    login(client)
    resp = client.patch("/api/admin/settings",
                        json_body={"whatsapp_confirmed": True, "phone_display": "073 196 9968"},
                        headers=client.csrf_headers())
    assert resp.status == 200
    public = client.get("/api/settings/public").json
    assert public["whatsapp_confirmed"] is True
    assert public["whatsapp_number"] == "27731969968"


def test_content_crud(client):
    login(client)
    created = client.post("/api/admin/faqs",
                          json_body={"question": "Test question?", "answer": "Test answer."},
                          headers=client.csrf_headers())
    assert created.status == 201
    fid = created.json["id"]
    updated = client.patch("/api/admin/faqs/%d" % fid,
                           json_body={"answer": "Updated answer."}, headers=client.csrf_headers())
    assert updated.status == 200
    assert updated.json["answer"] == "Updated answer."
    assert client.delete("/api/admin/faqs/%d" % fid, headers=client.csrf_headers()).status == 200
    assert client.get("/api/admin/faqs").status == 200


def test_audit_log_written(client):
    login(client)
    client.get("/api/admin/audit")
    resp = client.get("/api/admin/audit")
    actions = [a["action"] for a in resp.json["items"]]
    assert "Login" in actions


def test_backup_download(client):
    login(client)
    resp = client.get("/api/admin/backup", headers=client.csrf_headers())
    assert resp.status == 200
    assert resp.header("Content-Type") == "application/zip"
    assert resp.body[:2] == b"PK"


def test_attachment_download_requires_auth(client):
    body, ctype = multipart_body(
        {"name": "DL User", "phone": "0821234567",
         "description": "Download test enquiry with attachment."},
        [("attachments", "roof.jpg", JPEG_BYTES, "image/jpeg")],
    )
    created = client.post("/api/enquiries", raw=body, content_type=ctype)
    assert created.status == 201
    con = connect(client.app.db_path)
    att = con.execute("SELECT id FROM attachments WHERE enquiry_id=?", (created.json["id"],)).fetchone()
    con.close()
    url = "/api/admin/enquiries/%s/attachments/%s" % (created.json["id"], att["id"])
    assert client.get(url).status == 401
    login(client)
    resp = client.get(url)
    assert resp.status == 200
    assert resp.body == JPEG_BYTES
