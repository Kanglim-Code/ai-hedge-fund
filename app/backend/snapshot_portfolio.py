from __future__ import annotations

import os

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.backend.database.connection import get_db
from app.backend.database.models import AssetPosition
from app.backend.models.portfolio import ConnectionStatus, Currency, PortfolioPositionInput, PortfolioSummary
from app.backend.services.portfolio_dashboard import calculate_portfolio_summary

router = APIRouter(prefix="/portfolio", tags=["portfolio"])


def _number(name: str) -> float | None:
    raw = os.getenv(name, "").strip()
    if not raw:
        return None
    value = float(raw)
    return value if value > 0 else None


def _rates(base: Currency) -> dict[Currency, float]:
    usd_krw = _number("FX_USD_KRW")
    jpy_krw = _number("FX_JPY_KRW")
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


def _position(record: AssetPosition) -> PortfolioPositionInput:
    return PortfolioPositionInput(
        symbol=record.symbol,
        name=record.name,
        asset_type=record.asset_type,
        quantity=record.quantity,
        average_cost=record.average_cost,
        current_price=record.current_price,
        currency=record.currency,
        fx_rate_to_krw=record.fx_rate_to_krw,
        source=record.source,
        external_id=record.external_id,
        synced_at=record.synced_at,
    )


@router.get("", response_model=PortfolioSummary)
def get_portfolio(db: Session = Depends(get_db)) -> PortfolioSummary:
    records = db.query(AssetPosition).order_by(AssetPosition.id).all()
    base = Currency(os.getenv("PORTFOLIO_BASE_CURRENCY", "KRW").upper())
    summary = calculate_portfolio_summary(
        (_position(record) for record in records),
        base_currency=base,
        exchange_rates=_rates(base),
    )
    positions = [
        position.model_copy(update={"id": record.id})
        for position, record in zip(summary.positions, records)
    ]
    return summary.model_copy(update={"positions": positions})


@router.get("/connections", response_model=list[ConnectionStatus])
def get_connections(db: Session = Depends(get_db)) -> list[ConnectionStatus]:
    sources = {source for (source,) in db.query(AssetPosition.source).distinct().all()}
    return [
        ConnectionStatus(
            source="kiwoom",
            configured="kiwoom" in sources,
            supported_currencies=[Currency.KRW, Currency.USD],
            note="로컬 PC에서 게시된 조회 전용 스냅샷",
        ),
        ConnectionStatus(
            source="bithumb",
            configured="bithumb" in sources,
            supported_currencies=[Currency.KRW],
            note="로컬 PC에서 게시된 조회 전용 스냅샷",
        ),
    ]
