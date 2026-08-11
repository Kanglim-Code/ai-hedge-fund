"""add unified stock and crypto asset positions

Revision ID: e6f89a0b2c3d
Revises: d5e78f9a1b2c
Create Date: 2026-08-11 14:30:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e6f89a0b2c3d"
down_revision: Union[str, None] = "d5e78f9a1b2c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "asset_positions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("symbol", sa.String(length=30), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("asset_type", sa.String(length=20), nullable=False),
        sa.Column("quantity", sa.Float(), nullable=False),
        sa.Column("average_cost", sa.Float(), nullable=False),
        sa.Column("current_price", sa.Float(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("(CURRENT_TIMESTAMP)"),
            nullable=True,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "symbol",
            "asset_type",
            name="uq_asset_position_symbol_type",
        ),
    )
    op.create_index(op.f("ix_asset_positions_id"), "asset_positions", ["id"])
    op.create_index(
        op.f("ix_asset_positions_symbol"), "asset_positions", ["symbol"]
    )
    op.create_index(
        op.f("ix_asset_positions_asset_type"),
        "asset_positions",
        ["asset_type"],
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_asset_positions_asset_type"), table_name="asset_positions")
    op.drop_index(op.f("ix_asset_positions_symbol"), table_name="asset_positions")
    op.drop_index(op.f("ix_asset_positions_id"), table_name="asset_positions")
    op.drop_table("asset_positions")
