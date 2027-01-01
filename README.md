# Matloane and Lucas Construction (Pty) Ltd — website

Static website plus a small Python backend (enquiries, admin panel, backups).

## Run locally

```bash
pip install -r requirements.txt
python3 build.py                      # builds dist/
MLC_OWNER_PASSWORD='choose-a-long-passphrase' python3 server/app.py
```

Open http://127.0.0.1:8000/ (site) and http://127.0.0.1:8000/admin.html (admin).

Tests: `cd server && python3 -m pytest tests -q` (after `pip install pytest`).

## Deploy

See `docs/DEPLOY-GITHUB-RENDER.md`.

Documentation is in `docs/`.
