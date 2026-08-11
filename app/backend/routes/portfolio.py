from collections.abc import Iterator

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.backend.database.connection import get_db
from app.backend.database.models import AssetPosition
from app.backend.integrations import ReadOnlyPortfolioConnector
from app.backend.models.portfolio import (
    ConnectionStatus,
    PortfolioPositionInput,
    PortfolioPositionResponse,
    PortfolioSummary,
    PortfolioSyncRequest,
    SyncSourceResult,
)
from app.backend.repositories.portfolio_repository import PortfolioRepository
from app.backend.services.portfolio_dashboard import calculate_portfolio_summary
from app.backend.services.portfolio_settings import PortfolioSettings
from app.backend.services.portfolio_sync import PortfolioSyncService

router = APIRouter(prefix="/portfolio")


def get_settings() -> PortfolioSettings:
    return PortfolioSettings.from_env()


def get_connectors() -> Iterator[dict[str, ReadOnlyPortfolioConnector]]:
    connectors = get_settings().connectors()
    try:
        yield connectors
    finally:
        for connector in connectors.values():
            close = getattr(connector, "close", None)
            if callable(close):
                close()


def _position_input(record: AssetPosition) -> PortfolioPositionInput:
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


def _position_response(record: AssetPosition) -> PortfolioPositionResponse:
    position = _position_input(record)
    calculated = calculate_portfolio_summary(
        [position],
        base_currency=position.currency,
    ).positions[0]
    return calculated.model_copy(update={"id": record.id})


@router.get("", response_model=PortfolioSummary)
def get_portfolio(
    db: Session = Depends(get_db),
    settings: PortfolioSettings = Depends(get_settings),
) -> PortfolioSummary:
    records = PortfolioRepository(db).list_all()
    summary = calculate_portfolio_summary(
        (_position_input(record) for record in records),
        base_currency=settings.base_currency,
        exchange_rates=settings.exchange_rates,
    )
    positions = [
        position.model_copy(update={"id": record.id})
        for position, record in zip(summary.positions, records)
    ]
    return summary.model_copy(update={"positions": positions})


@router.get("/connections", response_model=list[ConnectionStatus])
def get_connection_statuses(
    settings: PortfolioSettings = Depends(get_settings),
) -> list[ConnectionStatus]:
    return settings.connection_statuses()


@router.post("/sync", response_model=list[SyncSourceResult])
def sync_portfolio(
    request: PortfolioSyncRequest,
    db: Session = Depends(get_db),
    connectors: dict[str, ReadOnlyPortfolioConnector] = Depends(get_connectors),
) -> list[SyncSourceResult]:
    sources = request.sources if request.sources is not None else ["kiwoom", "bithumb"]
    invalid = sorted(set(sources) - {"kiwoom", "bithumb"})
    if invalid:
        raise HTTPException(status_code=400, detail=f"Unsupported sources: {', '.join(invalid)}")
    return PortfolioSyncService(PortfolioRepository(db), connectors).sync(sources)


@router.post(
    "/positions",
    response_model=PortfolioPositionResponse,
    status_code=status.HTTP_201_CREATED,
)
def upsert_position(
    position: PortfolioPositionInput,
    db: Session = Depends(get_db),
) -> PortfolioPositionResponse:
    record = PortfolioRepository(db).upsert(position)
    return _position_response(record)


@router.delete("/positions/{position_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_position(
    position_id: int,
    db: Session = Depends(get_db),
) -> Response:
    if not PortfolioRepository(db).delete(position_id):
        raise HTTPException(status_code=404, detail="Position not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
