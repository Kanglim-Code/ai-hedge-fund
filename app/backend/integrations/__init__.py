"""Read-only broker and exchange integrations for portfolio synchronization."""

from typing import Protocol

from app.backend.models.portfolio import PortfolioPositionInput


class ReadOnlyPortfolioConnector(Protocol):
    source: str

    def fetch_positions(self) -> list[PortfolioPositionInput]: ...
