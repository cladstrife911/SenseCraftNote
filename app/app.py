"""SenseCraftNote - share short messages on a SenseCraft e-ink display."""
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from functools import wraps
from zoneinfo import ZoneInfo

from flask import (Flask, abort, flash, g, jsonify, redirect, render_template,
                   request, session, url_for)
from markupsafe import escape
from werkzeug.security import check_password_hash, generate_password_hash

MAX_LEN = 120
DB_PATH = os.environ.get("DB_PATH", "/data/messages.db")
LOCAL_TZ = ZoneInfo(os.environ.get("TZ") or "Europe/Paris")
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "")
ENERGY_HUB_URL = os.environ.get("ENERGY_HUB_URL", "").rstrip("/")
ENERGY_HUB_TIMEOUT = 3  # seconds
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,40}$")
MIN_PASSWORD_LEN = 4

def load_secret_key():
    """Session signing key: SECRET_KEY if set, else a random key kept next to the
    database so every gunicorn worker shares it and sessions survive restarts."""
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = os.path.join(os.path.dirname(DB_PATH) or ".", "secret_key")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_hex(32))
    except FileExistsError:
        pass  # created earlier, or by another worker starting at the same time
    for _ in range(50):  # another worker may still be writing it
        with open(path) as f:
            key = f.read().strip()
        if key:
            return key
        time.sleep(0.05)
    raise RuntimeError(f"Empty secret key file: {path}")


app = Flask(__name__)
app.secret_key = load_secret_key()
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax")


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    with sqlite3.connect(DB_PATH) as db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS messages (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   text TEXT NOT NULL,
                   author TEXT,
                   created_at TEXT NOT NULL
               )"""
        )
        db.execute(
            """CREATE TABLE IF NOT EXISTS users (
                   id INTEGER PRIMARY KEY AUTOINCREMENT,
                   username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                   password_hash TEXT NOT NULL,
                   created_at TEXT NOT NULL
               )"""
        )


def now_utc():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def latest_message():
    return get_db().execute(
        "SELECT * FROM messages ORDER BY id DESC LIMIT 1"
    ).fetchone()


def save_message(text, author):
    text = (text or "").strip()
    author = (author or "").strip()[:40] or None
    if not text:
        raise ValueError("Message is empty.")
    if len(text) > MAX_LEN:
        raise ValueError(f"Message exceeds {MAX_LEN} characters.")
    db = get_db()
    db.execute(
        "INSERT INTO messages (text, author, created_at) VALUES (?, ?, ?)",
        (text, author, now_utc()),
    )
    db.commit()


def to_dict(row):
    return dict(row) if row else None


# --- Sessions, CSRF and user authentication --------------------------------

# Compared against when a username doesn't exist, so a failed login takes the
# same time whether or not the user exists.
_DUMMY_HASH = generate_password_hash(secrets.token_urlsafe(16))


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_urlsafe(32)
    return session["csrf"]


def csrf_ok():
    return hmac.compare_digest(request.form.get("csrf", ""), session.get("csrf", ""))


app.jinja_env.globals["csrf_token"] = csrf_token


def password_fingerprint(password_hash):
    # Stored in the session so that changing a user's password signs them out.
    return hashlib.sha256(password_hash.encode()).hexdigest()[:16]


def authenticate(username, password):
    """Return the user row if the credentials are valid, else None."""
    row = get_db().execute(
        "SELECT * FROM users WHERE username = ?", ((username or "").strip(),)
    ).fetchone()
    if not check_password_hash(row["password_hash"] if row else _DUMMY_HASH, password or ""):
        return None
    return row


def current_user():
    """The signed-in user, or None if absent, deleted or their password changed."""
    if "user" not in g:
        g.user = None
        uid = session.get("user_id")
        if uid is not None:
            row = get_db().execute("SELECT * FROM users WHERE id = ?", (uid,)).fetchone()
            if row and session.get("user_pw") == password_fingerprint(row["password_hash"]):
                g.user = row
    return g.user


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if current_user() is None:
            return redirect(url_for("login", next=request.path))
        if request.method == "POST" and not csrf_ok():
            abort(400)
        return view(*args, **kwargs)
    return wrapper


@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        user = authenticate(request.form.get("username"), request.form.get("password"))
        if user:
            session["user_id"] = user["id"]
            session["user_pw"] = password_fingerprint(user["password_hash"])
            nxt = request.args.get("next", "")
            # Only follow local paths, never another site.
            return redirect(nxt if nxt.startswith("/") and not nxt.startswith("//") else url_for("index"))
        error = "Invalid username or password."
    no_users = get_db().execute("SELECT 1 FROM users LIMIT 1").fetchone() is None
    return render_template("login.html", error=error, no_users=no_users)


@app.route("/logout", methods=["POST"])
@login_required
def logout():
    session.pop("user_id", None)
    session.pop("user_pw", None)
    return redirect(url_for("login"))


@app.route("/", methods=["GET", "POST"])
@login_required
def index():
    error = None
    if request.method == "POST":
        try:
            save_message(request.form.get("text"), current_user()["username"])
            return redirect(url_for("index", sent=1))
        except ValueError as e:
            error = str(e)
    history = get_db().execute(
        "SELECT * FROM messages ORDER BY id DESC LIMIT 10"
    ).fetchall()
    return render_template(
        "index.html",
        history=history,
        max_len=MAX_LEN,
        error=error,
        sent=request.args.get("sent"),
        user=current_user(),
    )


@app.route("/display")
def display():
    """800x480 black & white page meant to be rendered on the e-ink canvas."""
    return render_template("display.html", msg=latest_message())


@app.route("/api/latest")
def api_latest():
    """Latest message in the same shape as https://zenquotes.io/api/today,
    so it can be bound to a SenseCraft canvas element like a quote:
    [{"q": <message>, "a": <author>, "h": <html>}]"""
    msg = latest_message()
    text = msg["text"] if msg else "No message yet"
    author = (msg["author"] or "") if msg else ""
    date, time = local_date_time(msg["created_at"]) if msg else ("", "")
    html = f"<blockquote>&ldquo;{escape(text)}&rdquo; &mdash; <footer>{escape(author)}</footer></blockquote>"
    return jsonify([{"q": text, "a": author, "date": date, "time": time, "h": html}])


@app.route("/api/energy")
def api_energy():
    """Relay energy_hub's /api/sensecraft, so that energy_hub can stay on the local network.
    The caller's token is passed on and checked by energy_hub."""
    if not ENERGY_HUB_URL:
        abort(404)
    token = request.headers.get("Authorization", "")
    if not token.startswith("Bearer ") or not token[7:].strip():
        # Never ask without a token: energy_hub answers everybody if it has none configured
        return jsonify({"error": "Token required (Authorization: Bearer ...)."}), 401
    hub_request = urllib.request.Request(f"{ENERGY_HUB_URL}/api/sensecraft", headers={"Authorization": token})
    try:
        with urllib.request.urlopen(hub_request, timeout=ENERGY_HUB_TIMEOUT) as hub_response:
            data = json.load(hub_response)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            return jsonify({"error": "Invalid token."}), 401
        app.logger.warning("energy_hub answered %s", e.code)
        return jsonify({"error": "energy_hub error."}), 502
    except (OSError, ValueError) as e:
        app.logger.warning("energy_hub unavailable: %s", e)
        return jsonify({"error": "energy_hub unavailable."}), 502
    resp = jsonify(data)
    resp.headers["Cache-Control"] = "no-store"
    return resp


def local_date_time(iso_utc):
    """Convert a stored UTC timestamp to local ("dd/mm/yy", "hh:mm")."""
    dt = datetime.fromisoformat(iso_utc).astimezone(LOCAL_TZ)
    return dt.strftime("%d/%m/%y"), dt.strftime("%H:%M")


@app.after_request
def allow_cors(resp):
    # Lets the SenseCraft web editor preview the JSON endpoints from the browser.
    if request.path.startswith("/api/"):
        resp.headers["Access-Control-Allow-Origin"] = "*"
    if request.path == "/api/energy":
        resp.headers["Access-Control-Allow-Headers"] = "Authorization"
    return resp


@app.route("/api/messages", methods=["POST"])
def api_post():
    """Post a message as a user, authenticated with HTTP Basic auth."""
    auth = request.authorization
    user = authenticate(auth.username, auth.password) if auth and auth.type == "basic" else None
    if user is None:
        return (jsonify({"error": "Username and password required (HTTP Basic auth)."}), 401,
                {"WWW-Authenticate": 'Basic realm="SenseCraftNote"'})
    data = request.get_json(silent=True) or request.form
    try:
        save_message(data.get("text"), user["username"])
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify(to_dict(latest_message())), 201


# --- Admin: user management, enabled only when ADMIN_TOKEN is set -----------

def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not ADMIN_TOKEN:
            abort(404)
        if not session.get("admin") or session.get("admin_tok") != password_fingerprint(ADMIN_TOKEN):
            return redirect(url_for("admin_login"))
        if request.method == "POST" and not csrf_ok():
            abort(400)
        return view(*args, **kwargs)
    return wrapper


def check_user_fields(username, password, password_required):
    if not USERNAME_RE.match(username):
        raise ValueError("Username: 1-40 letters, digits, '.', '_' or '-'.")
    if (password or password_required) and len(password) < MIN_PASSWORD_LEN:
        raise ValueError(f"Password must be at least {MIN_PASSWORD_LEN} characters.")


@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if not ADMIN_TOKEN:
        abort(404)
    error = None
    if request.method == "POST":
        if hmac.compare_digest(request.form.get("token", "").encode(), ADMIN_TOKEN.encode()):
            session["admin"] = True
            # Bind the admin session to the current token: changing it signs admins out.
            session["admin_tok"] = password_fingerprint(ADMIN_TOKEN)
            return redirect(url_for("admin"))
        error = "Invalid token."
    return render_template("admin_login.html", error=error)


@app.route("/admin/logout", methods=["POST"])
@admin_required
def admin_logout():
    session.pop("admin", None)
    session.pop("admin_tok", None)
    return redirect(url_for("admin_login"))


@app.route("/admin")
@admin_required
def admin():
    users = get_db().execute(
        "SELECT id, username, created_at FROM users ORDER BY username"
    ).fetchall()
    return render_template("admin.html", users=users, csrf=csrf_token(),
                           min_password_len=MIN_PASSWORD_LEN)


@app.route("/admin/users", methods=["POST"])
@admin_required
def admin_create_user():
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    try:
        check_user_fields(username, password, password_required=True)
        db = get_db()
        db.execute(
            "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
            (username, generate_password_hash(password), now_utc()),
        )
        db.commit()
        flash(f"User '{username}' created.", "ok")
    except ValueError as e:
        flash(str(e), "err")
    except sqlite3.IntegrityError:
        flash(f"User '{username}' already exists.", "err")
    return redirect(url_for("admin"))


@app.route("/admin/users/<int:user_id>", methods=["POST"])
@admin_required
def admin_update_user(user_id):
    """Rename a user and/or set a new password (blank password = unchanged)."""
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    db = get_db()
    try:
        check_user_fields(username, password, password_required=False)
        if password:
            cur = db.execute(
                "UPDATE users SET username = ?, password_hash = ? WHERE id = ?",
                (username, generate_password_hash(password), user_id),
            )
        else:
            cur = db.execute("UPDATE users SET username = ? WHERE id = ?", (username, user_id))
        db.commit()
        if cur.rowcount:
            flash(f"User '{username}' updated.", "ok")
        else:
            flash("User not found.", "err")
    except ValueError as e:
        flash(str(e), "err")
    except sqlite3.IntegrityError:
        flash(f"User '{username}' already exists.", "err")
    return redirect(url_for("admin"))


@app.route("/admin/users/<int:user_id>/delete", methods=["POST"])
@admin_required
def admin_delete_user(user_id):
    db = get_db()
    row = db.execute("SELECT username FROM users WHERE id = ?", (user_id,)).fetchone()
    if row:
        db.execute("DELETE FROM users WHERE id = ?", (user_id,))
        db.commit()
        flash(f"User '{row['username']}' deleted.", "ok")
    else:
        flash("User not found.", "err")
    return redirect(url_for("admin"))


@app.route("/healthz")
def healthz():
    return "ok"


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8042)
