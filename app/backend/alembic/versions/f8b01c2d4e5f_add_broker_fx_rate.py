"""add broker exchange rate to asset positions

Revision ID: f8b01c2d4e5f
Revises: f7a90b1c3d4e
Create Date: 2026-08-11 16:30:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f8b01c2d4e5f"
down_revision: Union[str, None] = "f7a90b1c3d4e"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "asset_positions",
        sa.Column("fx_rate_to_krw", sa.Float(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("asset_positions", "fx_rate_to_krw")
