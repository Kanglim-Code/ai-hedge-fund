from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AssetType(str, Enum):
    STOCK = "stock"
    CRYPTO = "crypto"


class PortfolioPositionInput(BaseModel):
    symbol: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=200)
    asset_type: AssetType
    quantity: float = Field(ge=0)
    average_cost: float = Field(ge=0)
    current_price: float = Field(ge=0)
    currency: str = Field(default="USD", min_length=3, max_length=3)

    @field_validator("symbol")
    @classmethod
    def normalize_symbol(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("currency")
    @classmethod
    def normalize_currency(cls, value: str) -> str:
        normalized = value.strip().upper()
        if normalized != "USD":
            raise ValueError("Only USD portfolios are supported until FX conversion is available")
        return normalized


class PortfolioPositionResponse(PortfolioPositionInput):
    model_config = ConfigDict(from_attributes=True)

    id: Optional[int] = None
    market_value: float
    cost_basis: float
    unrealized_pnl: float
    unrealized_pnl_percent: Optional[float]


class PortfolioSummary(BaseModel):
    total_market_value: float
    total_cost_basis: float
    total_unrealized_pnl: float
    total_unrealized_pnl_percent: Optional[float]
    allocation_by_asset_type: Dict[AssetType, float]
    positions: List[PortfolioPositionResponse]
