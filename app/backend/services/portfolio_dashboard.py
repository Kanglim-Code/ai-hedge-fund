from collections import defaultdict
from typing import Iterable, Mapping

from app.backend.models.portfolio import (
    AssetType,
    Currency,
    CurrencyTotals,
    PortfolioPositionInput,
    PortfolioPositionResponse,
    PortfolioSummary,
)


def calculate_portfolio_summary(
    positions: Iterable[PortfolioPositionInput],
    base_currency: Currency = Currency.USD,
    exchange_rates: Mapping[Currency, float] | None = None,
) -> PortfolioSummary:
    position_list = list(positions)
    rates = dict(exchange_rates or {})
    rates[base_currency] = 1.0
    if base_currency == Currency.KRW:
        for position in position_list:
            if position.fx_rate_to_krw is not None:
                rates[position.currency] = position.fx_rate_to_krw
    enriched_positions: list[PortfolioPositionResponse] = []
    allocation_values: dict[AssetType, float] = defaultdict(float)
    totals_by_currency: dict[Currency, CurrencyTotals] = {}
    missing_rates: set[Currency] = set()
    total_market_value = 0.0
    total_cost_basis = 0.0

    for position in position_list:
        market_value = position.quantity * position.current_price
        cost_basis = position.quantity * position.average_cost
        unrealized_pnl = market_value - cost_basis
        unrealized_pnl_percent = unrealized_pnl / cost_basis * 100 if cost_basis else None

        native_totals = totals_by_currency.setdefault(position.currency, CurrencyTotals())
        native_totals.market_value += market_value
        native_totals.cost_basis += cost_basis
        native_totals.unrealized_pnl += unrealized_pnl

        rate = (
            position.fx_rate_to_krw
            if base_currency == Currency.KRW and position.fx_rate_to_krw is not None
            else rates.get(position.currency)
        )
        if rate is None:
            missing_rates.add(position.currency)
            market_value_base = None
            cost_basis_base = None
            unrealized_pnl_base = None
        else:
            market_value_base = market_value * rate
            cost_basis_base = cost_basis * rate
            unrealized_pnl_base = unrealized_pnl * rate
            allocation_values[position.asset_type] += market_value_base
            total_market_value += market_value_base
            total_cost_basis += cost_basis_base

        enriched_positions.append(
            PortfolioPositionResponse(
                **position.model_dump(),
                market_value=market_value,
                cost_basis=cost_basis,
                unrealized_pnl=unrealized_pnl,
                unrealized_pnl_percent=unrealized_pnl_percent,
                market_value_base=market_value_base,
                cost_basis_base=cost_basis_base,
                unrealized_pnl_base=unrealized_pnl_base,
            )
        )

    total_unrealized_pnl = total_market_value - total_cost_basis
    allocation = {
        asset_type: value / total_market_value * 100
        for asset_type, value in allocation_values.items()
        if total_market_value
    }

    return PortfolioSummary(
        base_currency=base_currency,
        exchange_rates=rates,
        missing_exchange_rates=sorted(missing_rates, key=lambda currency: currency.value),
        total_market_value=total_market_value,
        total_cost_basis=total_cost_basis,
        total_unrealized_pnl=total_unrealized_pnl,
        total_unrealized_pnl_percent=(
            total_unrealized_pnl / total_cost_basis * 100 if total_cost_basis else None
        ),
        totals_by_currency=totals_by_currency,
        allocation_by_asset_type=allocation,
        positions=enriched_positions,
    )
