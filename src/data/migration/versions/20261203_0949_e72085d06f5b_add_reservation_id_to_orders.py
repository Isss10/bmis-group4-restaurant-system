"""add_reservation_id_to_orders

Revision ID: e72085d06f5b
Revises: b7e4c1a9d2f3
Create Date: 2026-12-03 09:49:38.104925
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e72085d06f5b"
down_revision: str | None = "b7e4c1a9d2f3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("orders", schema=None) as batch_op:
        batch_op.add_column(sa.Column("reservation_id", sa.Integer(), nullable=True))
        batch_op.create_index(
            batch_op.f("ix_orders_reservation_id"), ["reservation_id"], unique=False
        )
        batch_op.create_foreign_key(
            "fk_orders_reservation_id_reservations", "reservations", ["reservation_id"], ["id"]
        )


def downgrade() -> None:
    with op.batch_alter_table("orders", schema=None) as batch_op:
        batch_op.drop_constraint("fk_orders_reservation_id_reservations", type_="foreignkey")
        batch_op.drop_index(batch_op.f("ix_orders_reservation_id"))
        batch_op.drop_column("reservation_id")
