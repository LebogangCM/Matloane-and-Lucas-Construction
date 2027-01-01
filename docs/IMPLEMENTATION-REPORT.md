# Implementation Report — Matloane and Lucas Construction website

## 1. What was delivered

**Public website** (`site/` → built to `dist/`)
- 14 base pages: Home, About, Services, Projects, Process, Why Choose Us, FAQ, Request a Quote, Contact, Location, Privacy, Terms, 404, and Admin (hidden from search engines).
- 9 generated service pages from one data source, each with its own description, benefits, applications, related services and a quotation call-to-action.
- Light and dark themes, responsive layout, reduced-motion support, skip links and accessible forms.
- Contact and quotation forms with validation, a spam-trap field, a simple maths check and a duplicate guard. Submissions go to the server API.
- A rule-based chat helper that answers only from approved company information.
- A decorative 3D background (Three.js) with a static fallback and pause when hidden.
- `sitemap.xml` (21 public URLs) and `robots.txt` (admin page disallowed).
- Structured data (Organization/Service/FAQ) without unsupported opening-hours or service-area claims.
- 16 images: 10 generated photographic-style scenes and 6 further images; the illustrative ones are labelled as illustrations.

**Backend** (`server/`) — pure Python standard library plus `argon2-cffi`
- Public API: health, business settings, services, FAQs, projects, enquiry submission (with up to 5 attachments).
- Admin API: sign-in with optional two-factor, sessions, enquiries (search, filter, status, notes, delete, attachment download), services, FAQs, projects (with photo upload), settings, users, audit log, backup download, site rebuild.
- Role-based access (Owner, Administrator, Manager, Enquiry staff).
- SQLite database with parameterised queries; seeded from the same source as the site.

**Admin panel** (`site/pages/admin.html`, `site/assets/js/admin.js`)
- Rewired from the earlier browser-only demo to the real API. No credentials or business data are kept in the browser any more.
- Sign-in with a two-factor step; My Account tab for password change and two-factor setup.
- Dashboard, Enquiries, Projects, FAQs, Services, Settings, Audit Log, Rebuild and Backup buttons.

**Site build** (`build.py`)
- Reads services, FAQs, settings and real projects from the database when it exists; falls back to built-in content otherwise.
- Copies admin-uploaded project photos into the site on rebuild.

**Documentation** (`docs/`)
- `SETUP-DEPLOYMENT-AND-ADMIN-GUIDE.md`, `SECURITY-REPORT.md`, `CREDENTIALS-AND-INTEGRATIONS.md`, `OWNER-INFORMATION-REQUIRED.md`, this report.

## 2. How it was verified

| Check | Result |
|---|---|
| `python3 -m pytest server/tests -q` | **34 passed** |
| `python3 -m py_compile` on backend and build scripts | Passed |
| `node --check` on all JavaScript files | Passed |
| `python3 build.py` | 23 pages built; no leftover placeholders |
| Internal links, assets and anchors in built pages | No broken references found (earlier run; re-run recommended after final edits) |
| Inline event handlers in built pages | None |
| Live server smoke test (HTTP on localhost) | Passed: health, settings, owner sign-in, session, enquiry with attachment, admin list, project photo upload, project creation, settings change, CSRF rejection (403), rebuild, public project listing, backup ZIP |
| Test data cleanup after smoke test | Done (database and uploads removed; site rebuilt) |

## 3. Defects found and fixed during this session

- A broken placeholder function in the backend was removed.
- Header handling and multiple session cookies were corrected so login sets both cookies correctly.
- The Projects page's grid was wired to browser storage; it now renders database projects on rebuild.
- Chat WhatsApp wording was computed before server settings loaded; it now reads settings when answering.
- The admin page's demo credentials and the "2 MB" photo hint were removed/corrected (limit is 5 MB).
- Admin permission names were corrected to match the server's role table.
- The admin panel gained a My Account screen, so the seeded owner can change the password.

## 4. Known limitations and open items

Ordered by importance. The full list with owner actions is in `SECURITY-REPORT.md` (Section 10) and `OWNER-INFORMATION-REQUIRED.md`.

1. **Not deployed.** No live hosting, domain or HTTPS has been configured. The site has been tested only locally.
2. **No browser or device testing.** No browser is installed in the build environment, so layout, the admin panel's JavaScript and the 3D background have not been seen rendered. Test in current Chrome, Edge, Safari and Firefox, desktop and mobile, before launch.
3. **Two-factor is optional.** It should be made mandatory for owner and admin roles.
4. **No email notifications.** New enquiries are saved and shown in the admin panel but do not send email.
5. **No admin screen for users.** Users are managed through the API only; the admin panel shows no user list.
6. **No two-factor recovery or admin reset** for other users; no password-reset-by-email.
7. **Rate limits are in memory** and only work within one running process.
8. **Attachments are not malware-scanned.**
9. **Projects page** still shows illustrative examples alongside real projects; remove them once real photographs exist.
10. **Legal text is drafted, not reviewed.** Privacy and Terms pages need review for POPIA and the business's actual terms.
11. **Business facts still need owner confirmation**: hours, WhatsApp availability, services offered, certifications (none claimed), and contact email (none present).
12. **Single-server, single-process design.** Suitable for a small business; scaling would need a shared database service and shared rate-limit store.

## 5. How to run (summary)

```bash
pip install argon2-cffi pytest
python3 build.py
cd server && python3 -m pytest tests/ -q && cd ..
MLC_OWNER_PASSWORD='your-long-passphrase' python3 server/app.py
# website: http://127.0.0.1:8000/     admin: http://127.0.0.1:8000/admin.html
```

See `SETUP-DEPLOYMENT-AND-ADMIN-GUIDE.md` for production setup, configuration variables and the admin guide.

## 6. Files

- `site/` — website source; `build.py` — static builder; `dist/` — built site (23 pages)
- `server/app.py`, `server/db.py`, `server/security.py` — backend
- `server/tests/test_app.py`, `server/tests/test_security.py` — 34 automated tests
- `data/` — runtime database and uploads (empty in this handover)
- `docs/` — guides, reports and owner information lists
