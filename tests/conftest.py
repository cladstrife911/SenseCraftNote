"""Shared fixtures. Each test gets a fresh app with its own temporary database,
so the real data in /data is never touched."""
import base64
import importlib
import os
import re
import sys

import pytest

APP_DIR = os.path.join(os.path.dirname(__file__), "..", "app")
if os.path.isdir(APP_DIR):
    sys.path.insert(0, os.path.abspath(APP_DIR))
else:  # inside the Docker image the app lives in /app
    sys.path.insert(0, "/app")

ADMIN_TOKEN = "test-admin-token"


@pytest.fixture
def app_module(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "messages.db"))
    monkeypatch.setenv("ADMIN_TOKEN", ADMIN_TOKEN)
    monkeypatch.setenv("TZ", "Europe/Paris")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("ENERGY_HUB_URL", raising=False)
    import app as module
    module = importlib.reload(module)  # re-read the environment for this test
    module.app.config["TESTING"] = True
    return module


@pytest.fixture
def client(app_module):
    return app_module.app.test_client()


def csrf_from(html):
    return re.search(r'name="csrf" value="([^"]+)"', html.decode()).group(1)


@pytest.fixture
def admin(app_module):
    """A test client signed in to /admin, with a helper to post admin forms."""
    c = app_module.app.test_client()
    c.post("/admin/login", data={"token": ADMIN_TOKEN})
    c.csrf = csrf_from(c.get("/admin").data)
    c.form = lambda url, **data: c.post(url, data={"csrf": c.csrf, **data}, follow_redirects=True)
    return c


@pytest.fixture
def make_user(admin):
    def make(username="alice", password="secret123"):
        admin.form("/admin/users", username=username, password=password)
        return username, password
    return make


@pytest.fixture
def user_client(app_module, make_user):
    """A test client signed in as user 'alice'."""
    make_user()
    c = app_module.app.test_client()
    c.post("/login", data={"username": "alice", "password": "secret123"})
    c.csrf = csrf_from(c.get("/").data)
    c.send = lambda text: c.post("/", data={"csrf": c.csrf, "text": text}, follow_redirects=True)
    return c


def basic_auth(username, password):
    token = base64.b64encode(f"{username}:{password}".encode()).decode()
    return {"Authorization": f"Basic {token}"}
