"""SenseCraftNote - share short messages on a SenseCraft e-ink display."""
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
from datetime import datetime, timezone
from functools import wraps
from zoneinfo import ZoneInfo

from flask import (Flask, abort, flash, g, jsonify, redirect, render_template,
                   request, session, url_for)
from markupsafe import escape
from werkzeug.security import generate_password_hash

MAX_LEN = 120
DB_PATH = os.environ.get("DB_PATH", "/data/messages.db")
LOCAL_TZ = ZoneInfo(os.environ.get("TZ") or "Europe/Paris")
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "")
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,40}$")
MIN_PASSWORD_LEN = 8

app = Flask(__name__)
# Session cookies must be signed with the same key in every gunicorn worker and
# survive restarts, so derive it from the admin token unless one is given.
app.secret_key = os.environ.get("SECRET_KEY") or hashlib.sha256(
    b"sensecraftnote-session:" + ADMIN_TOKEN.encode()
).hexdigest()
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


@app.route("/", methods=["GET", "POST"])
def index():
    error = None
    if request.method == "POST":
        try:
            save_message(request.form.get("text"), request.form.get("author"))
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


def local_date_time(iso_utc):
    """Convert a stored UTC timestamp to local ("dd/mm/yy", "hh:mm")."""
    dt = datetime.fromisoformat(iso_utc).astimezone(LOCAL_TZ)
    return dt.strftime("%d/%m/%y"), dt.strftime("%H:%M")


@app.after_request
def allow_cors(resp):
    # Lets the SenseCraft web editor preview the JSON endpoints from the browser.
    if request.path.startswith("/api/"):
        resp.headers["Access-Control-Allow-Origin"] = "*"
    return resp


@app.route("/api/messages", methods=["POST"])
def api_post():
    data = request.get_json(silent=True) or request.form
    try:
        save_message(data.get("text"), data.get("author"))
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    return jsonify(to_dict(latest_message())), 201


# --- Admin: user management, enabled only when ADMIN_TOKEN is set -----------

def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not ADMIN_TOKEN:
            abort(404)
        if not session.get("admin"):
            return redirect(url_for("admin_login"))
        if request.method == "POST" and not hmac.compare_digest(
            request.form.get("csrf", ""), session.get("csrf", "")
        ):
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
            session.clear()
            session["admin"] = True
            session["csrf"] = secrets.token_urlsafe(32)
            return redirect(url_for("admin"))
        error = "Invalid token."
    return render_template("admin_login.html", error=error)


@app.route("/admin/logout", methods=["POST"])
@admin_required
def admin_logout():
    session.clear()
    return redirect(url_for("admin_login"))


@app.route("/admin")
@admin_required
def admin():
    users = get_db().execute(
        "SELECT id, username, created_at FROM users ORDER BY username"
    ).fetchall()
    return render_template("admin.html", users=users, csrf=session["csrf"],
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
