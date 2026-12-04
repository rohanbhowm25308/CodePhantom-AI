"""Mandatory login integration for the existing CODEPHANTOM Flask app."""
import os, secrets, hmac, time
import requests
from flask import Blueprint, request, session, redirect, render_template, jsonify, url_for
from werkzeug.security import generate_password_hash
import accounts

bp = Blueprint('login_page', __name__)

def install(app):
    with accounts.connect() as c:
        c.execute('CREATE TABLE IF NOT EXISTS google_identities (sub TEXT PRIMARY KEY, user_id INTEGER UNIQUE NOT NULL)')
    app.register_blueprint(bp)
    @app.before_request
    def require_login():
        if request.endpoint in ('static', 'healthz', 'metrics', 'login_page.page', 'login_page.google', 'login_page.callback', 'accounts.login', 'accounts.register', 'accounts.me', 'accounts.logout'):
            return
        if accounts.uid() and accounts.db().execute('SELECT id FROM users WHERE id=?', (accounts.uid(),)).fetchone():
            return
        if request.path.startswith('/api/'):
            return jsonify(error='Sign in required.'), 401
        return redirect(url_for('login_page.page'))

@bp.get('/login')
def page():
    if accounts.uid() and accounts.db().execute('SELECT id FROM users WHERE id=?', (accounts.uid(),)).fetchone():
        return redirect('/')
    return render_template('login.html', google_enabled=bool(os.getenv('GOOGLE_CLIENT_ID') and os.getenv('GOOGLE_CLIENT_SECRET')), error=request.args.get('error') == 'google')

def callback_url():
    return os.getenv('GOOGLE_REDIRECT_URI') or url_for('login_page.callback', _external=True)

@bp.get('/auth/google')
def google():
    from urllib.parse import urlencode
    if not os.getenv('GOOGLE_CLIENT_ID') or not os.getenv('GOOGLE_CLIENT_SECRET'):
        return redirect('/login?error=google')
    state = secrets.token_urlsafe(32)
    session['google_state'] = state
    return redirect('https://accounts.google.com/o/oauth2/v2/auth?' + urlencode(dict(client_id=os.environ['GOOGLE_CLIENT_ID'], redirect_uri=callback_url(), response_type='code', scope='openid email', state=state, prompt='select_account')))

@bp.get('/auth/google/callback')
def callback():
    state = session.pop('google_state', '')
    submitted_state = request.args.get('state', '')
    if not state or not hmac.compare_digest(state.encode('utf-8'), submitted_state.encode('utf-8')) or not request.args.get('code'):
        return redirect('/login?error=google')
    try:
        r = requests.post('https://oauth2.googleapis.com/token', data=dict(code=request.args['code'], client_id=os.environ['GOOGLE_CLIENT_ID'], client_secret=os.environ['GOOGLE_CLIENT_SECRET'], redirect_uri=callback_url(), grant_type='authorization_code'), timeout=15)
        r.raise_for_status()
        r = requests.get('https://openidconnect.googleapis.com/v1/userinfo', headers={'Authorization': 'Bearer ' + r.json()['access_token']}, timeout=15)
        r.raise_for_status(); info = r.json()
        email = info['email'].strip().lower(); sub = info['sub']
        if info.get('email_verified') is not True or not accounts.EMAIL.match(email):
            raise ValueError('Unverified email')
        with accounts.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            row = c.execute('SELECT user_id FROM google_identities WHERE sub=?', (sub,)).fetchone()
            if row:
                uid = row['user_id']
            else:
                # Never silently link an existing password account.
                if c.execute('SELECT id FROM users WHERE email=?', (email,)).fetchone():
                    return redirect('/login?error=google')
                uid = c.execute('INSERT INTO users(email,pw,created) VALUES(?,?,?)', (email, generate_password_hash(secrets.token_urlsafe(48)), time.time())).lastrowid
                c.execute('INSERT INTO google_identities VALUES(?,?)', (sub, uid))
        session.clear(); session['uid'] = uid; session['db_epoch'] = accounts.session_epoch()
        return redirect('/')
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return redirect('/login?error=google')
