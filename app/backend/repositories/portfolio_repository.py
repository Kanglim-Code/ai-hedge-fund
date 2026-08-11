from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.backend.database.models import AssetPosition
from app.backend.models.portfolio import PortfolioPositionInput


class PortfolioRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_all(self) -> list[AssetPosition]:
        return (
            self.db.query(AssetPosition)
            .order_by(AssetPosition.asset_type, AssetPosition.symbol)
            .all()
        )

    def upsert(self, position: PortfolioPositionInput) -> AssetPosition:
        record = (
            self.db.query(AssetPosition)
            .filter(
                AssetPosition.source == position.source,
                AssetPosition.external_id == position.external_id,
            )
            .one_or_none()
        )
        values = position.model_dump(mode="python")
        if record is None:
            record = AssetPosition(**values)
            self.db.add(record)
        else:
            for field, value in values.items():
                setattr(record, field, value)

        self.db.commit()
        self.db.refresh(record)
        return record

    def replace_source(
        self,
        source: str,
        positions: list[PortfolioPositionInput],
    ) -> list[AssetPosition]:
        if source == "manual":
            raise ValueError("Manual positions cannot be replaced by an external sync")
        synced_at = datetime.now(timezone.utc)
        self.db.query(AssetPosition).filter(AssetPosition.source == source).delete()
        records: list[AssetPosition] = []
        for position in positions:
            normalized = position.model_copy(
                update={"source": source, "synced_at": synced_at}
            )
            record = AssetPosition(**normalized.model_dump(mode="python"))
            self.db.add(record)
            records.append(record)
        self.db.commit()
        for record in records:
            self.db.refresh(record)
        return records

    def delete(self, position_id: int) -> bool:
        record = self.db.get(AssetPosition, position_id)
        if record is None:
            return False
        self.db.delete(record)
        self.db.commit()
        return True
