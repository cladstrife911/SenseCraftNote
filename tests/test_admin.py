"""Admin page: token sign-in and user management."""
import importlib

from werkzeug.security import check_password_hash

from conftest import ADMIN_TOKEN


def flashes(response):
    return response.data.decode().replace("&#39;", "'")


def password_hash(app_module, username):
    with app_module.app.app_context():
        return app_module.get_db().execute(
            "SELECT password_hash FROM users WHERE username = ?", (username,)
        ).fetchone()["password_hash"]


def test_admin_disabled_without_token(monkeypatch, tmp_path):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "db.sqlite"))
    monkeypatch.setenv("ADMIN_TOKEN", "")
    import app as module
    module = importlib.reload(module)
    c = module.app.test_client()
    assert c.get("/admin").status_code == 404
    assert c.post("/admin/login", data={"token": ""}).status_code == 404


def test_admin_requires_login(client):
    r = client.get("/admin")
    assert r.status_code == 302 and r.headers["Location"] == "/admin/login"


def test_wrong_token(client):
    assert b"Invalid token" in client.post("/admin/login", data={"token": "nope"}).data


def test_correct_token(client):
    r = client.post("/admin/login", data={"token": ADMIN_TOKEN})
    assert r.headers["Location"] == "/admin"
    assert client.get("/admin").status_code == 200


def test_changing_token_signs_admin_out(admin, monkeypatch, app_module):
    monkeypatch.setattr(app_module, "ADMIN_TOKEN", "a-new-token")
    assert admin.get("/admin").status_code == 302


def test_admin_post_without_csrf_rejected(admin):
    r = admin.post("/admin/users", data={"username": "x", "password": "longenough"})
    assert r.status_code == 400


def test_create_user_hashes_password(admin, app_module):
    assert "User 'alice' created." in flashes(admin.form("/admin/users", username="alice", password="secret123"))
    stored = password_hash(app_module, "alice")
    assert stored.startswith("scrypt:")
    assert check_password_hash(stored, "secret123")


def test_create_user_validation(admin):
    admin.form("/admin/users", username="alice", password="secret123")
    assert "already exists" in flashes(admin.form("/admin/users", username="ALICE", password="secret123"))
    assert "at least 4 characters" in flashes(admin.form("/admin/users", username="bob", password="abc"))
    assert "created" in flashes(admin.form("/admin/users", username="carol", password="abcd"))
    assert "Username:" in flashes(admin.form("/admin/users", username="bad name", password="secret123"))
    assert "Username:" in flashes(admin.form("/admin/users", username="x" * 41, password="secret123"))


def test_update_user(admin, app_module):
    admin.form("/admin/users", username="alice", password="secret123")
    before = password_hash(app_module, "alice")
    assert "updated" in flashes(admin.form("/admin/users/1", username="alicia", password=""))
    assert password_hash(app_module, "alicia") == before  # blank password keeps it
    admin.form("/admin/users/1", username="alicia", password="newpass99")
    assert check_password_hash(password_hash(app_module, "alicia"), "newpass99")


def test_update_to_existing_name_rejected(admin):
    admin.form("/admin/users", username="alice", password="secret123")
    admin.form("/admin/users", username="bob", password="secret123")
    assert "already exists" in flashes(admin.form("/admin/users/2", username="alice", password=""))


def test_update_unknown_user(admin):
    assert "User not found" in flashes(admin.form("/admin/users/99", username="ghost", password=""))


def test_delete_user(admin):
    admin.form("/admin/users", username="alice", password="secret123")
    assert "User 'alice' deleted." in flashes(admin.form("/admin/users/1/delete"))
    assert "User not found" in flashes(admin.form("/admin/users/1/delete"))
    assert "No users yet" in flashes(admin.get("/admin"))


def test_admin_logout(admin):
    admin.post("/admin/logout", data={"csrf": admin.csrf})
    assert admin.get("/admin").status_code == 302
