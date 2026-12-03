"""add_reservation_id_to_orders

Revision ID: e72085d06f5b
Revises: b7e4c1a9d2f3
Create Date: 2026-12-03 09:49:38.104925
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# Alembic revision identifiers. Do not change these by hand.
revision: str = 'e72085d06f5b'
down_revision: Union[str, None] = 'b7e4c1a9d2f3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('orders', sa.Column('reservation_id', sa.Integer(), nullable=True))
    op.create_index(op.f('ix_orders_reservation_id'), 'orders', ['reservation_id'], unique=False)
    op.create_foreign_key(op.f('fk_orders_reservation_id_reservations'), 'orders', 'reservations', ['reservation_id'], ['id'])


def downgrade() -> None:
    op.drop_constraint(op.f('fk_orders_reservation_id_reservations'), 'orders', type_='foreignkey')
    op.drop_index(op.f('ix_orders_reservation_id'), table_name='orders')
    op.drop_column('orders', 'reservation_id')