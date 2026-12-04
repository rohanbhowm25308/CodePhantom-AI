# CODEPHANTOM AI — GitHub → Render deployment guide

This ZIP is **source code ready to push**. Uploading the ZIP itself as one file in GitHub will **not** deploy the application. **Extract it, then put the contents directly at the root of the repository.**

## Step 1 — Push clean source to GitHub

1. Create a repository named `CODEPHANTOM-AI` on GitHub.
2. Extract the ZIP and open the extracted folder containing `app.py`, `render.yaml`, `requirements.txt`, `static/`, and `templates/`.
3. Upload those **files and folders directly** to the GitHub repository's root, then commit them. Do not nest another project folder inside the repo.
4. **Never upload** `.env`, `.secret_key`, `codephantom.db`, any `*.db` file, a `venv` directory, or private credentials. The `.gitignore` already excludes them.
5. You can alternatively push with Git from inside the extracted folder:

   ```bash
   git init
   git add .
   git commit -m "Prepare CODEPHANTOM AI for Render"
   git branch -M main
   git remote add origin https://github.com/YOUR_USERNAME/CODEPHANTOM-AI.git
   git push -u origin main
   ```

## Step 2 — Create Render service

**Blueprint route (recommended):** Go to the [Render dashboard](https://dashboard.render.com/), select **New → Blueprint**, connect your GitHub repository, and use the checked-in `render.yaml`. Render will set up the Python web service and generate `SECRET_KEY` and `METRICS_TOKEN`. Enter your `GROQ_API_KEY` when prompted (needed for AI and voice).

**Manual Web Service route:** Select **New → Web Service**, connect the repository, set language **Python 3**, and use these settings:

| Render setting | Value |
|---|---|
| Root directory | Leave blank (repo root) |
| Build command | `pip install --no-cache-dir -r requirements.txt` |
| Start command | `gunicorn --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 120 --access-logfile - --error-logfile - app:app` |
| Health check | `/healthz` |
| Runtime Python version | `.python-version` selects Python 3.12 |
| `APP_ENV` | `production` |
| `TRUST_PROXY` | `1` |
| `LOCAL_RUN` | `0` (the code also blocks local execution in production) |
| `SECRET_KEY` | Generate a long, random secret and store it **only** in Render Environment |
| `GROQ_API_KEY` | Your real Groq key in Render Environment |

**Do not use `python app.py` as the Render start command.** Gunicorn is the correct production web server for this Flask application.

Verify `https://YOUR-SERVICE.onrender.com/healthz` returns `ok`. Open the base URL and check that the Sign In page appears. If Groq is not configured, login still works, but AI/voice responses cannot work.

## Step 3 — Google sign-in (optional)

Create a Google OAuth client of type **Web application**. In Google Cloud Console add the **authorized redirect URI**:

`https://YOUR-SERVICE.onrender.com/auth/google/callback`

Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` in Render Environment. Either set `GOOGLE_REDIRECT_URI` to the exact HTTPS URL above, or leave it **unset** so Flask derives the callback URL from the HTTPS request behind Render's trusted proxy. **Do not copy the localhost redirect into Render.**

For localhost development, set the callback in Google Console and `.env` to `http://127.0.0.1:5000/auth/google/callback`.

## Step 4 — Understand the database choice before sharing the site

The included `render.yaml` selects **plan: free** to avoid incurring charges. It uses the app's SQLite database on an **ephemeral filesystem**. **This means users, passwords, snippets, saved Projects and snapshots are NOT durable:** the data can disappear when Render spins down, restarts, or redeploys the service.

For durable SQLite storage:

1. Upgrade to a **paid** Render Web Service plan that supports persistent disks.
2. Attach a persistent disk mounted at `/var/data` (create it in Render's Disks settings).
3. Set `DATABASE_PATH=/var/data/codephantom.db` in Render Environment.
4. Keep the service at **one instance**, because the SQLite disk cannot be shared between Render instances. Back up the DB; a disk is not a managed database.
5. Redeploy and verify registrations survive a redeploy.

Adding a disk doesn't recover accounts created on the ephemeral free service. If you need scalable persistence, a proper PostgreSQL migration is a separate change; the included app uses SQLite and does **not** support `DATABASE_URL` directly.

## Step 5 — Enable code execution if you need it

On Render's native Python Web Service, the project's Docker runner is unavailable and the local subprocess runner is intentionally disabled. Therefore **Code & Run, Trace, real tests, and execution-backed Practice/Time Machine checks will display unavailable** unless you configure a trusted externally hosted [Judge0](https://github.com/judge0/judge0) service.

If you operate or subscribe to such a service, set `JUDGE0_URL=https://...` and, if needed, `JUDGE0_TOKEN` in Render Environment. The provider must support the required Judge0 API and synchronous `wait=true` requests. Never expose an unprotected code executor to the public internet. This integration only supports **single-file execution** on Judge0; multi-file runs still need the separate Docker runner locally.

## Step 6 — Microphone / voice

Render serves the site over HTTPS, which permits browser microphone requests. The server sends a same-origin microphone policy. In Edge/Chrome, open the site info icon → Site permissions → **Microphone → Allow**. A Groq key is required for `/api/transcribe`; speech recognition is a paid or rate-limited external API depending on the provider plan.

## Step 7 — Verify after every deploy

- `/healthz` returns `ok` (does not require sign-in).
- Opening `/` while logged out redirects to `/login`.
- Registration, login, logout, and refresh work. Free-plan user data is ephemeral.
- The workspace loads its styles, animation frames, and toolbar.
- The microphone permission prompt appears; test a short phrase with a valid Groq key.
- `/api/run/status` (while logged in) reports whether an executor is enabled. Without Judge0, the run button should be unavailable, not allowed to execute untrusted code on Render.
- Check Render logs for startup failures or missing environment variables.

## Troubleshooting

| Symptom | What to check |
|---|---|
| Build fails | Python 3.12, `pip install -r requirements.txt`, Render build logs |
| App won't start | `SECRET_KEY` missing, incorrect start command, disk mount/path permission |
| Sign-in data disappears | Expected on Free Render; use persistent storage on paid plan |
| Google sign-in fails | OAuth client settings, exact HTTPS callback URL, valid credentials |
| AI says key missing | Set `GROQ_API_KEY` in Render Environment |
| Code & Run unavailable | Expected unless external Judge0 is configured |
| Microphone blocked | HTTPS, browser permission, OS microphone access, Groq key |
| ZIP upload gets 413 | File ZIP >25 MB (plus request overhead), oversized other requests, or reverse proxy setting |

**Official docs:** [Deploy Flask](https://render.com/docs/deploy-flask), [Blueprints](https://render.com/docs/blueprint-spec), [Free limitations](https://render.com/docs/free), [Persistent disks](https://render.com/docs/disks).
