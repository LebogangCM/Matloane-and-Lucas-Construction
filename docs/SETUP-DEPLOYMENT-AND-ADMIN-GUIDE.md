# Matloane and Lucas Construction (Pty) Ltd — Setup, Deployment & Admin Guide

## 1. What is in the project

| Path | Purpose |
|---|---|
| `site/` | Website source: pages, partials (header/footer), CSS, JavaScript, images |
| `build.py` | Static site builder. Writes the public website to `dist/` (23 pages, sitemap, robots.txt) |
| `dist/` | Built public website. This is what the web server publishes |
| `server/app.py` | Backend: serves `dist/`, the public API, the admin API and the admin panel data |
| `server/db.py` | SQLite database schema, seeding and first-owner account |
| `server/security.py` | Password hashing, two-factor codes, rate limiting, CSRF, upload checks, security headers |
| `server/tests/` | Automated test suite (34 tests) |
| `data/` | Runtime data: `mlc.db` (database), `uploads/` (enquiry attachments), `project-images/` |
| `docs/` | This guide, the security report, credentials and integration list, owner information list, implementation report |

## 2. Requirements

- Python 3.11 or newer (developed and tested on Python 3.13).
- Python packages: `argon2-cffi` (password hashing). Install with `pip install argon2-cffi`.
- For tests only: `pip install pytest`.
- No web framework is needed; the server uses Python's standard library.

## 3. First-time setup (local or staging)

```bash
cd matloane-lucas-construction
pip install argon2-cffi pytest
python3 build.py                      # builds dist/
cd server && python3 -m pytest tests/ -q && cd ..    # expect: 34 passed
```

Create the owner account with your own password (recommended):

```bash
export MLC_OWNER_USERNAME=owner
export MLC_OWNER_PASSWORD='choose-a-long-passphrase-here'
python3 server/app.py
```

If `MLC_OWNER_PASSWORD` is not set, the server generates a random password on first start and prints it **once** to the console. Save it immediately in your password manager.

The owner account is created only when the database is first created. Changing the environment variables later does not change an existing account.

Open `http://127.0.0.1:8000/` for the website and `http://127.0.0.1:8000/admin.html` for the admin panel.

## 4. Configuration (environment variables)

| Variable | Default | Meaning |
|---|---|---|
| `MLC_HOST` | `0.0.0.0` | Address to listen on |
| `MLC_PORT` | `8000` | Port to listen on |
| `MLC_DB_PATH` | `data/mlc.db` | SQLite database file |
| `MLC_DIST_DIR` | `dist` | Folder with the built website |
| `MLC_UPLOAD_DIR` | `data/uploads` | Enquiry attachment storage (keep outside the web root) |
| `MLC_SECURE_COOKIES` | off | Set to `1` in production (HTTPS). Adds the `Secure` cookie flag and HSTS |
| `MLC_TRUST_PROXY` | off | Set to `1` only when running behind a trusted reverse proxy that sets `X-Forwarded-For` |
| `MLC_OWNER_USERNAME` | `owner` | Username for the first owner account |
| `MLC_OWNER_PASSWORD` | generated | Password for the first owner account |

## 5. Production deployment (recommended approach)

1. **Server:** a Linux VM or VPS in South Africa or a nearby region, with a fixed public IP.
2. **HTTPS:** obtain a certificate (for example Let's Encrypt) for `www.matloaneandlucas.co.za` and the apex domain. Terminate TLS at a reverse proxy (Nginx or Caddy) and forward to the app on `127.0.0.1:8000`.
3. **Environment:** set `MLC_SECURE_COOKIES=1`, `MLC_TRUST_PROXY=1` (only because the proxy is local), `MLC_HOST=127.0.0.1`, plus the owner variables for the first start only.
4. **Process manager:** run `python3 server/app.py` under `systemd` (or similar) so it restarts on failure. Run it as a non-root user with write access only to `data/` and `dist/`.
5. **Single process:** the login rate limiter and session checks are held in memory. Run exactly one application process. If you need several, add a shared store first.
6. **Backups:** schedule the admin "Download backup" (or copy `data/` daily) and store copies off the server. Backups contain customer personal information; treat them as confidential.
7. **Monitoring:** check `GET /api/health` from an external monitor.
8. **Firewall:** allow only 80/443 (and SSH from trusted addresses). Do not expose port 8000 publicly.

Do not deploy until the items in `OWNER-INFORMATION-REQUIRED.md` marked "before launch" are resolved.

## 6. Admin panel: day-to-day use

Sign in at `/admin.html` with your username and password. If two-factor authentication is enabled, enter the 6-digit code from your authenticator app.

| Tab | What you can do |
|---|---|
| Dashboard | See totals and the latest enquiries |
| Enquiries | Open an enquiry, mark as reviewed, download attachments, delete (permission required) |
| Projects | Add a project with a photograph, edit or delete it |
| FAQs | Add, edit or delete questions shown on the FAQ page and homepage |
| Services | Edit the summary and description of each service page |
| Settings | Telephone, WhatsApp number, WhatsApp confirmation tick box, hours |
| Audit Log | See who did what and when |
| My Account | Change your password; set up or disable two-factor authentication |

**Publishing changes.** Edits in the admin panel are saved to the database immediately. The public website is regenerated when someone clicks **Rebuild site** (shown above the tabs for users with content permission). Changes are visible to the public only after a rebuild.

**WhatsApp.** WhatsApp links and wording stay hidden on the public site until you enter the WhatsApp number in Settings **and** tick "WhatsApp availability has been verified". Only tick the box once you have confirmed the number is monitored.

**Projects.** Only real completed or in-progress projects should be added. The Projects page still shows clearly labelled illustrative examples unless they are removed from the source pages.

**Roles.**

| Role | Enquiries | Content (services, FAQs, projects) | Settings | Users | Audit | Backup |
|---|---|---|---|---|---|---|
| Owner | read, update, delete | read, edit | read, edit | manage | read | download |
| Administrator | read, update, delete | read, edit | read, edit | — | read | — |
| Manager | read, update | read, edit | — | — | — | — |
| Enquiry staff | read, update | — | — | — | — | — |

Users can be created by the owner in the API (`/api/admin/users`); an admin screen for user management is listed as outstanding work in the implementation report.

## 7. Routine tasks

- **Back up:** download a backup weekly and after major changes. Test restoring it on a spare machine at least once.
- **Rotate the owner password** if it was shared or written down. Use My Account.
- **Review the audit log** monthly for unexpected sign-ins or changes.
- **Update dependencies:** `pip install -U argon2-cffi` and re-run the test suite.
- **Restore from backup:** stop the service, replace `data/mlc.db` and `data/uploads/` from the backup ZIP, then start the service and rebuild the site.

## 8. Troubleshooting

| Symptom | Likely cause and fix |
|---|---|
| Admin says "Too many attempts" | Login limit reached (20 per 15 minutes per address; 5 per user per address). Wait 15 minutes |
| Enquiry form says "could not reach the server" | Server not running, or the page is opened as a file rather than through the server |
| Projects or FAQ change not visible | Click **Rebuild site** in the admin panel |
| Upload rejected | Only JPG, PNG, WebP (projects) and JPG, PNG, WebP or PDF (enquiry attachments); maximum 5 MB each |
| Two-factor code rejected | Check the phone's time is set automatically; codes change every 30 seconds |
| Cannot sign in after changing environment variables | The owner account is only created on first run; use the existing password or reset the database (this deletes data) |
