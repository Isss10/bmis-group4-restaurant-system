"""Preserve the authenticated member identity on newly placed orders."""

import sqlalchemy as sa
from alembic import op

revision = "m4_order_member"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("orders", sa.Column("user_id", sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column("orders", "user_id")
