import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.auth import COOKIE
from backend.config import Settings, load_settings
from backend.database.connection import connect, initialize
from backend.main import app, create_app

AUTH = "/api/v1/auth"
DATA = {"email": "person@example.com", "password": "a long password for tests"}
NEW = "a new password for tests"


def latest_code():
    messages = sorted(app.state.settings.outbox.glob("*.eml"))
    assert messages[-1].stat().st_mode & 0o077 == 0
    return re.search(r"(?m)^[a-zA-Z0-9_-]{43}$", messages[-1].read_text())[0]


def test_verification(client, caplog):
    result = client.post(AUTH + "/register", json=DATA)
    assert result.json()["email_verified"] is False
    token = latest_code()
    assert token not in result.text and token not in caplog.text
    assert client.post(AUTH + "/resend-verification").status_code == 202
    assert latest_code() == token
    with connect(app.state.database) as db:
        assert db.execute("SELECT token_hash FROM auth_tokens").fetchone()[0] != token
    assert client.post(AUTH + "/verify-email", json={"token": token}).status_code == 204
    assert client.post(AUTH + "/verify-email", json={"token": token}).status_code == 400
    assert client.get(AUTH + "/me").json()["email_verified"] is True


def test_recovery(client):
    client.post(AUTH + "/register", json=DATA)
    session = client.cookies[COOKIE]
    endpoint = AUTH + "/forgot-password"
    missing = client.post(endpoint, json={"email": "missing@example.com"})
    known = client.post(endpoint, json={"email": DATA["email"]})
    assert known.status_code == missing.status_code == 202
    assert known.json() == missing.json()
    payload = {"token": latest_code(), "new_password": NEW}
    assert client.post(AUTH + "/verify-email", json={"token": payload["token"]}).status_code == 400
    client.post(AUTH + "/logout")
    client.post(AUTH + "/login", json=DATA)
    client.cookies.clear()
    assert client.post(AUTH + "/reset-password", json=payload).status_code == 204
    assert client.post(AUTH + "/reset-password", json=payload).status_code == 400
    assert client.get(AUTH + "/me", headers={"Cookie": f"{COOKIE}={session}"}).status_code == 401
    with connect(app.state.database) as db:
        assert db.execute("SELECT count(*) FROM sessions").fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM auth_tokens").fetchone()[0] == 0
    assert client.post(AUTH + "/login", json=DATA).status_code == 401
    assert client.post(AUTH + "/login", json=dict(DATA, password=NEW)).status_code == 200


def test_expiry_and_password_change(client):
    client.post(AUTH + "/register", json=DATA)
    client.post(AUTH + "/forgot-password", json={"email": DATA["email"]})
    payload = {"token": latest_code(), "new_password": NEW}
    with connect(app.state.database) as db:
        db.execute("UPDATE auth_tokens SET expires_at=0")
    assert client.post(AUTH + "/reset-password", json=payload).status_code == 400
    change = AUTH + "/change-password"
    assert client.post(change, json={"current_password": NEW, "new_password": NEW}).status_code == 401
    result = client.post(change, json={"current_password": DATA["password"], "new_password": NEW})
    assert result.status_code == 204
    assert client.get(AUTH + "/me").status_code == 401
    assert client.post(AUTH + "/login", json=dict(DATA, password=NEW)).status_code == 200
    assert client.post(AUTH + "/logout-all").status_code == 204
    assert client.get(AUTH + "/me").status_code == 401


def test_production(tmp_path, monkeypatch):
    origin = "https://app.example.com"
    config = Settings(app_env="production", app_origin=origin, database_path=tmp_path / "prod.db",
                      smtp_host="smtp.example.com", mail_from="team@example.com")
    sent = []
    monkeypatch.setattr("backend.auth.deliver", lambda *args: sent.append(args))
    with TestClient(create_app(config), base_url=origin) as c:
        assert c.get("/docs").status_code == 404
        result = c.post(AUTH + "/register", json=DATA, headers={"Origin": origin})
        assert result.status_code == 201 and "Secure" in result.headers["set-cookie"]
        assert "strict-transport-security" in result.headers
        assert c.get("/api/v1/businesses").status_code == 403
        assert c.post(AUTH + "/logout").status_code == 403
        result = c.post(AUTH + "/verify-email", json={"token": sent[0][3]}, headers={"Origin": origin})
        assert result.status_code == 204
        assert c.get("/api/v1/businesses").status_code == 200


def test_cors_limits_errors(tmp_path):
    origin = "http://127.0.0.1:5173"
    cfg = Settings(frontend_origin=origin, database_path=tmp_path / "test.db",
                   auth_per_minute=1, max_body_bytes=1024)
    with TestClient(create_app(cfg), base_url=cfg.app_origin) as c:
        url = AUTH + "/login"
        preflight = c.options(url, headers={"Origin": origin, "Access-Control-Request-Method": "POST",
                                           "Access-Control-Request-Headers": "content-type"})
        assert preflight.status_code == 204
        assert preflight.headers["access-control-allow-origin"] == origin
        assert preflight.headers["access-control-allow-credentials"] == "true"
        assert c.get(url, headers={"Host": "evil.example"}).status_code == 400
        bad = c.post(url, json=DATA, headers={"Origin": "https://evil.example"})
        assert bad.status_code == 403 and "access-control-allow-origin" not in bad.headers
        assert c.post(url, content="a" * 1025).status_code == 413
        assert c.post(url, data=DATA).status_code == 415
        assert c.post(url, json=DATA).status_code == 401
        result = c.post(url, json=DATA, headers={"X-Forwarded-For": "192.0.2.1"})
        assert result.status_code == 429 and "retry-after" in result.headers
        assert result.json()["error"]["code"] == "RATE_LIMITED"
        assert result.headers["x-request-id"] == result.json()["error"]["request_id"]
        assert result.headers["cache-control"] == "no-store"


def test_error_redaction(client, caplog, monkeypatch):
    result = client.post(AUTH + "/reset-password", json={"token": "private-token", "new_password": "short"})
    assert result.status_code == 422
    assert "private-token" not in result.text
    assert result.json()["error"]["details"]
    def fail(*args):
        raise RuntimeError("sensitive-exception")
    monkeypatch.setattr("backend.auth.connect", fail)
    failure = client.get(AUTH + "/me")
    assert failure.status_code == 500
    assert "sensitive-exception" not in failure.text + caplog.text
    assert "private-token" not in caplog.text


def test_v1_upgrade(tmp_path):
    path = tmp_path / "old.db"
    with connect(path) as db:
        db.executescript(Path("backend/database/schema.sql").read_text())
        db.execute("INSERT INTO users(id,email,password_hash) VALUES ('user','old@example.com','hash')")
    initialize(path)
    initialize(path)
    with connect(path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 3
        assert tuple(db.execute("SELECT id,email_verified FROM users").fetchone()) == ("user", 0)
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []


def test_settings(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    path.write_text("SESSION_HOURS=1\n")
    monkeypatch.delenv("SESSION_HOURS", raising=False)
    assert load_settings(path).session_hours == 1
    monkeypatch.setenv("SESSION_HOURS", "3")
    assert load_settings(path).session_hours == 3
    for invalid in [dict(app_env="production"), dict(app_origin="*"), dict(session_hours=-1),
                    dict(app_env="production", app_origin="https://example.com", database_path=tmp_path/"db")]:
        with pytest.raises(ValidationError):
            Settings(**invalid)


def test_streamed_body_and_api_limit(tmp_path):
    cfg = Settings(database_path=tmp_path / "test.db", max_body_bytes=1024, requests_per_minute=2)
    with TestClient(create_app(cfg), base_url=cfg.app_origin) as c:
        result = c.post(AUTH + "/register", content=iter([b"x" * 600, b"y" * 600]),
                        headers={"content-type": "application/json"})
        assert result.status_code == 413
        assert c.get("/api/v1/health").status_code == 200
        assert c.get("/api/v1/health").status_code == 429


def test_smtp_delivery_and_failure(tmp_path, monkeypatch, caplog):
    from unittest.mock import MagicMock
    smtp = MagicMock()
    server = smtp.return_value.__enter__.return_value
    monkeypatch.setattr("backend.mail.smtplib.SMTP", smtp)
    cfg = Settings(database_path=tmp_path / "test.db", smtp_host="smtp.example.com",
                   smtp_user="sender", smtp_password="test-secret", mail_from="team@example.com")
    with TestClient(create_app(cfg), base_url=cfg.app_origin) as c:
        assert c.post(AUTH + "/register", json=DATA).status_code == 201
        server.starttls.assert_called_once()
        server.login.assert_called_once_with("sender", "test-secret")
        assert server.send_message.call_args.args[0]["To"] == DATA["email"]
        server.send_message.side_effect = OSError("sensitive mail details")
        assert c.post(AUTH + "/forgot-password", json={"email": DATA["email"]}).status_code == 202
        assert "mail_failure" in caplog.text
        assert "sensitive mail details" not in caplog.text
        assert "test-secret" not in caplog.text


def test_verification_is_account_bound(client):
    client.post(AUTH + "/register", json=DATA)
    code = latest_code()
    client.post(AUTH + "/register", json=dict(DATA, email="other@example.com"))
    assert client.post(AUTH + "/verify-email", json={"token": code}).status_code == 400
    assert client.get(AUTH + "/me").json()["email_verified"] is False


def test_login_account_limit_across_addresses(tmp_path):
    cfg = Settings(database_path=tmp_path / "x.db", auth_per_minute=1)
    test_app = create_app(cfg)
    with TestClient(test_app, base_url=cfg.app_origin, client=("192.0.2.2", 1234)) as first:
        assert first.post(AUTH + "/login", json=DATA).status_code == 401
    with TestClient(test_app, base_url=cfg.app_origin, client=("192.0.2.3", 1234)) as second:
        assert second.post(AUTH + "/login", json=DATA).status_code == 429


def test_local_vite_registration(tmp_path):
    cfg = Settings(database_path=tmp_path / "local.db", outbox=tmp_path / "mail")
    origin = "http://127.0.0.1:5173"
    with TestClient(create_app(cfg), base_url=cfg.app_origin) as c:
        headers = {"Origin": origin}
        preflight = c.options(AUTH + "/register", headers={
            **headers, "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        })
        assert preflight.status_code == 204
        registered = c.post(AUTH + "/register", headers=headers, json=DATA)
        assert registered.status_code == 201
        me = c.get(AUTH + "/me", headers=headers)
        assert me.json() == registered.json()
        for response in (preflight, registered, me):
            assert response.headers["access-control-allow-origin"] == origin
            assert response.headers["access-control-allow-credentials"] == "true"
        assert c.get(AUTH + "/me", headers={"Origin": "http://127.0.0.1:5174"}).status_code == 403
    assert origin not in Settings(frontend_origin="").origins
    assert origin not in Settings(frontend_origin="http://127.0.0.1:5174").origins
    prod = Settings(app_env="production", app_origin="https://app.example.com",
                    database_path=tmp_path / "prod.db", smtp_host="smtp.example.com",
                    mail_from="team@example.com")
    assert prod.origins == ["https://app.example.com"]
