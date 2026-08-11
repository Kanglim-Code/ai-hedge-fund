from collections.abc import Mapping, Sequence

from app.backend.integrations import ReadOnlyPortfolioConnector
from app.backend.models.portfolio import SyncSourceResult
from app.backend.repositories.portfolio_repository import PortfolioRepository


class PortfolioSyncService:
    def __init__(
        self,
        repository: PortfolioRepository,
        connectors: Mapping[str, ReadOnlyPortfolioConnector],
    ):
        self.repository = repository
        self.connectors = dict(connectors)

    def sync(self, sources: Sequence[str] | None = None) -> list[SyncSourceResult]:
        selected = list(sources) if sources is not None else list(self.connectors)
        results: list[SyncSourceResult] = []
        for source in selected:
            connector = self.connectors.get(source)
            if connector is None:
                results.append(
                    SyncSourceResult(
                        source=source,
                        status="not_configured",
                        message="API credentials are not configured",
                    )
                )
                continue
            try:
                positions = connector.fetch_positions()
                self.repository.replace_source(source, positions)
                results.append(
                    SyncSourceResult(
                        source=source,
                        status="success",
                        synced_positions=len(positions),
                    )
                )
            except Exception as exc:
                results.append(
                    SyncSourceResult(
                        source=source,
                        status="error",
                        message=str(exc),
                    )
                )
            finally:
                close = getattr(connector, "close", None)
                if callable(close):
                    close()
        return results
