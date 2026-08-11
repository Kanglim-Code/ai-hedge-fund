import pytest

from app.backend.models.portfolio import AssetType, PortfolioPositionInput
from app.backend.services.portfolio_dashboard import calculate_portfolio_summary


def test_calculate_portfolio_summary_combines_stock_and_crypto_positions():
    positions = [
        PortfolioPositionInput(
            symbol="AAPL",
            name="Apple",
            asset_type=AssetType.STOCK,
            quantity=2,
            average_cost=100,
            current_price=120,
        ),
        PortfolioPositionInput(
            symbol="BTC",
            name="Bitcoin",
            asset_type=AssetType.CRYPTO,
            quantity=0.1,
            average_cost=50_000,
            current_price=60_000,
        ),
    ]

    summary = calculate_portfolio_summary(positions)

    assert summary.total_market_value == pytest.approx(6_240)
    assert summary.total_cost_basis == pytest.approx(5_200)
    assert summary.total_unrealized_pnl == pytest.approx(1_040)
    assert summary.total_unrealized_pnl_percent == pytest.approx(20)
    assert summary.allocation_by_asset_type[AssetType.STOCK] == pytest.approx(240 / 6_240 * 100)
    assert summary.allocation_by_asset_type[AssetType.CRYPTO] == pytest.approx(6_000 / 6_240 * 100)
    assert summary.positions[0].market_value == pytest.approx(240)
    assert summary.positions[1].unrealized_pnl == pytest.approx(1_000)


def test_calculate_portfolio_summary_handles_empty_portfolio():
    summary = calculate_portfolio_summary([])

    assert summary.total_market_value == 0
    assert summary.total_cost_basis == 0
    assert summary.total_unrealized_pnl == 0
    assert summary.total_unrealized_pnl_percent is None
    assert summary.allocation_by_asset_type == {}
    assert summary.positions == []


def test_portfolio_position_normalizes_symbol_and_rejects_negative_values():
    position = PortfolioPositionInput(
        symbol=" btc ",
        name="Bitcoin",
        asset_type=AssetType.CRYPTO,
        quantity=0.25,
        average_cost=50_000,
        current_price=60_000,
    )

    assert position.symbol == "BTC"

    with pytest.raises(ValueError):
        PortfolioPositionInput(
            symbol="AAPL",
            name="Apple",
            asset_type=AssetType.STOCK,
            quantity=-1,
            average_cost=100,
            current_price=120,
        )

    with pytest.raises(ValueError, match="USD"):
        PortfolioPositionInput(
            symbol="005930",
            name="Samsung Electronics",
            asset_type=AssetType.STOCK,
            quantity=1,
            average_cost=70_000,
            current_price=75_000,
            currency="KRW",
        )
