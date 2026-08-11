from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.backend.database.connection import get_db
from app.backend.database.models import AssetPosition
from app.backend.models.portfolio import (
    PortfolioPositionInput,
    PortfolioPositionResponse,
    PortfolioSummary,
)
from app.backend.repositories.portfolio_repository import PortfolioRepository
from app.backend.services.portfolio_dashboard import calculate_portfolio_summary

router = APIRouter(prefix="/portfolio")


def _position_input(record: AssetPosition) -> PortfolioPositionInput:
    return PortfolioPositionInput(
        symbol=record.symbol,
        name=record.name,
        asset_type=record.asset_type,
        quantity=record.quantity,
        average_cost=record.average_cost,
        current_price=record.current_price,
        currency=record.currency,
    )


def _position_response(record: AssetPosition) -> PortfolioPositionResponse:
    calculated = calculate_portfolio_summary([_position_input(record)]).positions[0]
    return calculated.model_copy(update={"id": record.id})


@router.get("", response_model=PortfolioSummary)
def get_portfolio(db: Session = Depends(get_db)) -> PortfolioSummary:
    records = PortfolioRepository(db).list_all()
    summary = calculate_portfolio_summary(_position_input(record) for record in records)
    ids = [record.id for record in records]
    positions = [
        position.model_copy(update={"id": position_id})
        for position, position_id in zip(summary.positions, ids)
    ]
    return summary.model_copy(update={"positions": positions})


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
