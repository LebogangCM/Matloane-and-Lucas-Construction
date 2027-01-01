# Security Report — Matloane and Lucas Construction website and admin backend

Scope: the static public website (`dist/`), the Python backend (`server/`), the admin panel and the enquiry handling. This report describes what is implemented, how it was checked, and what remains open. It is not a penetration test.

## 1. Summary

| Area | Status |
|---|---|
| Admin authentication (Argon2id, no plaintext passwords) | Implemented; unit-tested |
| Two-factor authentication (TOTP, RFC 6238) | Implemented and tested end-to-end; **optional** per account (see Open item A) |
| Session cookies (HttpOnly, SameSite=Strict, Secure in production) | Implemented |
| CSRF protection on every state-changing request | Implemented; tested (403 without token) |
| Role-based access control | Implemented; tested for enquiry staff and self-deletion |
| Rate limiting (login, MFA, enquiries) | Implemented (in memory; single process) |
| SQL injection | Mitigated: all database queries are parameterised |
| Cross-site scripting | Mitigated: user input escaped on output; strict Content-Security-Policy |
| File upload abuse | Mitigated: size limits, file-type detection by content (magic bytes), random stored names, attachments not publicly served |
| Honeypot / spam | Hidden field on forms; server discards bot submissions silently |
| Security headers | CSP, X-Content-Type-Options, Referrer-Policy, X-Frame-Options, Permissions-Policy, COOP; HSTS when `MLC_SECURE_COOKIES=1` |
| Audit trail | Admin actions recorded with actor, time, IP |
| Backups | Owner-only ZIP (database dump + uploads) |
| Automated tests | 34 tests passing (`server/tests/`) |
| Live HTTP smoke test | Passed on a local server (see Section 6) |
| HTTPS / TLS configuration | **Not in this repository**; must be done at deployment (Open item B) |
| Browser / device testing of the admin panel | **Not performed** (no browser available in the build environment) (Open item C) |

## 2. Authentication

- **Password storage:** Argon2id (`time_cost=3`, `memory_cost=65536` KiB, `parallelism=2`). Passwords are never stored or logged in plaintext.
- **Password policy:** minimum 12 characters, must include letters and numbers.
- **Generic errors:** failed sign-ins return the same message whether the username or the password is wrong.
- **First owner account:** created from `MLC_OWNER_PASSWORD`, or a random password printed once. The account is flagged to change its password.
- **Two-factor:** TOTP, SHA-1, 6 digits, 30-second step, with a challenge step at sign-in. Setup requires confirming a code before it becomes active.
- **Sessions:** random token, stored server-side as a hash. Sliding 8-hour idle timeout, capped at 24 hours from sign-in. Sign-out revokes the session.

## 3. Session, CSRF and cookies

- Session cookie `mlc_session`: `HttpOnly`, `SameSite=Strict`, `Path=/`, and `Secure` when `MLC_SECURE_COOKIES=1`.
- CSRF double-submit: a random `mlc_csrf` cookie must match the `X-CSRF-Token` header on every POST, PATCH, DELETE and on the backup and rebuild requests. Verified: a PATCH without the header returns 403.

## 4. Authorisation

Roles and permissions are defined in one table in `server/security.py` (`ROLE_PERMISSIONS`). Every admin endpoint checks a named permission on the server; hiding tabs in the browser is cosmetic only. Tests confirm that enquiry staff cannot read settings or users, and that an account cannot delete itself.

## 5. Input handling, injection and XSS

- **SQL:** all queries use `?` placeholders. No string-built SQL from user input. Enquiry filters and search use bound parameters; no user-supplied SQL identifiers are accepted.
- **Output encoding:** the public site escapes user-supplied text; the admin panel builds HTML with an escape function for every value.
- **Content-Security-Policy:** `default-src 'self'`; scripts only from the site and cdnjs (Three.js); styles from the site and Google Fonts; no inline event handlers (verified: 0 found in the built pages); frames limited to Google Maps. `object-src 'none'`, `base-uri 'self'`, `form-action 'self'`.
- **Path traversal:** static file serving resolves paths inside `dist/` only. Tested with `/../server/app.py` (404).
- **Length limits:** text fields are cut to set lengths before storage.

## 6. Uploads and attachments

- Enquiry attachments: up to 5 files, 5 MB each; JPG, PNG, WebP or PDF.
- Type is decided by the file's leading bytes, not by its name or the browser's type. A text file renamed `.jpg` is rejected (tested).
- Stored under random names in `data/uploads/`, outside the public site. Downloads require an authenticated session with the enquiry read permission (tested: 401 without sign-in).
- Admin project photographs: JPG, PNG or WebP only, 5 MB, copied into the public site on rebuild.
- **Residual risk:** attachments are not scanned for malware. Recommend the owner opens attachments only in a current viewer.

## 7. Rate limiting and abuse

| Control | Limit |
|---|---|
| Login per IP | 20 attempts per 15 minutes |
| Login per username and IP | 5 failed attempts per 15 minutes |
| Two-factor code per challenge | 10 attempts per 15 minutes |
| Enquiry submissions per IP | 5 per hour |

The limiter is in memory. It resets when the process restarts and does not work across several processes (Open item D). A duplicate-enquiry guard also prevents repeated identical submissions.

## 8. Privacy

- Stored personal data: name, phone, email, enquiry details, attachments, IP addresses in the audit log.
- IP addresses in the audit log are recorded for security. Decide a retention period (Open item E).
- The public Privacy and Terms pages must describe this processing; they are drafts and need legal review (see `OWNER-INFORMATION-REQUIRED.md`).

## 9. Verification performed

1. `python3 -m pytest server/tests -q` — **34 passed**. Covers password hashing, two-factor, rate limiting, upload inspection, validators, public endpoints, enquiry submission, honeypot, attachments, login, MFA flow, logout, password change, weak-password rejection, role permissions, self-deletion, login rate limit, settings, content CRUD, audit log, backup and attachment download.
2. Live smoke test against a running server: health, public settings, login, session, enquiry with attachment, admin list, project image upload, project creation, settings change, CSRF rejection (403), site rebuild, public project listing, backup ZIP. All behaved as expected. Test data was then removed.
3. Static checks on the built website: all JavaScript passes syntax checks; no broken internal links, assets or anchors; no inline event handlers.

## 10. Open items (must address before public launch)

- **A. Enforce two-factor for the owner and administrators.** Currently optional per account. Recommended: require it for the owner and admin roles and make it mandatory before any admin action.
- **B. HTTPS and headers at the proxy.** Configure TLS (e.g. Let's Encrypt), redirect HTTP to HTTPS, and set `MLC_SECURE_COOKIES=1`.
- **C. Browser and device testing.** Test the public site and admin panel in current Chrome, Edge, Safari and Firefox, on desktop and mobile. Not yet done.
- **D. Shared rate-limit store** if more than one application process is ever used.
- **E. Retention and deletion policy** for enquiries, attachments and audit logs; a process for responding to access or deletion requests (POPIA).
- **F. Dependency monitoring.** Track `argon2-cffi` security advisories.
- **G. Malware scanning** of attachments, if the owner accepts uploads from the public at volume.
- **H. Penetration test** by a qualified third party before handling payments or sensitive client documents.
- **I. Password reset by email.** Not implemented; the owner resets other users' passwords through the API. Add an admin screen or a secure reset process.
- **J. Account lockout after repeated failures for an existing account** is limited to rate limits; consider notifying the owner of failed attempts.

## 11. Reporting a vulnerability

Give the owner a contact address and a process for reporting security issues. (Owner to provide — see `OWNER-INFORMATION-REQUIRED.md`.)
