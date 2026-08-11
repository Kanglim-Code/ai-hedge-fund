from collections import defaultdict
from typing import Iterable

from app.backend.models.portfolio import (
    AssetType,
    PortfolioPositionInput,
    PortfolioPositionResponse,
    PortfolioSummary,
)


def calculate_portfolio_summary(
    positions: Iterable[PortfolioPositionInput],
) -> PortfolioSummary:
    enriched_positions: list[PortfolioPositionResponse] = []
    allocation_values: dict[AssetType, float] = defaultdict(float)
    total_market_value = 0.0
    total_cost_basis = 0.0

    for position in positions:
        market_value = position.quantity * position.current_price
        cost_basis = position.quantity * position.average_cost
        unrealized_pnl = market_value - cost_basis
        unrealized_pnl_percent = (
            unrealized_pnl / cost_basis * 100 if cost_basis else None
        )

        enriched_positions.append(
            PortfolioPositionResponse(
                **position.model_dump(),
                market_value=market_value,
                cost_basis=cost_basis,
                unrealized_pnl=unrealized_pnl,
                unrealized_pnl_percent=unrealized_pnl_percent,
            )
        )
        allocation_values[position.asset_type] += market_value
        total_market_value += market_value
        total_cost_basis += cost_basis

    total_unrealized_pnl = total_market_value - total_cost_basis
    allocation = {
        asset_type: value / total_market_value * 100
        for asset_type, value in allocation_values.items()
        if total_market_value
    }

    return PortfolioSummary(
        total_market_value=total_market_value,
        total_cost_basis=total_cost_basis,
        total_unrealized_pnl=total_unrealized_pnl,
        total_unrealized_pnl_percent=(
            total_unrealized_pnl / total_cost_basis * 100
            if total_cost_basis
            else None
        ),
        allocation_by_asset_type=allocation,
        positions=enriched_positions,
    )
