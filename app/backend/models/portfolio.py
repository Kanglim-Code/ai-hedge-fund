from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class AssetType(str, Enum):
    STOCK = "stock"
    CRYPTO = "crypto"
    CASH = "cash"


class Currency(str, Enum):
    KRW = "KRW"
    USD = "USD"
    JPY = "JPY"


class PortfolioPositionInput(BaseModel):
    symbol: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=200)
    asset_type: AssetType
    quantity: float = Field(ge=0)
    average_cost: float = Field(ge=0)
    current_price: float = Field(ge=0)
    currency: Currency = Currency.USD
    fx_rate_to_krw: Optional[float] = Field(default=None, gt=0)
    source: str = Field(default="manual", min_length=1, max_length=30, pattern=r"^[a-z0-9_-]+$")
    external_id: Optional[str] = Field(default=None, max_length=100)
    synced_at: Optional[datetime] = None

    @field_validator("symbol")
    @classmethod
    def normalize_symbol(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value: str | Currency) -> str:
        if isinstance(value, Currency):
            return value.value
        return str(value).strip().upper()

    @field_validator("source", mode="before")
    @classmethod
    def normalize_source(cls, value: str) -> str:
        return value.strip().lower()

    @model_validator(mode="after")
    def set_default_external_id(self) -> "PortfolioPositionInput":
        if not self.external_id:
            self.external_id = f"{self.asset_type.value}:{self.symbol}"
        return self


class PortfolioPositionResponse(PortfolioPositionInput):
    model_config = ConfigDict(from_attributes=True)

    id: Optional[int] = None
    market_value: float
    cost_basis: float
    unrealized_pnl: float
    unrealized_pnl_percent: Optional[float]
    market_value_base: Optional[float]
    cost_basis_base: Optional[float]
    unrealized_pnl_base: Optional[float]


class CurrencyTotals(BaseModel):
    market_value: float = 0
    cost_basis: float = 0
    unrealized_pnl: float = 0


class PortfolioSummary(BaseModel):
    base_currency: Currency
    exchange_rates: Dict[Currency, float]
    missing_exchange_rates: List[Currency]
    total_market_value: float
    total_cost_basis: float
    total_unrealized_pnl: float
    total_unrealized_pnl_percent: Optional[float]
    totals_by_currency: Dict[Currency, CurrencyTotals]
    allocation_by_asset_type: Dict[AssetType, float]
    positions: List[PortfolioPositionResponse]


class SyncSourceResult(BaseModel):
    source: str
    status: str
    synced_positions: int = 0
    message: Optional[str] = None


class PortfolioSyncRequest(BaseModel):
    sources: Optional[List[str]] = None


class ConnectionStatus(BaseModel):
    source: str
    configured: bool
    read_only: bool = True
    supported_currencies: List[Currency]
    note: Optional[str] = None
