import base64
import json

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.backend.database.connection import Base
from app.backend.integrations.bithumb import BithumbClient
from app.backend.integrations.kiwoom import KiwoomClient
from app.backend.models.portfolio import AssetType, Currency, PortfolioPositionInput
from app.backend.repositories.portfolio_repository import PortfolioRepository
from app.backend.services.portfolio_sync import PortfolioSyncService


def _decode_jwt_payload(token: str) -> dict:
    payload = token.split(".")[1]
    payload += "=" * (-len(payload) % 4)
    return json.loads(base64.urlsafe_b64decode(payload))


def test_bithumb_client_authenticates_and_maps_cash_and_crypto_positions():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/accounts":
            assert request.headers["authorization"].startswith("Bearer ")
            payload = _decode_jwt_payload(request.headers["authorization"].split()[1])
            assert payload["access_key"] == "access-key"
            assert "nonce" in payload
            assert "timestamp" in payload
            return httpx.Response(
                200,
                json=[
                    {
                        "currency": "KRW",
                        "balance": "1000000",
                        "locked": "0",
                        "avg_buy_price": "0",
                        "unit_currency": "KRW",
                    },
                    {
                        "currency": "BTC",
                        "balance": "0.1",
                        "locked": "0.02",
                        "avg_buy_price": "50000000",
                        "unit_currency": "KRW",
                    },
                ],
            )
        if request.url.path == "/v1/market/all":
            return httpx.Response(200, json=[{"market": "KRW-BTC", "korean_name": "비트코인"}])
        assert request.url.path == "/v1/ticker"
        assert request.url.params["markets"] == "KRW-BTC"
        return httpx.Response(200, json=[{"market": "KRW-BTC", "trade_price": 60000000}])

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        positions = BithumbClient(
            access_key="access-key",
            secret_key="secret-key",
            http_client=http_client,
        ).fetch_positions()

    assert [(position.symbol, position.asset_type) for position in positions] == [
        ("KRW", AssetType.CASH),
        ("BTC", AssetType.CRYPTO),
    ]
    assert positions[0].quantity == 1_000_000
    assert positions[0].currency == Currency.KRW
    assert positions[1].quantity == pytest.approx(0.12)
    assert positions[1].average_cost == 50_000_000
    assert positions[1].current_price == 60_000_000
    assert positions[1].source == "bithumb"


def test_bithumb_client_ignores_non_tradable_account_assets_before_ticker_request():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v1/accounts":
            return httpx.Response(
                200,
                json=[
                    {
                        "currency": "P",
                        "balance": "10",
                        "locked": "0",
                        "avg_buy_price": "0",
                        "unit_currency": "KRW",
                    },
                    {
                        "currency": "BTC",
                        "balance": "0.1",
                        "locked": "0",
                        "avg_buy_price": "50000000",
                        "unit_currency": "KRW",
                    },
                ],
            )
        if request.url.path == "/v1/market/all":
            return httpx.Response(200, json=[{"market": "KRW-BTC", "korean_name": "비트코인"}])
        assert request.url.path == "/v1/ticker"
        assert request.url.params["markets"] == "KRW-BTC"
        return httpx.Response(200, json=[{"market": "KRW-BTC", "trade_price": 60000000}])

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        positions = BithumbClient(
            access_key="access-key",
            secret_key="secret-key",
            http_client=http_client,
        ).fetch_positions()

    assert [position.symbol for position in positions] == ["BTC"]


def test_kiwoom_client_issues_read_only_balance_request_and_maps_domestic_stock():
    balance_requests = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal balance_requests
        if request.url.path == "/oauth2/token":
            body = json.loads(request.content)
            assert body == {
                "grant_type": "client_credentials",
                "appkey": "app-key",
                "secretkey": "secret-key",
            }
            return httpx.Response(
                200,
                json={"token": "access-token", "token_type": "Bearer", "expires_dt": "20991231235959"},
            )

        if request.url.path == "/api/us/acnt" and request.headers["api-id"] == "ust21110":
            assert json.loads(request.content) == {}
            return httpx.Response(
                200,
                json={
                    "result_list": [
                        {
                            "crnc_code": "USD",
                            "crnc_nm": "US Dollar",
                            "fc_entra": "1585.43",
                            "fc_ord_alowa": "1585.43",
                        }
                    ],
                    "return_code": 0,
                },
                headers={"cont-yn": "N"},
            )

        if request.url.path == "/api/us/acnt":
            assert request.headers["authorization"] == "Bearer access-token"
            assert request.headers["api-id"] == "ust21070"
            assert json.loads(request.content) == {"stex_tp": "", "stk_cd": ""}
            return httpx.Response(
                200,
                json={
                    "crnc_code": "USD",
                    "result_list": [
                        {
                            "stex_nm": "NASDAQ",
                            "crnc_code": "USD",
                            "stk_cd": "AAPL",
                            "frgn_stk_nm": "애플",
                            "poss_qty": "3",
                            "frgn_stk_book_uv": "200.00",
                            "now_pric": "220.00",
                            "exch_rate": "1524.50",
                            "evlt_amt_krw": "1006170",
                        }
                    ],
                    "return_code": 0,
                },
                headers={"cont-yn": "N"},
            )

        assert request.url.path == "/api/dostk/acnt"
        if request.headers["api-id"] == "kt00001":
            assert json.loads(request.content) == {"qry_tp": "3"}
            return httpx.Response(
                200,
                json={"entr": "1200000", "ord_alow_amt": "1200000", "return_code": 0},
                headers={"cont-yn": "N"},
            )
        balance_requests += 1
        assert request.headers["authorization"] == "Bearer access-token"
        assert request.headers["api-id"] == "kt00018"
        assert json.loads(request.content) == {"qry_tp": "1", "dmst_stex_tp": "KRX"}
        if balance_requests == 2:
            assert request.headers["cont-yn"] == "Y"
            assert request.headers["next-key"] == "next-page"
            return httpx.Response(
                200,
                json={
                    "return_code": 0,
                    "acnt_evlt_remn_indv_tot": [
                        {
                            "stk_cd": "A000660",
                            "stk_nm": "SK하이닉스",
                            "rmnd_qty": "2",
                            "pur_pric": "180000",
                            "cur_prc": "190000",
                        }
                    ],
                },
                headers={"cont-yn": "N"},
            )
        return httpx.Response(
            200,
            json={
                "return_code": 0,
                "return_msg": "정상적으로 처리되었습니다",
                "acnt_evlt_remn_indv_tot": [
                    {
                        "stk_cd": "A005930",
                        "stk_nm": "삼성전자",
                        "rmnd_qty": "000000000000010",
                        "pur_pric": "000000000070000",
                        "cur_prc": "+00000075000",
                    }
                ],
            },
            headers={"cont-yn": "Y", "next-key": "next-page"},
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as http_client:
        positions = KiwoomClient(
            app_key="app-key",
            secret_key="secret-key",
            http_client=http_client,
        ).fetch_positions()

    assert len(positions) == 5
    assert balance_requests == 2
    assert positions[0].symbol == "KRW"
    assert positions[0].name == "키움 KRW 예수금"
    assert positions[0].asset_type == AssetType.CASH
    assert positions[0].quantity == 1_200_000
    assert positions[0].currency == Currency.KRW
    assert positions[0].source == "kiwoom"
    assert positions[0].external_id == "CASH:KRW"
    assert positions[1].symbol == "USD"
    assert positions[1].name == "키움 USD 예수금"
    assert positions[1].asset_type == AssetType.CASH
    assert positions[1].quantity == 1585.43
    assert positions[1].currency == Currency.USD
    assert positions[1].fx_rate_to_krw == 1524.5
    assert positions[1].external_id == "CASH:USD"
    assert positions[2].symbol == "005930"
    assert positions[2].name == "삼성전자"
    assert positions[2].quantity == 10
    assert positions[2].average_cost == 70_000
    assert positions[2].current_price == 75_000
    assert positions[4].symbol == "AAPL"
    assert positions[4].quantity == 3
    assert positions[4].currency == Currency.USD
    assert positions[4].average_cost == 200
    assert positions[4].current_price == 220
    assert positions[4].fx_rate_to_krw == 1524.5
    assert positions[4].external_id == "US:AAPL"


def _make_repository() -> PortfolioRepository:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    return PortfolioRepository(sessionmaker(bind=engine)())


class FakeConnector:
    source = "bithumb"

    def fetch_positions(self) -> list[PortfolioPositionInput]:
        return [
            PortfolioPositionInput(
                symbol="BTC",
                name="Bitcoin",
                asset_type=AssetType.CRYPTO,
                quantity=0.2,
                average_cost=50_000_000,
                current_price=60_000_000,
                currency=Currency.KRW,
                source="bithumb",
                external_id="KRW-BTC",
            )
        ]


def test_sync_service_replaces_only_selected_external_source():
    repository = _make_repository()
    repository.upsert(
        PortfolioPositionInput(
            symbol="AAPL",
            name="Apple",
            asset_type=AssetType.STOCK,
            quantity=1,
            average_cost=200,
            current_price=220,
            currency=Currency.USD,
        )
    )
    repository.upsert(
        PortfolioPositionInput(
            symbol="ETH",
            name="Ethereum",
            asset_type=AssetType.CRYPTO,
            quantity=1,
            average_cost=3_000_000,
            current_price=3_200_000,
            currency=Currency.KRW,
            source="bithumb",
            external_id="KRW-ETH",
        )
    )

    result = PortfolioSyncService(
        repository=repository,
        connectors={"bithumb": FakeConnector()},
    ).sync(["bithumb"])

    saved = repository.list_all()
    assert result[0].source == "bithumb"
    assert result[0].synced_positions == 1
    assert {(item.source, item.symbol) for item in saved} == {
        ("manual", "AAPL"),
        ("bithumb", "BTC"),
    }
