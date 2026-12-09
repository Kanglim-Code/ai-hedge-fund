from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.backend.database.connection import Base, get_db
from app.backend.models.portfolio import AssetType, Currency, PortfolioPositionInput
from app.backend.routes.portfolio import get_connectors, router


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


def test_portfolio_api_persists_position_and_returns_unified_summary(monkeypatch):
    monkeypatch.setenv("PORTFOLIO_BASE_CURRENCY", "USD")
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


def test_connections_report_configuration_without_exposing_secrets(monkeypatch):
    monkeypatch.setenv("KIWOOM_APP_KEY", "kiwoom-app")
    monkeypatch.setenv("KIWOOM_SECRET_KEY", "kiwoom-secret")
    monkeypatch.setenv("BITHUMB_ACCESS_KEY", "bithumb-access")
    monkeypatch.setenv("BITHUMB_SECRET_KEY", "bithumb-secret")
    client = make_client()

    response = client.get("/portfolio/connections")

    assert response.status_code == 200
    payload = response.json()
    assert [item["source"] for item in payload] == ["kiwoom", "bithumb"]
    assert all(item["configured"] for item in payload)
    assert "kiwoom-secret" not in response.text
    assert payload[0]["supported_currencies"] == ["KRW", "USD"]


class RouteFakeConnector:
    source = "bithumb"

    def fetch_positions(self):
        return [
            PortfolioPositionInput(
                symbol="BTC",
                name="Bitcoin",
                asset_type=AssetType.CRYPTO,
                quantity=0.1,
                average_cost=50_000_000,
                current_price=60_000_000,
                currency=Currency.KRW,
                source="bithumb",
                external_id="KRW-BTC",
            )
        ]


def test_sync_endpoint_uses_read_only_connector_and_updates_portfolio():
    client = make_client()
    client.app.dependency_overrides[get_connectors] = lambda: {"bithumb": RouteFakeConnector()}

    response = client.post("/portfolio/sync", json={"sources": ["bithumb"]})

    assert response.status_code == 200
    assert response.json() == [
        {"source": "bithumb", "status": "success", "synced_positions": 1, "message": None}
    ]
    summary = client.get("/portfolio").json()
    assert summary["base_currency"] == "KRW"
    assert summary["positions"][0]["source"] == "bithumb"


class RouteFakeKiwoomConnector:
    source = "kiwoom"

    def fetch_positions(self):
        return [
            PortfolioPositionInput(
                symbol="AAPL",
                name="Apple",
                asset_type=AssetType.STOCK,
                quantity=3,
                average_cost=200,
                current_price=220,
                currency=Currency.USD,
                fx_rate_to_krw=1524.5,
                source="kiwoom",
                external_id="US:AAPL",
            )
        ]


def test_kiwoom_us_sync_persists_broker_fx_and_converts_to_krw(monkeypatch):
    monkeypatch.setenv("PORTFOLIO_BASE_CURRENCY", "KRW")
    monkeypatch.delenv("FX_USD_KRW", raising=False)
    client = make_client()
    client.app.dependency_overrides[get_connectors] = lambda: {
        "kiwoom": RouteFakeKiwoomConnector()
    }

    assert client.post("/portfolio/sync", json={"sources": ["kiwoom"]}).status_code == 200
    summary = client.get("/portfolio").json()

    assert summary["total_market_value"] == 3 * 220 * 1524.5
    assert summary["exchange_rates"]["USD"] == 1524.5
    assert summary["positions"][0]["fx_rate_to_krw"] == 1524.5


def test_advisory_endpoint_analyzes_saved_kiwoom_stocks(monkeypatch):
    client = make_client()
    created = client.post('/portfolio/positions', json={
        'symbol': '005930', 'name': '삼성전자', 'asset_type': 'stock', 'quantity': 2,
        'average_cost': 70000, 'current_price': 75000, 'currency': 'KRW',
        'source': 'kiwoom', 'external_id': 'KRX:005930',
    })
    assert created.status_code == 201
    monkeypatch.setattr('app.backend.routes.portfolio.build_advisory_report', lambda positions, settings: {
        'evidence': [{'symbol': positions[0].symbol}], 'summary': {'overall_view': '중립'}
    })

    response = client.post('/portfolio/analyze')

    assert response.status_code == 200
    assert response.json()['evidence'][0]['symbol'] == '005930'
