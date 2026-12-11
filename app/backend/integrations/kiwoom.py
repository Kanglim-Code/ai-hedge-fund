from typing import Any

import httpx

from app.backend.models.portfolio import AssetType, Currency, PortfolioPositionInput
from src.data.models import Price


class KiwoomClient:
    """Read-only Kiwoom REST connector for domestic KRX account holdings."""

    source = "kiwoom"

    def __init__(
        self,
        app_key: str,
        secret_key: str,
        mock: bool = False,
        http_client: httpx.Client | None = None,
    ):
        self.app_key = app_key
        self.secret_key = secret_key
        self.base_url = "https://mockapi.kiwoom.com" if mock else "https://api.kiwoom.com"
        self.http_client = http_client or httpx.Client(timeout=15)
        self._owns_client = http_client is None
        self._token: str | None = None

    def close(self) -> None:
        if self._owns_client:
            self.http_client.close()

    def _access_token(self) -> str:
        if self._token:
            return self._token
        response = self.http_client.post(
            f"{self.base_url}/oauth2/token",
            headers={"Content-Type": "application/json;charset=UTF-8"},
            json={
                "grant_type": "client_credentials",
                "appkey": self.app_key,
                "secretkey": self.secret_key,
            },
        )
        response.raise_for_status()
        payload = response.json()
        if not payload.get("token"):
            raise RuntimeError(f"Kiwoom token response did not include a token: {payload.get('return_msg', 'unknown error')}")
        self._token = str(payload["token"])
        return self._token

    def fetch_positions(self) -> list[PortfolioPositionInput]:
        token = self._access_token()
        domestic_cash = self._fetch_domestic_cash(token)
        domestic_positions = self._fetch_domestic_positions(token)
        us_positions = self._fetch_us_positions(token)
        usd_fx_rate = next(
            (position.fx_rate_to_krw for position in us_positions if position.fx_rate_to_krw),
            None,
        )
        us_cash = self._fetch_us_cash(token, usd_fx_rate)
        return [domestic_cash, us_cash, *domestic_positions, *us_positions]

    def fetch_daily_prices(
        self, symbol: str, currency: str, start_date: str, end_date: str
    ) -> list[Price]:
        token = self._access_token()
        if str(currency).upper() == "KRW":
            path, api_id = "/api/dostk/chart", "ka10081"
            body = {"stk_cd": symbol, "base_dt": end_date.replace("-", ""), "upd_stkpc_tp": "1"}
            list_key, volume_key = "stk_dt_pole_chart_qry", "trde_qty"
        else:
            path, api_id = "/api/us/chart", "usa06012"
            body = {
                "stex_tp": "ND", "stk_cd": symbol,
                "strt_dt": start_date.replace("-", ""), "upd_stkpc_tp": "1", "exrt_appl_tp": "0",
            }
            list_key, volume_key = "result_list", "acc_trde_qty"
        exchanges = [body.get("stex_tp")] if str(currency).upper() == "KRW" else ["ND", "NY", "NA"]
        payload = {}
        for exchange in exchanges:
            if exchange:
                body["stex_tp"] = exchange
            response = self.http_client.post(
                f"{self.base_url}{path}",
                headers={
                    "Content-Type": "application/json;charset=UTF-8", "authorization": f"Bearer {token}",
                    "api-id": api_id, "cont-yn": "N", "next-key": "",
                },
                json=body,
            )
            response.raise_for_status()
            payload = response.json()
            code = str(payload.get("return_code", ""))
            message = str(payload.get("return_msg", ""))
            if str(currency).upper() != "KRW" and (code.lstrip("-") == "1903" or "1903:" in message):
                continue
            _raise_kiwoom_error(payload, "daily price")
            if payload.get(list_key):
                break
        start, end = start_date.replace("-", ""), end_date.replace("-", "")
        prices = [
            Price(
                open=_number(item.get("open_pric")), close=_number(item.get("cur_prc")),
                high=_number(item.get("high_pric")), low=_number(item.get("low_pric")),
                volume=int(_number(item.get(volume_key))),
                time=f"{item['dt'][:4]}-{item['dt'][4:6]}-{item['dt'][6:8]}",
            )
            for item in payload.get(list_key, []) if start <= str(item.get("dt", "")) <= end
        ]
        return sorted(prices, key=lambda price: price.time)

    def fetch_basic_metrics(self, symbol: str, currency: str) -> dict[str, float | None]:
        if str(currency).upper() != "KRW":
            return {}
        response = self.http_client.post(
            f"{self.base_url}/api/dostk/stkinfo",
            headers={
                "Content-Type": "application/json;charset=UTF-8",
                "authorization": f"Bearer {self._access_token()}", "api-id": "ka10001",
                "cont-yn": "N", "next-key": "",
            },
            json={"stk_cd": symbol},
        )
        response.raise_for_status()
        payload = response.json()
        _raise_kiwoom_error(payload, "basic metrics")
        fields = {
            "price_to_earnings_ratio": "per", "price_to_book_ratio": "pbr",
            "earnings_per_share": "eps", "return_on_equity": "roe", "book_value_per_share": "bps",
            "revenue": "sale_amt", "operating_income": "bus_pro", "net_income": "cup_nga",
        }
        return {name: _optional_number(payload.get(field)) for name, field in fields.items()}

    def _fetch_domestic_positions(self, token: str) -> list[PortfolioPositionInput]:
        positions: list[PortfolioPositionInput] = []
        continuation = "N"
        next_key = ""
        seen_keys: set[str] = set()

        for _ in range(100):
            response = self.http_client.post(
                f"{self.base_url}/api/dostk/acnt",
                headers={
                    "Content-Type": "application/json;charset=UTF-8",
                    "authorization": f"Bearer {token}",
                    "api-id": "kt00018",
                    "cont-yn": continuation,
                    "next-key": next_key,
                },
                json={"qry_tp": "1", "dmst_stex_tp": "KRX"},
            )
            response.raise_for_status()
            payload = response.json()
            return_code = payload.get("return_code")
            if return_code not in (None, 0, "0"):
                raise RuntimeError(
                    f"Kiwoom balance request failed: {payload.get('return_msg', return_code)}"
                )

            for item in payload.get("acnt_evlt_remn_indv_tot", []):
                quantity = _number(item.get("rmnd_qty"))
                if quantity <= 0:
                    continue
                symbol = _normalize_stock_code(item.get("stk_cd"))
                positions.append(
                    PortfolioPositionInput(
                        symbol=symbol,
                        name=str(item.get("stk_nm") or symbol).strip(),
                        asset_type=AssetType.STOCK,
                        quantity=quantity,
                        average_cost=_number(item.get("pur_pric")),
                        current_price=_number(item.get("cur_prc")),
                        currency=Currency.KRW,
                        source=self.source,
                        external_id=f"KRX:{symbol}",
                    )
                )

            if response.headers.get("cont-yn", "N").upper() != "Y":
                return positions
            next_key = response.headers.get("next-key", "").strip()
            if not next_key or next_key in seen_keys:
                raise RuntimeError("Kiwoom pagination returned an invalid next-key")
            seen_keys.add(next_key)
            continuation = "Y"

        raise RuntimeError("Kiwoom balance pagination exceeded 100 pages")

    def _fetch_domestic_cash(self, token: str) -> PortfolioPositionInput:
        response = self.http_client.post(
            f"{self.base_url}/api/dostk/acnt",
            headers={
                "Content-Type": "application/json;charset=UTF-8",
                "authorization": f"Bearer {token}",
                "api-id": "kt00001",
                "cont-yn": "N",
                "next-key": "",
            },
            json={"qry_tp": "3"},
        )
        response.raise_for_status()
        payload = response.json()
        _raise_kiwoom_error(payload, "domestic cash balance")
        return PortfolioPositionInput(
            symbol="KRW",
            name="키움 KRW 예수금",
            asset_type=AssetType.CASH,
            quantity=_number(payload.get("entr")),
            average_cost=1,
            current_price=1,
            currency=Currency.KRW,
            source=self.source,
            external_id="CASH:KRW",
        )

    def _fetch_us_positions(self, token: str) -> list[PortfolioPositionInput]:
        positions: list[PortfolioPositionInput] = []
        continuation = "N"
        next_key = ""
        seen_keys: set[str] = set()

        for _ in range(100):
            response = self.http_client.post(
                f"{self.base_url}/api/us/acnt",
                headers={
                    "Content-Type": "application/json;charset=UTF-8",
                    "authorization": f"Bearer {token}",
                    "api-id": "ust21070",
                    "cont-yn": continuation,
                    "next-key": next_key,
                },
                json={"stex_tp": "", "stk_cd": ""},
            )
            response.raise_for_status()
            payload = response.json()
            return_code = payload.get("return_code")
            if return_code not in (None, 0, "0"):
                raise RuntimeError(
                    f"Kiwoom US balance request failed: {payload.get('return_msg', return_code)}"
                )

            for item in payload.get("result_list", []):
                quantity = _number(item.get("poss_qty"))
                if quantity <= 0:
                    continue
                symbol = str(item.get("stk_cd") or "").strip().upper()
                positions.append(
                    PortfolioPositionInput(
                        symbol=symbol,
                        name=str(item.get("frgn_stk_nm") or symbol).strip(),
                        asset_type=AssetType.STOCK,
                        quantity=quantity,
                        average_cost=_number(item.get("frgn_stk_book_uv")),
                        current_price=_number(item.get("now_pric")),
                        currency=item.get("crnc_code") or payload.get("crnc_code") or "USD",
                        fx_rate_to_krw=_optional_positive_number(item.get("exch_rate")),
                        source=self.source,
                        external_id=f"US:{symbol}",
                    )
                )

            if response.headers.get("cont-yn", "N").upper() != "Y":
                return positions
            next_key = response.headers.get("next-key", "").strip()
            if not next_key or next_key in seen_keys:
                raise RuntimeError("Kiwoom US pagination returned an invalid next-key")
            seen_keys.add(next_key)
            continuation = "Y"

        raise RuntimeError("Kiwoom US balance pagination exceeded 100 pages")

    def _fetch_us_cash(self, token: str, fx_rate_to_krw: float | None) -> PortfolioPositionInput:
        response = self.http_client.post(
            f"{self.base_url}/api/us/acnt",
            headers={
                "Content-Type": "application/json;charset=UTF-8",
                "authorization": f"Bearer {token}",
                "api-id": "ust21110",
                "cont-yn": "N",
                "next-key": "",
            },
            json={},
        )
        response.raise_for_status()
        payload = response.json()
        _raise_kiwoom_error(payload, "US cash balance")
        usd = next(
            (
                item
                for item in payload.get("result_list", [])
                if str(item.get("crnc_code", "")).strip().upper() == "USD"
            ),
            {},
        )
        return PortfolioPositionInput(
            symbol="USD",
            name="키움 USD 예수금",
            asset_type=AssetType.CASH,
            quantity=_number(usd.get("fc_entra")),
            average_cost=1,
            current_price=1,
            currency=Currency.USD,
            fx_rate_to_krw=fx_rate_to_krw,
            source=self.source,
            external_id="CASH:USD",
        )


def _number(value: Any) -> float:
    if value in (None, ""):
        return 0.0
    return abs(float(str(value).replace(",", "")))


def _optional_positive_number(value: Any) -> float | None:
    number = _number(value)
    return number if number > 0 else None


def _optional_number(value: Any) -> float | None:
    if value in (None, "", "-"):
        return None
    try:
        return float(str(value).replace(",", "").replace("%", ""))
    except ValueError:
        return None


def _raise_kiwoom_error(payload: dict, operation: str) -> None:
    code = payload.get("return_code")
    if code not in (None, 0, "0"):
        raise RuntimeError(f"Kiwoom {operation} request failed: {payload.get('return_msg', code)}")


def _normalize_stock_code(value: Any) -> str:
    code = str(value or "").strip().upper()
    if len(code) == 7 and code[0] in {"A", "J", "Q"}:
        return code[1:]
    return code
