"""add portfolio sources and synchronization metadata

Revision ID: f7a90b1c3d4e
Revises: e6f89a0b2c3d
Create Date: 2026-08-11 15:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f7a90b1c3d4e"
down_revision: Union[str, None] = "e6f89a0b2c3d"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "asset_positions",
        sa.Column("source", sa.String(length=30), server_default="manual", nullable=False),
    )
    op.add_column(
        "asset_positions",
        sa.Column("external_id", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "asset_positions",
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        "UPDATE asset_positions "
        "SET external_id = asset_type || ':' || symbol "
        "WHERE external_id IS NULL"
    )
    with op.batch_alter_table("asset_positions") as batch_op:
        batch_op.alter_column("external_id", existing_type=sa.String(length=100), nullable=False)
        batch_op.drop_constraint("uq_asset_position_symbol_type", type_="unique")
        batch_op.create_unique_constraint(
            "uq_asset_position_source_external",
            ["source", "external_id"],
        )
    op.create_index(op.f("ix_asset_positions_source"), "asset_positions", ["source"])


def downgrade() -> None:
    op.drop_index(op.f("ix_asset_positions_source"), table_name="asset_positions")
    with op.batch_alter_table("asset_positions") as batch_op:
        batch_op.drop_constraint("uq_asset_position_source_external", type_="unique")
        batch_op.create_unique_constraint(
            "uq_asset_position_symbol_type",
            ["symbol", "asset_type"],
        )
    op.drop_column("asset_positions", "synced_at")
    op.drop_column("asset_positions", "external_id")
    op.drop_column("asset_positions", "source")
