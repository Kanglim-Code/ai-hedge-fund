from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.backend.database.connection import Base, get_db
from app.backend.routes.portfolio import router


def make_client() -> TestClient:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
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
    app.include_router(router)
    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def test_portfolio_api_persists_position_and_returns_unified_summary():
    client = make_client()

    response = client.post(
        "/portfolio/positions",
        json={
            "symbol": "btc",
            "name": "Bitcoin",
            "asset_type": "crypto",
            "quantity": 0.1,
            "average_cost": 50_000,
            "current_price": 60_000,
            "currency": "USD",
        },
    )

    assert response.status_code == 201
    assert response.json()["symbol"] == "BTC"

    summary = client.get("/portfolio").json()
    assert summary["total_market_value"] == 6_000
    assert summary["allocation_by_asset_type"] == {"crypto": 100}
    assert len(summary["positions"]) == 1


def test_portfolio_api_deletes_position():
    client = make_client()
    created = client.post(
        "/portfolio/positions",
        json={
            "symbol": "AAPL",
            "name": "Apple",
            "asset_type": "stock",
            "quantity": 2,
            "average_cost": 100,
            "current_price": 120,
        },
    ).json()

    response = client.delete(f"/portfolio/positions/{created['id']}")

    assert response.status_code == 204
    assert client.get("/portfolio").json()["positions"] == []
    assert client.delete(f"/portfolio/positions/{created['id']}").status_code == 404
