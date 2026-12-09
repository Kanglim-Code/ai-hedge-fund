from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.backend.database.connection import Base, get_db

AGENT_KEY = "a" * 40


def make_client(monkeypatch, sqlite_url: str | None = None):
    monkeypatch.setenv("FINANCE_AGENT_KEY", AGENT_KEY)
    monkeypatch.setenv("PORTFOLIO_SNAPSHOT_MODE", "true")
    from app.backend.portfolio_updates import agent_router
    from app.backend.portfolio_updates import router as update_router
    from app.backend.routes.portfolio import router as portfolio_router

    engine = create_engine(
        sqlite_url or "sqlite://",
        connect_args={"check_same_thread": False},
        **({} if sqlite_url else {"poolclass": StaticPool}),
    )
    Base.metadata.create_all(engine)
    testing_session = sessionmaker(bind=engine)

    def override_get_db():
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app = FastAPI()
    app.include_router(portfolio_router)
    app.include_router(update_router)
    app.include_router(agent_router)
    app.dependency_overrides[get_db] = override_get_db
    app.state.testing_session = testing_session
    return TestClient(app)


def test_update_request_is_idempotent_while_active(monkeypatch):
    client = make_client(monkeypatch)

    first = client.post("/portfolio/update-requests")
    second = client.post("/portfolio/update-requests")

    assert first.status_code == 202
    assert second.status_code == 202
    assert second.json()["id"] == first.json()["id"]
    assert second.json()["status"] == "pending"


def test_concurrent_update_requests_create_only_one_active_job(monkeypatch, tmp_path):
    client = make_client(monkeypatch, f"sqlite:///{tmp_path / 'jobs.db'}")

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda _: client.post("/portfolio/update-requests"), range(2)))

    assert [response.status_code for response in responses] == [202, 202]
    assert len({response.json()["id"] for response in responses}) == 1


def test_agent_key_and_atomic_single_claim(monkeypatch):
    client = make_client(monkeypatch)
    job_id = client.post("/portfolio/update-requests").json()["id"]

    assert client.post("/agent/update/claim").status_code == 401
    claimed = client.post(
        "/agent/update/claim", headers={"X-Update-Agent-Key": AGENT_KEY}
    )
    second_claim = client.post(
        "/agent/update/claim", headers={"X-Update-Agent-Key": AGENT_KEY}
    )

    assert claimed.status_code == 200
    assert claimed.json() == {"id": job_id, "status": "running"}
    assert second_claim.status_code == 204


def test_agent_can_schedule_one_daily_update_with_agent_key(monkeypatch):
    client = make_client(monkeypatch)

    assert client.post("/agent/update/schedule").status_code == 401
    first = client.post("/agent/update/schedule", headers={"X-Update-Agent-Key": AGENT_KEY})
    second = client.post("/agent/update/schedule", headers={"X-Update-Agent-Key": AGENT_KEY})

    assert first.status_code == 202
    assert first.json()["status"] == "pending"
    assert second.json()["id"] == first.json()["id"]


def test_agent_recovers_a_stale_running_job(monkeypatch):
    from app.backend.database.models import PortfolioUpdateJob

    client = make_client(monkeypatch)
    with client.app.state.testing_session() as db:
        job = PortfolioUpdateJob(
            status="running",
            requested_at=datetime.now(UTC) - timedelta(hours=2),
            started_at=datetime.now(UTC) - timedelta(hours=2),
        )
        db.add(job)
        db.commit()
        job_id = job.id

    claimed = client.post(
        "/agent/update/claim", headers={"X-Update-Agent-Key": AGENT_KEY}
    )

    assert claimed.status_code == 200
    assert claimed.json()["id"] == job_id


def test_agent_completion_atomically_publishes_snapshot_and_advisory(monkeypatch):
    client = make_client(monkeypatch)
    job_id = client.post("/portfolio/update-requests").json()["id"]
    client.post("/agent/update/claim", headers={"X-Update-Agent-Key": AGENT_KEY})
    payload = {
        "positions": [{
            "symbol": "005930", "name": "삼성전자", "asset_type": "stock",
            "quantity": 2, "average_cost": 70000, "current_price": 75000,
            "currency": "KRW", "source": "kiwoom", "external_id": "KRX:005930"
        }],
        "advisory": {
            "as_of": "2026-12-09T02:39:53+00:00",
            "evidence": [{"symbol": "005930"}],
            "daily_brief": [{
                "symbol": "005930", "name": "삼성전자", "currency": "KRW",
                "decision": "보유 점검", "risk_level": "보통", "evidence_quality": "충분",
                "positive_signals": ["최근 순이익 흑자"], "negative_signals": [],
                "technical": {}, "fundamentals": {}, "news": [], "filings": [], "warnings": [],
            }],
            "summary": {
                "overall_view": "중립", "priority_actions": [], "risk_notes": [],
                "position_views": {"005930": "관망"}, "disclaimer": "투자 조언 아님"
            }
        }
    }

    completed = client.post(
        f"/agent/update/{job_id}/complete",
        headers={"X-Update-Agent-Key": AGENT_KEY}, json=payload,
    )

    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"
    portfolio = client.get("/portfolio").json()
    assert [item["symbol"] for item in portfolio["positions"]] == ["005930"]
    advisory = client.get("/portfolio/advisory").json()
    assert advisory["summary"]["overall_view"] == "중립"
    assert advisory["daily_brief"][0]["decision"] == "보유 점검"
    assert advisory["as_of"] == "2026-12-09T02:39:53Z"
    status = client.get("/portfolio/update-status").json()
    assert status["latest_job"]["status"] == "completed"
    assert status["published_at"] is not None


def test_failed_job_preserves_last_good_snapshot(monkeypatch):
    client = make_client(monkeypatch)
    monkeypatch.setenv("PORTFOLIO_SNAPSHOT_MODE", "false")
    created = client.post("/portfolio/positions", json={
        "symbol": "BTC", "name": "Bitcoin", "asset_type": "crypto", "quantity": 0.1,
        "average_cost": 50000000, "current_price": 60000000, "currency": "KRW",
        "source": "manual", "external_id": "manual:BTC"
    })
    assert created.status_code == 201
    monkeypatch.setenv("PORTFOLIO_SNAPSHOT_MODE", "true")
    job_id = client.post("/portfolio/update-requests").json()["id"]
    client.post("/agent/update/claim", headers={"X-Update-Agent-Key": AGENT_KEY})

    failed = client.post(
        f"/agent/update/{job_id}/fail",
        headers={"X-Update-Agent-Key": AGENT_KEY}, json={"error": "local update failed"},
    )

    assert failed.status_code == 200
    assert failed.json()["status"] == "failed"
    assert [item["symbol"] for item in client.get("/portfolio").json()["positions"]] == ["BTC"]


def test_snapshot_mode_disables_direct_sync_and_analysis(monkeypatch):
    client = make_client(monkeypatch)
    assert client.post("/portfolio/sync", json={"sources": ["kiwoom"]}).status_code == 403
    assert client.post("/portfolio/analyze").status_code == 403
