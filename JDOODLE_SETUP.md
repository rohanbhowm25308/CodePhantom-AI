# CODEPHANTOM AI — JDoodle free compiler API

This update adds the JDoodle single-file REST execution provider. It does not change the login interface, OAuth routes, dashboard CSS, microphone, or your existing secret values. Use the latest project files and keep your own local `.env` separately. The distribution deliberately includes only `.env.example`.

## 1. Get credentials

At https://www.jdoodle.com/subscribe-api, use the free API plan (20 credits/day in the account screenshot). Generate a client ID and secret. If they have been shared in a screenshot, use Refresh keys and copy the new values privately. Do not share or commit them.

## 2. Configure your existing Render service

In CodePhantom-AI > Environment, add the following three variables. Replace the placeholder values with your own private credentials.

| Key | Value |
|---|---|
| RUN_BACKEND | jdoodle |
| JDOODLE_CLIENT_ID | your current JDoodle client ID |
| JDOODLE_CLIENT_SECRET | your current JDoodle client secret |

Do not remove `GROQ_API_KEY`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`, `SECRET_KEY`, `APP_ENV` or `TRUST_PROXY`. Keep `APP_ENV=production` and local execution disabled. You may remove unused Judge0 credentials. The explicit JDoodle selection never falls back to a potentially paid provider.

Push this updated source to your existing GitHub repository (not your private `.env`). If you previously cloned the correct repository, copy only the changed project files into that clone, verify the remote, review staged files, commit and push to `main`. An existing Render service needs the manual environment update even if `render.yaml` changes. Save, rebuild and deploy.

For local testing, add the same three variables to your existing `.env`, keeping its existing local Google callback. Restart Flask. If you want local-only development without spending credits, remove the JDoodle credentials from the local environment and use `RUN_BACKEND=auto`; never enable the unisolated local runner on a public host.

## 3. Smoke test

After deployment is live, sign in and open `/api/run/status`. It should report backend `jdoodle` and 16 mapped languages when both credentials are present. This status is a configuration check, not an external connectivity test. Open Code & Run, choose Python, run `print(10 + 20)`, and check for 30. Then test C++, Java, and the other languages as your daily quota permits.

JDoodle's REST API may return combined program/compiler output even on a failed program, with statusCode 200. If it does not supply an explicit exit or success flag, CODEPHANTOM AI labels the result "Output received — exit status not reported". I/O tests may compare a nonempty observed output against the expected output. Silent/assertion-only tests, auto-verification of reference solutions, and recording successful project baselines still require affirmative success metadata; those workflows may need a richer execution provider. Trace is Python only and requires a complete trace payload. Full multi-file remote execution is not implemented; compiled project execution retains the existing entry-file-only behavior.

Every normal run uses one credit; running several test cases can use several credits. All users share the 20 daily free credits, which reset at 00:00 UTC (05:30 IST). Keep the free plan if you need zero cost. No retry or paid fallback is made by this adapter. No outbound code-network flag or paid multi-file option is requested. Submitted code and stdin go to JDoodle: do not send confidential source or secret keys.

## Language mapping

The pinned `versionIndex` values select recent versions listed by the provider (rather than a release number). Provider catalogs change; if a runtime version is rejected, verify the current index and set `JDOODLE_VERSION_<LANGUAGE_CODE>` in Environment (for example `JDOODLE_VERSION_PYTHON3=6`). Live language execution is not validated without your refreshed credentials. The included tests use mock provider responses.

Official references:
- https://www.jdoodle.com/compiler-api
- https://www.jdoodle.com/docs/for-builders/run-code-from-your-backend
- https://www.jdoodle.com/docs/api/errors
- https://www.jdoodle.com/docs/reference/languages

## Changed source files

- `sandbox.py`: JDoodle adapter and backend selection, output matching
- `app.py`, `projects.py`, `labs.py`: observed I/O output comparison
- `static/arena.js`, `static/features.js`: configuration/error messages and output status
- `render.yaml`, `.env.example`: optional configuration
- Documentation and `tests/test_jdoodle_flow.py`

Run offline checks with `python -m unittest discover -s tests -v`. Flask integration checks require installed dependencies. Never paste live keys into tests or screenshots.
