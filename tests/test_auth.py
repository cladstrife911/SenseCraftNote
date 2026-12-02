"""User sign-in and sessions."""


def test_home_requires_login(client):
    r = client.get("/")
    assert r.status_code == 302
    assert r.headers["Location"].startswith("/login")


def test_login_page_says_when_no_users(client):
    assert b"No users yet" in client.get("/login").data


def test_wrong_password_and_unknown_user(client, make_user):
    make_user()
    for username, password in [("alice", "wrong"), ("ghost", "secret123")]:
        r = client.post("/login", data={"username": username, "password": password})
        assert b"Invalid username or password" in r.data
    assert client.get("/").status_code == 302


def test_login_success_and_case_insensitive_username(client, make_user):
    make_user()
    r = client.post("/login", data={"username": "ALICE", "password": "secret123"})
    assert r.status_code == 302
    page = client.get("/")
    assert page.status_code == 200
    assert b"Signed in as <strong>alice" in page.data


def test_login_redirects_to_next(client, make_user):
    make_user()
    r = client.post("/login?next=/display", data={"username": "alice", "password": "secret123"})
    assert r.headers["Location"] == "/display"


def test_login_ignores_external_next(client, make_user):
    make_user()
    for nxt in ["//evil.example", "https://evil.example"]:
        r = client.post(f"/login?next={nxt}", data={"username": "alice", "password": "secret123"})
        assert r.headers["Location"] == "/"


def test_post_without_csrf_rejected(user_client):
    assert user_client.post("/", data={"text": "hi"}).status_code == 400


def test_logout(user_client):
    user_client.post("/logout", data={"csrf": user_client.csrf})
    assert user_client.get("/").status_code == 302


def test_password_change_signs_user_out(user_client, admin):
    admin.form("/admin/users/1", username="alice", password="newpass99")
    assert user_client.get("/").status_code == 302
    user_client.post("/login", data={"username": "alice", "password": "newpass99"})
    assert user_client.get("/").status_code == 200


def test_rename_keeps_user_signed_in(user_client, admin):
    admin.form("/admin/users/1", username="alicia", password="")
    page = user_client.get("/")
    assert page.status_code == 200
    assert b"Signed in as <strong>alicia" in page.data


def test_deleting_user_signs_them_out(user_client, admin):
    admin.form("/admin/users/1/delete")
    assert user_client.get("/").status_code == 302


def test_session_key_is_stored_and_reused(app_module, tmp_path):
    key_file = tmp_path / "secret_key"
    assert key_file.read_text().strip() == app_module.app.secret_key
    assert oct(key_file.stat().st_mode & 0o777) == "0o600"
    assert app_module.load_secret_key() == app_module.app.secret_key
