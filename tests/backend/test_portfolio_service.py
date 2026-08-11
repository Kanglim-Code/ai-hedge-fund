import pytest

from app.backend.models.portfolio import AssetType, Currency, PortfolioPositionInput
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


def test_calculate_portfolio_summary_converts_krw_usd_and_future_jpy_to_krw():
    positions = [
        PortfolioPositionInput(
            symbol="005930",
            name="Samsung Electronics",
            asset_type=AssetType.STOCK,
            quantity=10,
            average_cost=70_000,
            current_price=75_000,
            currency=Currency.KRW,
        ),
        PortfolioPositionInput(
            symbol="AAPL",
            name="Apple",
            asset_type=AssetType.STOCK,
            quantity=1,
            average_cost=200,
            current_price=220,
            currency=Currency.USD,
        ),
        PortfolioPositionInput(
            symbol="7203",
            name="Toyota",
            asset_type=AssetType.STOCK,
            quantity=1,
            average_cost=2_500,
            current_price=2_700,
            currency=Currency.JPY,
        ),
    ]

    summary = calculate_portfolio_summary(
        positions,
        base_currency=Currency.KRW,
        exchange_rates={Currency.KRW: 1, Currency.USD: 1_400, Currency.JPY: 9.5},
    )

    assert summary.base_currency == Currency.KRW
    assert summary.total_market_value == pytest.approx(1_083_650)
    assert summary.totals_by_currency[Currency.USD].market_value == 220
    assert summary.totals_by_currency[Currency.JPY].market_value == 2_700
    assert summary.positions[1].market_value_base == pytest.approx(308_000)
    assert summary.missing_exchange_rates == []


def test_calculate_portfolio_summary_reports_missing_fx_rate_without_mixing_money():
    position = PortfolioPositionInput(
        symbol="AAPL",
        name="Apple",
        asset_type=AssetType.STOCK,
        quantity=1,
        average_cost=200,
        current_price=220,
        currency=Currency.USD,
    )

    summary = calculate_portfolio_summary(
        [position],
        base_currency=Currency.KRW,
        exchange_rates={Currency.KRW: 1},
    )

    assert summary.total_market_value == 0
    assert summary.missing_exchange_rates == [Currency.USD]
    assert summary.positions[0].market_value_base is None


def test_calculate_portfolio_summary_uses_broker_position_fx_rate_for_krw_valuation():
    position = PortfolioPositionInput(
        symbol="AAPL",
        name="Apple",
        asset_type=AssetType.STOCK,
        quantity=3,
        average_cost=200,
        current_price=220,
        currency=Currency.USD,
        fx_rate_to_krw=1524.5,
        source="kiwoom",
        external_id="US:AAPL",
    )

    summary = calculate_portfolio_summary(
        [position],
        base_currency=Currency.KRW,
        exchange_rates={Currency.KRW: 1, Currency.USD: 1400},
    )

    assert summary.total_market_value == pytest.approx(3 * 220 * 1524.5)
    assert summary.positions[0].market_value_base == pytest.approx(3 * 220 * 1524.5)
    assert summary.exchange_rates[Currency.USD] == pytest.approx(1524.5)
    assert summary.missing_exchange_rates == []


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

    assert PortfolioPositionInput(
        symbol="005930",
        name="Samsung Electronics",
        asset_type=AssetType.STOCK,
        quantity=1,
        average_cost=70_000,
        current_price=75_000,
        currency="krw",
    ).currency == Currency.KRW
