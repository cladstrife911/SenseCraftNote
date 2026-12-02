"""Sending messages and reading them back for the display."""
from conftest import basic_auth


def latest(client):
    return client.get("/api/latest").get_json()[0]


def test_health(client):
    assert client.get("/healthz").data == b"ok"


def test_latest_when_empty(client):
    assert client.get("/api/latest").get_json() == [
        {"q": "No message yet", "a": "", "date": "", "time": "",
         "h": "<blockquote>&ldquo;No message yet&rdquo; &mdash; <footer></footer></blockquote>"}
    ]


def test_display_and_latest_are_public(client):
    assert client.get("/display").status_code == 200
    assert client.get("/api/latest").status_code == 200
    assert client.get("/api/latest").headers["Access-Control-Allow-Origin"] == "*"


def test_send_from_web_page(user_client):
    page = user_client.send("Dinner at 8")
    assert b"Message sent" in page.data
    msg = latest(user_client)
    assert msg["q"] == "Dinner at 8"
    assert msg["a"] == "alice"
    assert b"Dinner at 8" in user_client.get("/display").data


def test_author_cannot_be_spoofed(user_client):
    user_client.post("/", data={"csrf": user_client.csrf, "text": "hi", "author": "bob"})
    assert latest(user_client)["a"] == "alice"


def test_text_is_trimmed(user_client):
    user_client.send("   hello   ")
    assert latest(user_client)["q"] == "hello"


def test_120_characters_accepted_121_rejected(user_client):
    user_client.send("a" * 120)
    assert latest(user_client)["q"] == "a" * 120
    page = user_client.send("b" * 121)
    assert b"exceeds 120 characters" in page.data
    assert latest(user_client)["q"] == "a" * 120


def test_empty_message_rejected(user_client):
    assert b"Message is empty" in user_client.send("   ").data


def test_latest_returns_most_recent(user_client):
    user_client.send("first")
    user_client.send("second")
    assert latest(user_client)["q"] == "second"


def test_html_is_escaped(user_client):
    user_client.send("<b>bold</b> & co")
    msg = latest(user_client)
    assert msg["q"] == "<b>bold</b> & co"
    assert "&lt;b&gt;bold&lt;/b&gt; &amp; co" in msg["h"]
    assert b"<b>bold</b>" not in user_client.get("/display").data


def test_api_post_requires_auth(client, make_user):
    make_user()
    r = client.post("/api/messages", json={"text": "x"})
    assert r.status_code == 401
    assert "Basic" in r.headers["WWW-Authenticate"]
    r = client.post("/api/messages", json={"text": "x"}, headers=basic_auth("alice", "wrong"))
    assert r.status_code == 401


def test_api_post_with_auth(client, make_user):
    make_user()
    r = client.post("/api/messages", json={"text": "via api", "author": "bob"},
                    headers=basic_auth("alice", "secret123"))
    assert r.status_code == 201
    assert r.get_json()["author"] == "alice"
    assert latest(client)["q"] == "via api"


def test_api_post_validation(client, make_user):
    make_user()
    r = client.post("/api/messages", json={"text": "x" * 121}, headers=basic_auth("alice", "secret123"))
    assert r.status_code == 400
