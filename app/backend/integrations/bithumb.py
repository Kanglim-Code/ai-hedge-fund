import base64
import hashlib
import hmac
import json
import time
import uuid
from typing import Any

import httpx

from app.backend.models.portfolio import AssetType, Currency, PortfolioPositionInput


def _base64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _jwt(access_key: str, secret_key: str) -> str:
    header = _base64url(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _base64url(
        json.dumps(
            {
                "access_key": access_key,
                "nonce": str(uuid.uuid4()),
                "timestamp": int(time.time() * 1000),
            },
            separators=(",", ":"),
        ).encode()
    )
    signature = _base64url(
        hmac.new(secret_key.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest()
    )
    return f"{header}.{payload}.{signature}"


class BithumbClient:
    """Read-only Bithumb connector using accounts and public ticker endpoints."""

    source = "bithumb"
    base_url = "https://api.bithumb.com"

    def __init__(
        self,
        access_key: str,
        secret_key: str,
        http_client: httpx.Client | None = None,
    ):
        self.access_key = access_key
        self.secret_key = secret_key
        self.http_client = http_client or httpx.Client(timeout=15)
        self._owns_client = http_client is None

    def close(self) -> None:
        if self._owns_client:
            self.http_client.close()

    def _private_get(self, path: str) -> Any:
        response = self.http_client.get(
            f"{self.base_url}{path}",
            headers={"Authorization": f"Bearer {_jwt(self.access_key, self.secret_key)}"},
        )
        response.raise_for_status()
        return response.json()

    def fetch_positions(self) -> list[PortfolioPositionInput]:
        accounts = self._private_get("/v1/accounts")
        crypto_accounts = [
            account
            for account in accounts
            if account.get("currency") != "KRW"
            and _number(account.get("balance")) + _number(account.get("locked")) > 0
        ]
        market_response = self.http_client.get(f"{self.base_url}/v1/market/all")
        market_response.raise_for_status()
        market_names = {
            item["market"]: str(item.get("korean_name") or item["market"].split("-", 1)[-1])
            for item in market_response.json()
        }
        markets = [
            f"{account.get('unit_currency', 'KRW')}-{account['currency']}"
            for account in crypto_accounts
            if f"{account.get('unit_currency', 'KRW')}-{account['currency']}" in market_names
        ]
        prices: dict[str, float] = {}
        if markets:
            response = self.http_client.get(
                f"{self.base_url}/v1/ticker",
                params={"markets": ",".join(markets)},
            )
            response.raise_for_status()
            prices = {item["market"]: _number(item.get("trade_price")) for item in response.json()}

        positions: list[PortfolioPositionInput] = []
        for account in accounts:
            symbol = str(account.get("currency", "")).upper()
            quantity = _number(account.get("balance")) + _number(account.get("locked"))
            if not symbol or quantity <= 0:
                continue
            unit_currency = Currency(str(account.get("unit_currency") or "KRW").upper())
            if symbol == "KRW":
                positions.append(
                    PortfolioPositionInput(
                        symbol="KRW",
                        name="Korean Won",
                        asset_type=AssetType.CASH,
                        quantity=quantity,
                        average_cost=1,
                        current_price=1,
                        currency=Currency.KRW,
                        source=self.source,
                        external_id="KRW",
                    )
                )
                continue
            market = f"{unit_currency.value}-{symbol}"
            if market not in prices:
                continue
            positions.append(
                PortfolioPositionInput(
                    symbol=symbol,
                    name=market_names[market],
                    asset_type=AssetType.CRYPTO,
                    quantity=quantity,
                    average_cost=_number(account.get("avg_buy_price")),
                    current_price=prices[market],
                    currency=unit_currency,
                    source=self.source,
                    external_id=market,
                )
            )
        return positions


def _number(value: Any) -> float:
    if value in (None, ""):
        return 0.0
    return abs(float(str(value).replace(",", "")))
