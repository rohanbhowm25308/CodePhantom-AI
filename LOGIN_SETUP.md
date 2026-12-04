# CODEPHANTOM AI — complete project with integrated login

This package combines your final CODEPHANTOM project with the login files supplied in this conversation. All application modules, editor tools, Projects and Labs code, and the original animation frames are included.

## What happens when the site opens

- Signed-out visitors are redirected to `/login` before entering the workspace.
- New users choose **Sign up**, enter an email, and create a CODEPHANTOM password.
- Existing users sign in with their CODEPHANTOM email and password.
- Google sign-in becomes available when the OAuth settings below are configured.
- Successful authentication opens the existing CODEPHANTOM workspace.
- The former sidebar account section and sign-in modal are removed.
- To sign out, open the command palette with **Ctrl+K**, search **Sign out**, and select it. The palette button also works on touch devices.

Users create a password for CODEPHANTOM; the app does not ask for their Gmail password.

## Updating your existing installation

Keep a backup of your current project before replacing files. Preserve your own `.env`, `codephantom.db` (or the database configured in `DATABASE_PATH`), and `.secret_key`. They contain your settings, existing accounts/data, and session-signing key and are intentionally not included in this distributable ZIP.

The package contains `.env.example` with empty credential settings. Add the Google variables below to your existing `.env`. Do not replace your existing database with an empty one. The Google identity table is added automatically without replacing existing account or snippet tables.

## Fresh local setup on Windows

Extract the archive, open the `codephantom` folder, and run these commands in Command Prompt:

```bat
python -m venv venv
venv\Scripts\activate
python -m pip install -r requirements.txt
copy .env.example .env
python app.py
```

Edit `.env` with your own settings before using external services. If `.env` already exists, keep it instead of running the copy command. Open **http://127.0.0.1:5000** after starting the app. The application creates its SQLite tables on startup.

On macOS/Linux, activate the environment with `source venv/bin/activate` and use `cp .env.example .env` for a fresh installation.

Email/password registration and login do not require a Groq key or Google credentials. The AI tools need your existing Groq configuration. Code execution retains the existing Docker/Judge0 configuration described in `README.md`.

## Google sign-in settings

Use a Google OAuth client for a **Web application** and register this exact authorized redirect URI for local use:

```text
http://127.0.0.1:5000/auth/google/callback
```

Add your own values to `.env`:

```dotenv
GOOGLE_CLIENT_ID=your_client_id
GOOGLE_CLIENT_SECRET=your_client_secret
GOOGLE_REDIRECT_URI=http://127.0.0.1:5000/auth/google/callback
```

Restart Flask after updating these settings. Use the same host in your browser and redirect URI: `localhost` and `127.0.0.1` are different hosts for cookies. For a deployed site, configure the HTTPS version of your own callback URL in both Google and `GOOGLE_REDIRECT_URI`, set `APP_ENV=production`, and retain a private, stable `SECRET_KEY`.

Without client credentials, the Google button displays its unconfigured state. Google-created accounts use Google sign-in. An email already registered with a CODEPHANTOM password must continue using that password; this version deliberately does not silently merge an existing account with a Google identity.

## Verification for this package

In an earlier assembly, eleven automated authentication integration tests passed against the Flask application, covering registration, password hashing, sign-in, wrong-password rejection, logout, session checks, dashboard redirects, protected application APIs, duplicate/invalid registration, request-header checks, monitoring-token access, and Google callback behavior.

The Google tests used simulated provider responses, including first/returning sign-ins, invalid or replayed state, unverified email, and existing-email handling. A live Google sign-in still requires your credentials and a browser test on your configured domain.

Python and JavaScript source syntax and the presence of local page assets were checked. Browser visual testing could not run in the packaging environment because its Chromium executable was unavailable. The existing AI tools and execution backends were not exercised with live credentials during this authentication update.

The archive excludes private credentials, personal databases, Git internals, virtual environments, and generated caches. It contains the complete application source and its bundled assets.


### Code editor caret and light-mode toolbar (2 December 2026)

In Code & Run, click the editor and type `Rohan`, then use Backspace, arrow keys,
Enter, and mouse clicks. The red insertion caret should appear at the selected
text position, not at the start of the line. Switch Theme to light mode and verify
Evidence, Ctrl K, Split, Theme, Motion, and the Ask AI actions remain readable.
If an older build is cached, press Ctrl + Shift + R in your browser.

## Render deployment

For GitHub and Render deployment of this version, follow [DEPLOY_RENDER.md](DEPLOY_RENDER.md). Free Render services do not preserve SQLite data between restarts. The production local-code runner is intentionally disabled; install a separate isolated Judge0 service to enable remotely executed code.
