# CODEPHANTOM AI

**Ask. Code. Debug. Execute. Evolve.**

CODEPHANTOM AI is an AI-powered developer workspace built with Flask, Groq, HTML/CSS/JavaScript, Monaco, and SQLite. It includes streamed coding assistance, program explanations, debugging and refactoring workflows, a code editor, Practice, multi-file Projects, Time Machine, Codebase X-Ray, Mission Mode, security-related Labs, evidence tagging, and an animated black-and-red sign-in experience.

> **Deployment note:** This project can be **hosted** on Render, but not every feature is automatically available on the free plan. AI and voice require a valid Groq key. Code execution requires an external isolated execution service (JDoodle or Judge0) (Render native Python web services cannot use the project's local Docker runner). Persistent accounts, snippets, and project history require persistent storage; the included Render free-plan demo uses ephemeral SQLite, which **loses saved data on restarts and redeploys**.

## Quick start (local development)

Python 3.12 is recommended.

```bash
python -m venv .venv
# macOS / Linux: source .venv/bin/activate
# Windows (PowerShell): .venv\Scripts\Activate.ps1
pip install -r requirements.txt
# Copy .env.example to .env, add GROQ_API_KEY if you want AI/voice
python app.py
```

Open `http://127.0.0.1:5000`. Email/password sign-in works locally without Google or Groq keys. `.env` and the SQLite database are deliberately excluded from GitHub. Never commit your real API keys, Google OAuth credentials, `SECRET_KEY`, or users' data.

## GitHub + Render deployment

See **[DEPLOY_RENDER.md](DEPLOY_RENDER.md)** for step-by-step GitHub/Render setup, Blueprint deployment, production secrets, Google OAuth, storage, and feature availability.

**Repository files are at the repository root** (do not upload an enclosing `codephantom/` folder). The included `render.yaml`, `.python-version`, and `requirements.txt` are ready for Render's Python runtime.

- Build: `pip install --no-cache-dir -r requirements.txt`
- Start: `gunicorn --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 120 --access-logfile - --error-logfile - app:app`
- Health: `/healthz`
- Required production settings: `APP_ENV=production`, `SECRET_KEY` (Render Blueprint generates it), `GROQ_API_KEY` for AI/voice, `TRUST_PROXY=1`, `LOCAL_RUN=0`.

## Features and configuration

| Feature | Configuration / notes |
|---|---|
| Animated Sign In / Sign Up | Email/password accounts use SQLite, with optional Google OAuth |
| AI coding modes / streamed answers | `GROQ_API_KEY`; Groq availability and model access are external |
| Voice transcription | `GROQ_API_KEY`, browser microphone permission, HTTPS on Render |
| Code & Run / tests / Trace | Docker sandbox **locally**, or JDoodle (`JDOODLE_CLIENT_ID`, `JDOODLE_CLIENT_SECRET`) for the 16 mapped languages; Judge0 remains optional |
| Projects / Codebase X-Ray | ZIP upload (up to 25 MB ZIP with internal source quotas), GitHub import, source indexing |
| Time Machine / Mission Mode | Save snapshots, propose changes, verify via recorded tests when an executor is available |
| Practice / Labs | Some tasks require Groq and/or a functioning isolated code runner |
| Saved snippets / projects / login | SQLite; use a paid Render persistent disk for durable data |
| Request quotas | Per-worker memory by default; set `REDIS_URL` for shared limits when scaling |
| Monitoring | `/healthz`; set `METRICS_TOKEN` to authorize `/api/metrics` |

### Security notes

- On Render/production the **local subprocess code runner is always disabled**, even if `LOCAL_RUN=1` is mistakenly set. Untrusted code must run in an isolated execution service.
- The global request cap accommodates project ZIP uploads; ordinary requests and voice clips retain a 3 MiB limit. Internal project-file extraction is independently bounded.
- `SECRET_KEY` must be configured in production. SQLite session epochs prevent old sign-in cookies from accidentally identifying a new account when an ephemeral database is recreated.
- The app does not ask users for their Gmail passwords; Google login uses OAuth.
- Camera and geolocation permissions remain blocked; microphone access is allowed only for this site's origin.

## Technical components

- **Backend:** `app.py`, `login.py`, `accounts.py`, `groq_client.py`, `sandbox.py`, `practice.py`, `projects.py`, `labs.py`, `tracer.py`, `xray.py`, `deps.py`.
- **Hosted code runner:** JDoodle free compiler API; configure `RUN_BACKEND=jdoodle`, `JDOODLE_CLIENT_ID`, and `JDOODLE_CLIENT_SECRET` in Render Environment.
- **Frontend:** `templates/`, `static/` (JavaScript, CSS and animation frames).
- **Deployment:** `requirements.txt`, `render.yaml`, `.python-version`, `Procfile`, `.env.example`, `.gitignore`.
- **Testing:** `python -m unittest discover -s tests -v` (framework integration tests run if Flask dependencies are available).

## Feature limitations

1. The bundled Flask server is not a full production-scale coding execution platform. Native Render web services cannot run the local Docker/subprocess sandbox. Configure JDoodle for remote execution; the free API has 20 shared credits/day. Provider runtimes and quotas may change. **Multi-file execution via remote providers is not implemented**.
2. The Free Render instance's filesystem is temporary. When its SQLite database disappears, registrations, saved snippets, projects, snapshots and Practice progress stored on the server disappear too. For real users, use a paid persistent disk mounted at `/var/data` and `DATABASE_PATH=/var/data/codephantom.db`, or migrate the data layer to a managed database.
3. Google login requires separate OAuth consent configuration and an HTTPS redirect URI for the deployed domain.
4. AI predictions are not verified test results. Observed outputs depend on a functioning execution backend.

See [LOGIN_SETUP.md](LOGIN_SETUP.md) for authentication setup and [SECURITY.md](SECURITY.md) for deployment considerations.

### Toolbar and remote execution update

The **Simple Editor** button now switches between Monaco and the textarea editor. Run and Run Tests display useful configuration errors when no code runner is available. Remote Judge0 execution now uses asynchronous submissions and polls for results instead of requiring `wait=true`. JDoodle is the recommended free-plan runner; see [DEPLOY_RENDER.md](DEPLOY_RENDER.md) and [JDOODLE_SETUP.md](JDOODLE_SETUP.md) for setup, quotas and limitations.
