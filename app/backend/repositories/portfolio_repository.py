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
                AssetPosition.symbol == position.symbol,
                AssetPosition.asset_type == position.asset_type.value,
            )
            .one_or_none()
        )
        values = position.model_dump(mode="json")
        if record is None:
            record = AssetPosition(**values)
            self.db.add(record)
        else:
            for field, value in values.items():
                setattr(record, field, value)

        self.db.commit()
        self.db.refresh(record)
        return record

    def delete(self, position_id: int) -> bool:
        record = self.db.get(AssetPosition, position_id)
        if record is None:
            return False
        self.db.delete(record)
        self.db.commit()
        return True
