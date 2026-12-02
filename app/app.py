"""SenseCraftNote - share short messages on a SenseCraft e-ink display."""
import os
import sqlite3
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from flask import Flask, g, jsonify, redirect, render_template, request, url_for
from markupsafe import escape

MAX_LEN = 120
DB_PATH = os.environ.get("DB_PATH", "/data/messages.db")
LOCAL_TZ = ZoneInfo(os.environ.get("TZ") or "Europe/Paris")

app = Flask(__name__)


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
        (text, author, datetime.now(timezone.utc).isoformat(timespec="seconds")),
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


@app.route("/healthz")
def healthz():
    return "ok"


init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8042)
