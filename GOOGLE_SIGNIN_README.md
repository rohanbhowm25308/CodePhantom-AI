# Google Sign-In — CODEPHANTOM AI

The original Google "G" button is the same width and height as ENTER WORKSPACE, and its icon + text sit slightly farther to the right. Both Sign In and Sign Up use the identical button.

## Why a disabled button may appear

The server shows a disabled "Continue with Google" button when either `GOOGLE_CLIENT_ID` or `GOOGLE_CLIENT_SECRET` is missing. In previous ZIPs, `.env` contained empty placeholder values. If you extracted that ZIP over your configured project, it may have replaced your working `.env`.

**This ZIP intentionally does not include `.env`** so extraction will not overwrite your existing private credentials. It still includes `.env.example`. If you don't have a `.env`, copy `.env.example` to `.env` and enter your credentials locally; never commit `.env` to GitHub.

```
GOOGLE_CLIENT_ID=your_client_id
GOOGLE_CLIENT_SECRET=your_new_client_secret
GOOGLE_REDIRECT_URI=http://127.0.0.1:5000/auth/google/callback
```

On Render, set `GOOGLE_REDIRECT_URI` to `https://codephantom-ai.onrender.com/auth/google/callback`, and add all three variables in Render Environment. Use a newly rotated secret; earlier screenshots exposed real credentials.

The sign-in link remains `/auth/google`; neither the Flask OAuth endpoints nor any other features were modified. Browser-based tests cover both form states and alignment, but an actual Google login requires your own configured account and credentials.
