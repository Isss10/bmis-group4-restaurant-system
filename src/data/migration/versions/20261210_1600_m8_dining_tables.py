"""Create the M8 dining table catalogue, without unrelated drift corrections."""

import sqlalchemy as sa
from alembic import op

revision = "m8_dining_tables"
down_revision = "e72085d06f5b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "dining_tables",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("table_no", sa.String(20), nullable=False),
        sa.Column("zone", sa.String(50), nullable=True),
        sa.Column("seats", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), server_default=sa.text("'available'"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dining_tables")),
        sa.UniqueConstraint("table_no", name=op.f("uq_dining_tables_table_no")),
        sa.CheckConstraint("seats > 0", name=op.f("ck_dining_tables_seats_positive")),
        sa.CheckConstraint(
            "status IN ('available', 'occupied', 'inactive')",
            name=op.f("ck_dining_tables_status_valid"),
        ),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
    )


def downgrade() -> None:
    op.drop_table("dining_tables")
