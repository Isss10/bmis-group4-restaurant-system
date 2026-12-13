"""add end_time to reservations

Revision ID: f43ea054b096
Revises: 0004
Create Date: 2026-11-21 01:47:54.439975+00:00

Fixed 2026-11-30 — two defects found while integrating M3/M10's test adaptations
``-----------------------------------------------------------------------------
1. ``ADD COLUMN end_time DATETIME NOT NULL`` with no default **cannot run against
   a table that already has rows**. SQLite rejects it outright
   (``Cannot add a NOT NULL column with default value NULL``), and MySQL under
   ``STRICT_TRANS_TABLES`` (set on every connection by ``src/data/database.py``)
   refuses to invent a value for a NOT NULL column. A migration that only works on
   an empty table fails on the first deployment that has already run a demo — and
   it is what forced M10 to downgrade their
   ``test_main_database_upgrade_and_module_rollback_preserve_business_data`` to
   ``upgrade("0004")``, which in turn made that test assert tables that only exist
   past 0004. A server default lets existing rows acquire a value.

2. ``downgrade()`` dropped ``expires_at`` but not ``end_time``, so a down/up cycle
   left ``end_time`` behind and the second ``upgrade`` failed with "duplicate
   column name". Both directions must touch the same columns.

Note ``end_time`` is retired again by ``b7e4c1a9d2f3`` (the discrete-slot
migration that replaces the range model). It is added and then removed because
this revision shipped first and, per CONTRIBUTING.md, an already-committed
migration is not edited away. This PR is squash-merged, so the pair collapses into
one commit on main.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# Alembic revision identifiers. Do not change these by hand.
revision: str = "f43ea054b096"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Placeholder for pre-existing rows whose end time is unknowable. Must be a
# constant (SQLite rejects non-constant ADD COLUMN defaults) and is never read:
# revision b7e4c1a9d2f3 drops this column in favour of discrete slots.
_END_TIME_PLACEHOLDER = "1970-01-01 00:00:00"


def upgrade() -> None:
    """Apply the schema change."""
    # server_default is required for the NOT NULL column to be addable to a
    # non-empty table (see the module docstring). It must be a **constant**
    # literal: SQLite rejects `CURRENT_TIMESTAMP` here with "Cannot add a column
    # with non-constant default", and a server default may not reference another
    # column on either backend. The epoch placeholder is safe because an existing
    # row's end time is genuinely unknown and b7e4c1a9d2f3 drops this column
    # anyway — no downstream logic ever reads the placeholder.
    op.add_column(
        "reservations",
        sa.Column(
            "end_time",
            sa.DateTime(),
            nullable=False,
            server_default=_END_TIME_PLACEHOLDER,
        ),
    )
    op.add_column("reservations", sa.Column("expires_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    """Reverse the schema change.

    Drops both columns added above, in reverse order. Dropping only one left the
    table with a stale ``end_time`` and made a subsequent ``upgrade`` fail.
    """
    op.drop_column("reservations", "expires_at")
    op.drop_column("reservations", "end_time")
