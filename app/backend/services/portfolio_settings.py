import os
from dataclasses import dataclass

from dotenv import load_dotenv

from app.backend.integrations import ReadOnlyPortfolioConnector
from app.backend.integrations.bithumb import BithumbClient
from app.backend.integrations.kiwoom import KiwoomClient
from app.backend.models.portfolio import ConnectionStatus, Currency

load_dotenv()


@dataclass(frozen=True)
class PortfolioSettings:
    base_currency: Currency
    exchange_rates: dict[Currency, float]
    kiwoom_app_key: str | None
    kiwoom_secret_key: str | None
    kiwoom_mock: bool
    bithumb_access_key: str | None
    bithumb_secret_key: str | None

    @classmethod
    def from_env(cls) -> "PortfolioSettings":
        base_currency = Currency(os.getenv("PORTFOLIO_BASE_CURRENCY", "KRW").upper())
        usd_krw = _positive_float("FX_USD_KRW")
        jpy_krw = _positive_float("FX_JPY_KRW")
        rates = _rates_for_base(base_currency, usd_krw=usd_krw, jpy_krw=jpy_krw)
        return cls(
            base_currency=base_currency,
            exchange_rates=rates,
            kiwoom_app_key=_secret("KIWOOM_APP_KEY"),
            kiwoom_secret_key=_secret("KIWOOM_SECRET_KEY"),
            kiwoom_mock=os.getenv("KIWOOM_MOCK", "false").lower() in {"1", "true", "yes"},
            bithumb_access_key=_secret("BITHUMB_ACCESS_KEY"),
            bithumb_secret_key=_secret("BITHUMB_SECRET_KEY"),
        )

    def connectors(self) -> dict[str, ReadOnlyPortfolioConnector]:
        connectors: dict[str, ReadOnlyPortfolioConnector] = {}
        if self.kiwoom_app_key and self.kiwoom_secret_key:
            connectors["kiwoom"] = KiwoomClient(
                app_key=self.kiwoom_app_key,
                secret_key=self.kiwoom_secret_key,
                mock=self.kiwoom_mock,
            )
        if self.bithumb_access_key and self.bithumb_secret_key:
            connectors["bithumb"] = BithumbClient(
                access_key=self.bithumb_access_key,
                secret_key=self.bithumb_secret_key,
            )
        return connectors

    def connection_statuses(self) -> list[ConnectionStatus]:
        return [
            ConnectionStatus(
                source="kiwoom",
                configured=bool(self.kiwoom_app_key and self.kiwoom_secret_key),
                supported_currencies=[Currency.KRW, Currency.USD],
                note="키움 REST의 국내주식(KRX)과 미국주식 잔고를 조회하고 미국주식 응답 환율로 KRW 평가액을 계산합니다.",
            ),
            ConnectionStatus(
                source="bithumb",
                configured=bool(self.bithumb_access_key and self.bithumb_secret_key),
                supported_currencies=[Currency.KRW],
                note="전체 자산과 KRW 마켓 현재가를 조회하며 주문·출금 API는 사용하지 않습니다.",
            ),
        ]


def _secret(name: str) -> str | None:
    value = os.getenv(name, "").strip()
    return value or None


def _positive_float(name: str) -> float | None:
    raw = os.getenv(name, "").strip()
    if not raw:
        return None
    value = float(raw)
    if value <= 0:
        raise ValueError(f"{name} must be positive")
    return value


def _rates_for_base(
    base: Currency,
    usd_krw: float | None,
    jpy_krw: float | None,
) -> dict[Currency, float]:
    rates: dict[Currency, float] = {base: 1.0}
    if base == Currency.KRW:
        if usd_krw:
            rates[Currency.USD] = usd_krw
        if jpy_krw:
            rates[Currency.JPY] = jpy_krw
    elif base == Currency.USD and usd_krw:
        rates[Currency.KRW] = 1 / usd_krw
        if jpy_krw:
            rates[Currency.JPY] = jpy_krw / usd_krw
    elif base == Currency.JPY and jpy_krw:
        rates[Currency.KRW] = 1 / jpy_krw
        if usd_krw:
            rates[Currency.USD] = usd_krw / jpy_krw
    return rates
