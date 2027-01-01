# Put the website on GitHub, then run it on Render

You need: a GitHub account (github.com), a Render account (render.com), and the zip file `matloane-lucas-construction-website.zip`.

## Part 1 — Upload to GitHub

**Option A: no tools needed (web upload)**

1. Unzip the file on your computer. You should see `build.py`, `render.yaml`, `requirements.txt`, `server/`, `site/`, `docs/`.
2. On github.com click **+ → New repository**. Name it `matloane-lucas-construction`. Choose **Private**. Do **not** tick "Add a README". Click **Create repository**.
3. On the empty repository page click **uploading an existing file**. Drag the *contents* of the unzipped folder (not the folder itself) into the page. Wait for the upload to finish.
4. Scroll down, type a short message such as "Initial website", and click **Commit changes**.

**Option B: command line**

```bash
cd matloane-lucas-construction        # the unzipped folder
git init -b main
git add .
git commit -m "Initial website"
git remote add origin https://github.com/YOUR-USERNAME/matloane-lucas-construction.git
git push -u origin main
```

The `.gitignore` file keeps the database, uploads and built `dist/` folder out of GitHub. Never commit real customer data.

## Part 2 — Deploy on Render

1. On render.com sign in with GitHub.
2. Click **New → Blueprint**. Choose your `matloane-lucas-construction` repository. Render reads `render.yaml` and proposes one web service named `matloane-lucas-construction` with a 1 GB disk at `/var/data`.
3. Render asks for `MLC_OWNER_PASSWORD`. Enter a long passphrase (at least 12 characters, letters and numbers). This is the password for the first owner account. Keep it in a password manager.
4. Click **Apply**. The first deploy takes a few minutes. Watch the logs for `Done. 23 pages written` and `listening on 0.0.0.0`.
5. When the status shows **Live**, open the URL Render shows (for example `https://matloane-lucas-construction.onrender.com`).
6. Open `/admin.html`, sign in as `owner` with your passphrase. The first sign-in asks you to change the password under **My Account**. Then turn on two-factor authentication there.

**Plan note:** the persistent disk needs a paid instance type, which `render.yaml` sets to `starter`. Without a disk, enquiries and settings are lost whenever Render restarts or redeploys the service.

## Part 3 — Updating the site later

- Edit the files on your computer, or edit through GitHub (open a file, pencil icon, commit).
- Every commit to `main` makes Render redeploy automatically.
- Content changes made in the admin panel (projects, FAQs, services, settings) are stored on the Render disk. After changing them, click **Rebuild site** in the admin panel so the public pages update.

## Part 4 — Before you share the link

- Sign in to the admin panel and change the owner password.
- Turn on two-factor authentication for every admin account.
- Read `docs/OWNER-INFORMATION-REQUIRED.md` and fill in the items marked "Before launch".
- Check the site on a phone and on a computer, in both Light and Dark mode.

## Troubleshooting

| Problem | Fix |
|---|---|
| Build fails on `pip install` | Check `requirements.txt` is at the top of the repository |
| Page says "Service Unavailable" | Open the Render logs; the start command is `python3 build.py && python3 server/app.py` |
| Login says "Too many attempts" | Wait 15 minutes |
| Admin changes do not appear on the public site | Click **Rebuild site** in the admin panel |
| Changed `MLC_OWNER_PASSWORD` but login still fails | The owner account is created only once. Change the password under My Account, or delete the disk contents to start fresh (this deletes all data) |
