from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.backend.database.connection import Base, get_db


def test_snapshot_app_is_private_except_login_shell(monkeypatch, tmp_path):
    monkeypatch.setenv("APP_AUTH_USERNAME", "owner")
    monkeypatch.setenv("APP_INITIAL_PASSWORD", "correct-horse-battery-staple")
    monkeypatch.setenv("APP_SESSION_SECRET", "s" * 40)
    monkeypatch.setenv("APP_AUTH_FILE", str(tmp_path / "auth.json"))
    monkeypatch.setenv("APP_COOKIE_SECURE", "false")
    monkeypatch.setenv("APP_COOKIE_PATH", "/")

    from app.backend.snapshot_main import app

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    testing_session = sessionmaker(bind=engine)

    def override_db():
        with testing_session() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    client = TestClient(app)

    assert client.get("/").status_code == 200
    assert client.get("/favicon.ico").status_code == 200
    assert client.get("/portfolio").status_code == 401
    assert client.get("/docs").status_code == 401
    assert client.post("/auth/login", json={
        "username": "owner", "password": "correct-horse-battery-staple"
    }).status_code == 204
    assert client.get("/portfolio").status_code == 200
    app.dependency_overrides.clear()
