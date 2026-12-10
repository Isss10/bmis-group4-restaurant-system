"""DB-03: convert recoverable ordering money to exact decimal storage."""

from decimal import Decimal

import sqlalchemy as sa
from alembic import context, op

from src.data.money_migration import (
    MONEY_COLUMNS,
    inspect_money,
    recover_cents,
    require_recoverable,
)

revision = "m8_money_numeric"
down_revision = "m8_dining_tables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if context.is_offline_mode():
        raise RuntimeError("DB-03 requires an online read-only preflight before any DDL")
    connection = op.get_bind()
    report = inspect_money(connection)
    require_recoverable(report)
    # Validate every column first: MySQL DDL commits implicitly and cannot undo
    # an earlier ALTER if a later column contains an unrecoverable amount.
    for plan in report["columns"]:
        if plan["needs_conversion"]:
            with op.batch_alter_table(plan["table"]) as batch:
                batch.alter_column(
                    plan["column"],
                    type_=sa.Numeric(10, 2),
                    existing_type=sa.Float(),
                    existing_nullable=False,
                )


def downgrade() -> None:
    if context.is_offline_mode():
        raise RuntimeError("DB-03 rollback requires an online precision preflight")
    connection = op.get_bind()
    bits = 32 if connection.dialect.name == "mysql" else 64
    for table, column in MONEY_COLUMNS:
        source = sa.table(table, sa.column("id"), sa.column(column))
        rows = connection.execute(sa.select(source.c.id, source.c[column]))
        for row_id, raw in rows:
            try:
                recover_cents(Decimal(str(raw)), bits)
            except ValueError as exc:
                raise ValueError(f"Cannot roll back {table}.{column} id={row_id}: {exc}") from exc
    for table, column in reversed(MONEY_COLUMNS):
        with op.batch_alter_table(table) as batch:
            batch.alter_column(
                column,
                type_=sa.Float(),
                existing_type=sa.Numeric(10, 2),
                existing_nullable=False,
            )
