import importlib

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient


def build_client(monkeypatch: pytest.MonkeyPatch, tmp_path, password: str = "initial-password"):
    auth_file = tmp_path / "auth.json"
    monkeypatch.setenv("APP_AUTH_USERNAME", "klchoi")
    monkeypatch.setenv("APP_INITIAL_PASSWORD", password)
    monkeypatch.setenv("APP_SESSION_SECRET", "test-session-secret-that-is-long-enough")
    monkeypatch.setenv("APP_AUTH_FILE", str(auth_file))
    monkeypatch.setenv("APP_COOKIE_SECURE", "false")

    import app.backend.auth as auth_module
    importlib.reload(auth_module)

    app = FastAPI()
    app.add_middleware(auth_module.AuthenticationMiddleware)
    app.include_router(auth_module.router)

    @app.get("/private")
    def private():
        return {"secret": True}

    return TestClient(app), auth_file


def test_private_routes_require_login(monkeypatch, tmp_path):
    client, _ = build_client(monkeypatch, tmp_path)

    response = client.get("/private")

    assert response.status_code == 401
    assert response.json() == {"detail": "Authentication required"}


def test_login_sets_httponly_session_and_allows_private_route(monkeypatch, tmp_path):
    client, _ = build_client(monkeypatch, tmp_path)

    response = client.post("/auth/login", json={"username": "klchoi", "password": "initial-password"})

    assert response.status_code == 204
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "SameSite=strict" in response.headers["set-cookie"]
    assert client.get("/private").json() == {"secret": True}


def test_password_change_invalidates_old_password_and_existing_sessions(monkeypatch, tmp_path):
    client, _ = build_client(monkeypatch, tmp_path)
    assert client.post("/auth/login", json={"username": "klchoi", "password": "initial-password"}).status_code == 204
    old_cookie = client.cookies.get("finance_session")

    response = client.post(
        "/auth/change-password",
        json={"current_password": "initial-password", "new_password": "a-new-password-123!"},
    )

    assert response.status_code == 204
    assert client.post("/auth/login", json={"username": "klchoi", "password": "initial-password"}).status_code == 401
    stale_client = TestClient(client.app)
    stale_client.cookies.set("finance_session", old_cookie)
    assert stale_client.get("/private").status_code == 401
    assert client.post("/auth/login", json={"username": "klchoi", "password": "a-new-password-123!"}).status_code == 204


def test_password_is_persisted_as_a_hash_not_plaintext(monkeypatch, tmp_path):
    client, auth_file = build_client(monkeypatch, tmp_path, password="never-store-this-plain")
    client.get("/auth/session")

    stored = auth_file.read_text(encoding="utf-8")

    assert "never-store-this-plain" not in stored
    assert '"password_hash"' in stored


def test_docs_are_private_and_cookie_path_is_configurable(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_COOKIE_PATH", "/finance")
    client, _ = build_client(monkeypatch, tmp_path)

    assert client.get("/docs").status_code == 401
    response = client.post("/auth/login", json={"username": "klchoi", "password": "initial-password"})
    assert "Path=/finance" in response.headers["set-cookie"]


def test_repeated_bad_logins_are_rate_limited(monkeypatch, tmp_path):
    client, _ = build_client(monkeypatch, tmp_path)

    statuses = [
        client.post("/auth/login", json={"username": "klchoi", "password": "wrong-password"}).status_code
        for _ in range(6)
    ]

    assert statuses[:5] == [401] * 5
    assert statuses[5] == 429
