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

## Step 5 — Enable all 16 language runners

On Render's native Python Web Service, the project's local Docker and subprocess runners are intentionally unavailable. To run C, C++, Java, C#, Go, Rust, PHP, Ruby, Swift, Kotlin, SQL, R, TypeScript, Python, JavaScript and Bash, connect an isolated Judge0 provider.

**Recommended: Judge0 Extra CE on RapidAPI**

1. Open the [Judge0 Extra CE RapidAPI page](https://rapidapi.com/judge0-official/api/judge0-extra-ce) and subscribe to a plan that fits your testing volume. Check the current quota and price before selecting a plan; provider limits can change.
2. Copy your RapidAPI application key from the RapidAPI dashboard.
3. In Render → CodePhantom-AI → Environment, add:

   | Key | Value |
   |---|---|
   | `JUDGE0_URL` | `https://judge0-extra-ce.p.rapidapi.com` |
   | `JUDGE0_RAPIDAPI_HOST` | `judge0-extra-ce.p.rapidapi.com` |
   | `JUDGE0_RAPIDAPI_KEY` | Your private RapidAPI key |

4. Save and redeploy. The `/api/run/status` endpoint should then report the Judge0 backend and the languages supported by the provider.
5. Test each language with a small program before relying on it. If the provider plan or runtime list does not include a language, CODEPHANTOM AI will show the provider's error rather than claiming the code ran.

For local development, put the same three values in your untracked `.env` file. If you run your own Judge0 instance, set `JUDGE0_URL` to its base URL and use `JUDGE0_TOKEN` if that instance requires it instead of RapidAPI credentials.

The app submits code to Judge0 and polls the returned submission token; it does not rely on the optional `wait=true` behavior. Judge0 provides isolated compilation/execution and resource limits. This integration supports **single-file execution**; multi-file project execution still needs a separately configured sandbox workflow. Never expose an unprotected code executor to the public internet.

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

## Code & Run toolbar after this update

- **Run / Run tests:** use the configured execution backend. If Judge0 is not configured, the buttons show a useful explanation instead of silently doing nothing. Test cases require expected output and input fields.
- **Trace:** executes Python's instrumented program (Python only) through the active code runner; a working provider is required on Render.
- **AI tests:** calls Groq using `GROQ_API_KEY`; model output is suggested tests, not proof they pass.
- **Save / Snippets:** save and manage code snippets; user must be signed in, and Render's free ephemeral database will not preserve them reliably across redeploys.
- **Full screen:** expands the editor pane; escape or the exit button returns to the normal workspace.
- **Simple editor:** toggles between Monaco and a plain text editor. Changes are synchronized on switching.

These controls are included and their event handlers are wired, but **Google OAuth, Groq, Judge0, and persistent database behavior must be tested with your real credentials/services.** The ZIP contains no live secrets.
