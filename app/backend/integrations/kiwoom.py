from typing import Any

import httpx

from app.backend.models.portfolio import AssetType, Currency, PortfolioPositionInput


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
        return self._fetch_domestic_positions(token) + self._fetch_us_positions(token)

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


def _number(value: Any) -> float:
    if value in (None, ""):
        return 0.0
    return abs(float(str(value).replace(",", "")))


def _optional_positive_number(value: Any) -> float | None:
    number = _number(value)
    return number if number > 0 else None


def _normalize_stock_code(value: Any) -> str:
    code = str(value or "").strip().upper()
    if len(code) == 7 and code[0] in {"A", "J", "Q"}:
        return code[1:]
    return code
