from fastapi.testclient import TestClient

from backend.auth import COOKIE
from backend.database.connection import connect
from backend.main import app

AUTH = "/api/v1/auth"
DATA = {"email": "user@example.com", "password": "a long test password"}


def test_session(client):
    assert client.get(AUTH + "/me").status_code == 401
    result = client.post(AUTH + "/register", json=DATA)
    assert result.status_code == 201
    assert "Secure" in result.headers["set-cookie"]
    assert "HttpOnly" in result.headers["set-cookie"]
    token = client.cookies[COOKIE]
    assert client.get(AUTH + "/me").json() == result.json()
    with connect(app.state.database) as db:
        assert db.execute("SELECT password_hash FROM users").fetchone()[0].startswith("$argon2id$")
        assert db.execute("SELECT token_hash FROM sessions").fetchone()[0] != token
    assert client.post(AUTH + "/logout").status_code == 204
    assert client.get(AUTH + "/me", headers={"cookie": f"{COOKIE}={token}"}).status_code == 401
    assert client.post(AUTH + "/login", json=DATA).json() == result.json()
    with connect(app.state.database) as db:
        db.execute("UPDATE sessions SET expires_at=0")
    assert client.get(AUTH + "/me").status_code == 401


def test_accounts(client):
    first = client.post(AUTH + "/register", json=DATA).json()
    assert client.post(AUTH + "/register", json=dict(DATA, email="USER@example.com")).status_code == 409
    second = client.post(AUTH + "/register", json=dict(DATA, email="second@example.com")).json()
    assert first["workspace_id"] != second["workspace_id"]
    assert client.get(AUTH + "/me").json() == second


def test_invalid_credentials(client):
    client.post(AUTH + "/register", json=DATA)
    assert client.post(AUTH + "/login", json=dict(DATA, password="wrong long password")).status_code == 401
    result = client.post(AUTH + "/register", json=dict(DATA, password="secret"))
    assert result.status_code == 422 and "secret" not in result.text
    assert client.post(AUTH + "/logout", headers={"origin": "https://evil.example"}).status_code == 403


def test_restart(client):
    client.post(AUTH + "/register", json=DATA)
    with TestClient(app) as restarted:
        assert restarted.get("/api/v1/health").status_code == 200
        assert restarted.post(AUTH + "/login", json=DATA).status_code == 200
    with connect(app.state.database) as db:
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
