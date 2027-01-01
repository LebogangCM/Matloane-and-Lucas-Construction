# Credentials, Accounts and Integrations

**Never store real passwords, API keys or secrets in this file or in the project folder.** Keep them in a password manager or the server's secret store. This page lists *what* exists, *where* it is configured and *who* should hold it.

## 1. Credentials the system uses

| Credential | Where it lives | Who holds it | Notes |
|---|---|---|---|
| Owner account password | Argon2id hash in `data/mlc.db`; initial value from `MLC_OWNER_PASSWORD` or printed once at first start | Owner | Change it after first sign-in (My Account). Do not reuse |
| Administrator/manager/staff passwords | Argon2id hash in the database | Each user | Created by the owner (users API) |
| Two-factor secret per account | In the database, enabled after confirmation | Each user's authenticator app | No recovery codes and no admin reset yet (see outstanding items) |
| Session tokens | SHA-256 hash in the database; raw token only in the browser cookie | Browser | Expire after 8 hours of inactivity |
| CSRF token | Browser cookie `mlc_csrf` | Browser | Changes per session |
| Environment variables `MLC_OWNER_*` | Server environment / systemd unit / secret manager | Technical contact | Remove from the service file after the first start if you prefer |
| TLS certificate and private key | Reverse proxy | Technical contact | Renew automatically (e.g. certbot) |
| Database backup ZIP | Owner's chosen off-server storage | Owner | Contains personal data; encrypt before storing off-site |

## 2. Accounts the business needs

| Account | Purpose | Owner action |
|---|---|---|
| Domain registrar account (`matloaneandlucas.co.za`) | Domain and DNS records | Confirm who owns it; enable registrar two-factor |
| Hosting / VPS account | Runs the server | Choose provider; enable two-factor; keep billing details current |
| Email mailbox for enquiries (not yet connected) | Receive notifications and reply to clients | Create a dedicated business address |
| Google Business Profile | Location listing and maps | Verify the listing; confirm hours and phone number |
| Google Search Console | Search indexing and sitemap submission | Verify the domain; submit `sitemap.xml` |
| Google Analytics / tag manager (optional) | Visitor statistics | Only if the owner wants analytics; requires cookie disclosure |
| WhatsApp Business account (optional) | WhatsApp enquiries | Only once the owner confirms availability (see Owner information list) |
| Social media accounts (optional) | Promotion | Not configured; add only if real accounts exist |

## 3. Third-party services used by the website

| Service | Used for | Data sent to it | Action needed |
|---|---|---|---|
| Google Fonts (`fonts.googleapis.com`, `fonts.gstatic.com`) | Typefaces | Visitor IP address and browser details | Mention in privacy policy |
| cdnjs (Cloudflare) | Three.js library for the 3D background | Visitor IP address and browser details | Mention in privacy policy; optionally self-host the file |
| Google Maps (embed and directions links) | Showing the location | Visitor IP address and browser details when the map loads | Mention in privacy policy |
| WhatsApp (`wa.me` links) | Opens WhatsApp chat — only if enabled | Message text typed by the visitor | Enabled only after confirmation |
| schema.org | Structured data (no runtime calls) | None | None |

## 4. Integrations **not** built yet

These are intentionally absent. The owner should decide whether they are needed before launch:

- Email notification of new enquiries (SMTP credentials would be needed).
- Google Analytics or any analytics script.
- Payment gateway (none is needed for quotations).
- SMS notifications.
- CRM export.
- Automatic off-site backups (currently manual download).

## 5. Rotation and revocation checklist

- After a staff member leaves: disable their account (users API: `active` set to false), delete that user's rows from the `sessions` table to end existing sessions, and check the audit log.
- After any suspected compromise: change the owner password, delete all rows from the `sessions` table (ends every session), review the audit log, and check user accounts for unknown entries.
- Two-factor reset for another user: there is no admin reset endpoint yet. Until one is added, the owner must disable the account and create a new one, or reset the database as a last resort (outstanding item).
- Yearly: renew the domain, certificate and hosting; rotate the owner password.
