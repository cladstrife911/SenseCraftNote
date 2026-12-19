"""Relaying the energy_hub measurements, with a small fake energy_hub."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

DATA = [{"status": "OK", "power": "2190 VA", "power_va": 2190}]
GOOD = {"Authorization": "Bearer good"}


@pytest.fixture
def hub(app_module, monkeypatch):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            server.requests.append(self.path)
            ok = self.headers.get("Authorization") == "Bearer good"
            self.send_response(server.status or (200 if ok else 401))
            self.end_headers()
            self.wfile.write(server.body if ok else b"{}")

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.requests, server.status, server.body = [], None, json.dumps(DATA).encode()
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    monkeypatch.setattr(app_module, "ENERGY_HUB_URL", f"http://127.0.0.1:{server.server_port}")
    yield server
    server.shutdown()
    thread.join()
    server.server_close()


def test_disabled_by_default(client):
    assert client.get("/api/energy", headers=GOOD).status_code == 404


def test_relays_data(hub, client):
    resp = client.get("/api/energy", headers=GOOD)
    assert resp.status_code == 200
    assert resp.get_json() == DATA
    assert resp.headers["Access-Control-Allow-Origin"] == "*"
    assert hub.requests == ["/api/sensecraft"]


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Bearer "}, {"Authorization": "Basic Z29vZA=="}])
def test_hub_is_not_contacted_without_token(hub, client, headers):
    assert client.get("/api/energy", headers=headers).status_code == 401
    assert hub.requests == []


def test_wrong_token(hub, client):
    assert client.get("/api/energy", headers={"Authorization": "Bearer bad"}).status_code == 401


def test_hub_error_or_invalid_answer(hub, client):
    hub.body = b"not json"
    assert client.get("/api/energy", headers=GOOD).status_code == 502
    hub.status = 500
    assert client.get("/api/energy", headers=GOOD).status_code == 502


def test_hub_down_does_not_affect_messages(app_module, client, monkeypatch):
    monkeypatch.setattr(app_module, "ENERGY_HUB_URL", "http://127.0.0.1:1")
    assert client.get("/api/energy", headers=GOOD).status_code == 502
    assert client.get("/api/latest").status_code == 200


def test_browser_preflight(client):
    resp = client.options("/api/energy")
    assert resp.status_code == 200
    assert resp.headers["Access-Control-Allow-Headers"] == "Authorization"
