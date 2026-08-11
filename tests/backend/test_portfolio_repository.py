from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.backend.database.connection import Base
from app.backend.database.models import AssetPosition
from app.backend.models.portfolio import AssetType, PortfolioPositionInput
from app.backend.repositories.portfolio_repository import PortfolioRepository


def make_repository() -> PortfolioRepository:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    return PortfolioRepository(session)


def test_upsert_position_creates_then_updates_same_asset():
    repository = make_repository()
    original = PortfolioPositionInput(
        symbol="AAPL",
        name="Apple",
        asset_type=AssetType.STOCK,
        quantity=2,
        average_cost=100,
        current_price=120,
    )
    updated = original.model_copy(update={"quantity": 3, "current_price": 125})

    created = repository.upsert(original)
    saved = repository.upsert(updated)

    assert created.id == saved.id
    assert saved.quantity == 3
    assert saved.current_price == 125
    assert len(repository.list_all()) == 1


def test_delete_position_returns_whether_a_position_existed():
    repository = make_repository()
    position = repository.upsert(
        PortfolioPositionInput(
            symbol="BTC",
            name="Bitcoin",
            asset_type=AssetType.CRYPTO,
            quantity=0.1,
            average_cost=50_000,
            current_price=60_000,
        )
    )

    assert repository.delete(position.id) is True
    assert repository.delete(position.id) is False
    assert repository.list_all() == []


def test_repository_persists_kiwoom_exchange_rate_with_us_position():
    repository = make_repository()

    saved = repository.upsert(
        PortfolioPositionInput(
            symbol="AAPL",
            name="Apple",
            asset_type=AssetType.STOCK,
            quantity=3,
            average_cost=200,
            current_price=220,
            currency="USD",
            fx_rate_to_krw=1524.5,
            source="kiwoom",
            external_id="US:AAPL",
        )
    )

    assert saved.fx_rate_to_krw == 1524.5
    assert repository.list_all()[0].fx_rate_to_krw == 1524.5
