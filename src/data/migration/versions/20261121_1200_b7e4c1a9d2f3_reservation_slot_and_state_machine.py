"""reservations: discrete slots, seven-state machine, layer-3 unique constraint

Revision ID: b7e4c1a9d2f3
Revises: f43ea054b096, m4_order_member
Create Date: 2026-11-21

Why this migration exists
-------------------------
ARCHITECTURE.md §5 gives the booking guarantee three layers. Before this
revision the ``reservations`` table could support only the first two:

* There was **no unique constraint**, so layer 3 — the one that makes the
  guarantee real rather than hopeful — had nothing to fire. Error code 20001
  (``SLOT_ALREADY_BOOKED``), which FR-RES-03 and the concurrency acceptance test
  both require, was unreachable.
* There was **no version column**, so ``version_id_col`` optimistic locking was
  absent and error code 20004 (``STALE_VERSION``) was equally unreachable.
* The table stored a free-form ``reservation_time``/``end_time`` range. A range
  overlap **cannot** be expressed as a MySQL unique index (ARCHITECTURE.md §12,
  "Discrete slots, not free-form time ranges"), so the schema itself blocked the
  fix. Slots are now discrete: ``slot_date`` + ``slot_start``.
* ``status`` was a three-value ENUM (``PENDING``/``CONFIRMED``/``CANCELLED``).
  FR-RES-05 and FR-RES-07 require seven states — in particular a distinct
  ``NO_SHOW``, without which the analytics no-show rate
  ``NO_SHOW / (NO_SHOW + COMPLETED)`` (FR-ANA-04) is not computable.

Merging two heads
-----------------
``down_revision`` is a **pair**. ``f43ea054b096`` (this branch, reservation
columns) and ``m4_order_member`` (main's current tip — M4's order→loyalty link,
which sits on ``0005`` loyalty tables → ``97393cdd0b6c`` ordering tables) head two
different lines, so after merging main into this branch ``alembic heads`` reported
two heads. ``alembic upgrade head`` refuses to run with multiple heads, and
``test_migration_completeness.py::test_single_head`` asserts there is exactly one.
This revision is the merge point.

The second parent has moved twice (``97393cdd0b6c`` → ``0005`` → ``m4_order_member``)
because main kept advancing underneath this unmerged branch; see the comment on
``down_revision`` below for the full trail and for why the merge author must
re-check ``alembic heads`` if main advances again.

Why reparenting *this* revision is safe, when reparenting an applied one is not
-------------------------------------------------------------------------------
CONTRIBUTING.md's rule is never to edit a migration someone has already applied.
This revision has been pushed to a shared feature branch but **never merged**, so
no database outside a developer's scratch copy has ever run it — and, crucially,
reparenting does not change its ``revision`` id. ``alembic_version`` records the
id of the head that was applied, so a scratch database stamped at
``b7e4c1a9d2f3`` still describes exactly the same reservations schema before and
after this change. Nothing is re-run and nothing is invalidated.

The alternative — an empty ``alembic merge`` revision on top of both heads —
would also work and would touch no existing file. It was rejected because it
leaves a permanently empty revision in the chain *and* leaves the statement
above describing a parent that is no longer this revision's parent, so a reader
would have to trace two revisions to learn what the chain actually does.

MySQL is the deployment path, but SQLite must carry data too
-------------------------------------------------------------
CI runs ``alembic upgrade head`` / ``downgrade base`` against a real MySQL 8
(ci.yml, test-integration). The SQLite path serves the unit-job guards
``test_migration_completeness`` and ``test_migrations_are_reversible``, which run
the whole chain without infrastructure.

It would be tempting to assume SQLite only ever sees an empty table and therefore
skip the backfill there. **That assumption is wrong and cost a debugging round.**
``test_main_database_upgrade_and_module_rollback_preserve_business_data`` (M10)
seeds reservation rows at ``0003`` and then upgrades past this revision on SQLite,
so the SQLite branch has to backfill real rows exactly as MySQL does — otherwise
the NOT NULL slot columns reject the copy and the whole unit job fails.

Both dialects therefore implement the same three-step shape: derive
``slot_date``/``slot_start`` from the legacy ``reservation_time``, snap down to the
frozen 30-minute grid, then refuse to continue on any row that could not be
slotted. Only the SQL spelling differs (``SEC_TO_TIME``/``TIME_TO_SEC`` on MySQL,
``strftime`` arithmetic on SQLite); see ``_BACKFILL_SLOTS_SQL`` and
``_BACKFILL_SLOTS_SQLITE``, which sit side by side so the two grids cannot drift.
``_upgrade_sqlite``'s docstring explains the pass structure SQLite's restrictions
force.

The generated column
--------------------
``active_slot_key`` is ``NULL`` for every non-active status and
``table_id#slot_date#slot_start`` for HELD/CONFIRMED/SEATED. A MySQL unique
index permits multiple NULLs, so a cancelled/expired/completed booking releases
its slot and the table becomes bookable again, while at most one active row can
hold a given slot. MySQL has no partial index (8.0.13 added *functional*
indexes, which cannot filter rows — see ARCHITECTURE.md §5.3), which is why the
contract uses a generated column.

The expression uses only ``CASE WHEN`` and ``CONCAT``: both deterministic (a
hard requirement for generated columns) and both available in MySQL 8 and
SQLite 3.44+. ``sqlalchemy.Computed`` accepts no per-dialect variant, so the
expression has to be portable rather than branched — which is what lets the
SQLite unit job exercise the same constraint the MySQL deployment relies on.
The authoritative copy is ``src.application.reservation.models.ACTIVE_SLOT_KEY_SQL``;
a unit test asserts the two agree, because the SQL text cannot be derived from
the Python ``ACTIVE_STATUSES`` set at DDL time and a silent divergence would mean
the constraint and the availability query disagree about what "free" means.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from src.application.reservation.models import ACTIVE_SLOT_KEY_SQL

revision: str = "b7e4c1a9d2f3"
# A merge point for BOTH open lines: `f43ea054b096` (this branch, the reservation
# columns) and the current tip of main's chain.
#
# The second parent has moved **twice**, each time because main landed another
# migration underneath this still-unmerged branch and the pair went stale,
# producing two heads — which `alembic upgrade head` refuses to run with, as does
# `test_migration_completeness.py::test_single_head`:
#
#   ("f43ea054b096", "97393cdd0b6c")   original
#   ("f43ea054b096", "0005")           after PR #42 (M4 loyalty tables, 11-30)
#   ("f43ea054b096", "m4_order_member") after PR #45/#48 (M4 order-member, 12-01)
#
# Pointing the second parent at the *current* tip is what restores a single head
# each time. Whoever merges this PR must re-check `alembic heads` right after: if
# main has advanced again, this parent has to move once more. That is an inherent
# cost of carrying a schema change on a long-lived branch, not a chain defect.
#
# Reparenting is safe here although the rule is never to edit an applied
# migration: this revision has been pushed to a shared feature branch but **never
# merged**, so no database outside a scratch copy has run it, and the `revision`
# id is unchanged — a scratch DB stamped at `b7e4c1a9d2f3` describes exactly the
# same reservations schema before and after. Nothing re-runs, nothing invalidates.
#
# The rejected alternative was an empty `alembic merge` revision on top of both
# heads. It would touch no existing file, but leaves a permanently empty revision
# in the chain *and* strands the prose above describing a parent that is no longer
# this revision's parent, so a reader would trace two revisions to learn what the
# chain actually does.
#
# `f43ea054b096` stays a parent rather than being dropped, even though it adds an
# `end_time` column this migration immediately removes: it is already pushed and
# Plan A has M3/M10 branching from this branch, so rewriting history would
# invalidate their base. The redundant add-then-drop is visible and harmless.
down_revision: tuple[str, str] | None = ("f43ea054b096", "m4_order_member")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The seven-state vocabulary, in the order the model declares it. Written out
# rather than derived from ReservationStatus so a reader can see the DDL without
# opening the model; a unit test asserts this list matches the enum.
_NEW_STATUSES = (
    "HELD",
    "CONFIRMED",
    "SEATED",
    "COMPLETED",
    "CANCELLED",
    "NO_SHOW",
    "EXPIRED",
)

# 0003's three-value ENUM, plus HELD so the PENDING -> HELD rewrite can land
# before the column is narrowed to the final seven.
_WIDENED_STATUSES = ("PENDING", *_NEW_STATUSES)

_UNIQUE_INDEX = "uq_active_reservation"
_SLOT_INDEX = "ix_reservations_slot_date_table_id"

# Backfill statements, hoisted to module constants. Inline triple-quoted SQL as a
# call argument is where `black` and `ruff format` disagree about wrapping, and CI
# runs both (`black --check` in the lint job, `ruff format --check` alongside), so
# a file that satisfies one fails the other. Naming the SQL makes every call site
# a simple one-liner both formatters leave alone.
_BACKFILL_SLOTS_SQL = """
    UPDATE reservations
       SET slot_date  = CAST(reservation_time AS DATE),
           slot_start = SEC_TO_TIME(
               FLOOR(TIME_TO_SEC(CAST(reservation_time AS TIME)) / 1800) * 1800
           ),
           party_size = 2,
           version    = 1,
           updated_at = COALESCE(updated_at, created_at, reservation_time)
     WHERE reservation_time IS NOT NULL
"""

_COUNT_UNSLOTTED_SQL = "SELECT COUNT(*) FROM reservations WHERE slot_date IS NULL"

# The SQLite spelling of the same backfill. SQLite has no SEC_TO_TIME /
# TIME_TO_SEC / CAST(... AS DATE), so the 30-minute downward snap is rebuilt from
# strftime parts: hour*3600 + minute*60, integer-divided by 1800 and multiplied
# back. `TIME(seconds, 'unixepoch')` renders that as 'HH:MM:SS', which is what the
# Time column stores. Keeping this next to the MySQL version means the two grids
# cannot drift — both snap DOWN, both use 1800 seconds.
_BACKFILL_SLOTS_SQLITE = """
    UPDATE reservations
       SET slot_date  = DATE(reservation_time),
           slot_start = TIME(
               (CAST(STRFTIME('%H', reservation_time) AS INTEGER) * 3600
                + CAST(STRFTIME('%M', reservation_time) AS INTEGER) * 60)
               / 1800 * 1800,
               'unixepoch'
           ),
           party_size = 2,
           version    = 1,
           updated_at = COALESCE(updated_at, created_at, reservation_time)
     WHERE reservation_time IS NOT NULL
"""

# The placeholders pass 1 adds so the NOT NULL columns are addable to a
# non-empty table (SQLite rejects a NOT NULL column with no default). They are
# constant literals because a server default cannot reference another column, so
# the placeholder cannot itself be the backfill. `_SQLITE_PLACEHOLDER_DATE` is
# also the sentinel the unslotted-row guard looks for: a row the backfill could
# not slot keeps the epoch date, which no legitimate booking can have.
_SQLITE_PLACEHOLDER_DATE = "1970-01-01"
_SQLITE_PLACEHOLDER_TIME = "00:00:00"

_RESTORE_TIMES_SQL = """
    UPDATE reservations
       SET reservation_time = TIMESTAMP(slot_date, slot_start),
           end_time         = TIMESTAMP(slot_date, slot_start) + INTERVAL 120 MINUTE
"""

# The SQLite spelling of the same restore. SQLite has no TIMESTAMP() function, so
# the slot is concatenated into the 'YYYY-MM-DD HH:MM:SS' text form DATETIME
# expects; '+120 minutes' reproduces the old two-hour default occupancy window.
_RESTORE_TIMES_SQLITE = """
    UPDATE reservations
       SET reservation_time = DATETIME(slot_date || ' ' || slot_start),
           end_time         = DATETIME(slot_date || ' ' || slot_start, '+120 minutes')
     WHERE reservation_time IS NULL
"""


def _is_mysql() -> bool:
    """Is the target dialect MySQL?

    Reads the dialect from the migration **context**, not ``op.get_bind()``. In
    offline mode (``alembic upgrade --sql``) there is no live connection, so
    ``get_bind()`` returns ``None`` and this would crash — which is exactly what
    happened when the MySQL DDL was first reviewed. The repo already relies on
    offline DDL generation elsewhere (see ``test_offline_mysql_migration_owns_
    auth_tables_only``), so this migration has to support it too: it is how the
    MySQL branch gets verified without a MySQL server available locally.
    """
    return op.get_context().dialect.name == "mysql"


def _is_offline() -> bool:
    """Are we emitting SQL rather than executing it?"""
    return bool(getattr(op.get_context(), "as_sql", False))


def _backfill_slots_mysql() -> None:
    """Derive slot columns from the legacy ``reservation_time`` (MySQL only).

    A no-op on an empty table. Written anyway because a migration that only works
    on an empty table is a migration that fails on the first deployment that has
    already run a demo.

    ``slot_start`` is snapped **down** to the 30-minute grid frozen by the
    contract. Snapping up could push a booking into a slot the guest never asked
    for; snapping down keeps it inside the window they selected.
    """
    # 1800 seconds == the frozen 30-minute slot granularity.
    op.execute(sa.text(_BACKFILL_SLOTS_SQL))

    # Refuse to continue on a row that cannot be slotted. Proceeding would insert
    # NULL into a NOT NULL column (an opaque dialect error) or, worse, leave a
    # row whose slot disagrees with the time the guest booked.
    #
    # Skipped in offline mode: emitting SQL has no connection to count rows
    # against, and the guard is about *data*, not about the DDL being generated.
    if _is_offline():
        return
    unslotted = op.get_bind().execute(sa.text(_COUNT_UNSLOTTED_SQL)).scalar_one()
    if unslotted:
        raise RuntimeError(
            f"{unslotted} reservation row(s) have no usable reservation_time and "
            "cannot be backfilled into slot_date/slot_start. Resolve or delete "
            "them before running this migration: a reservation with no slot is "
            "invisible to the availability query and to the unique constraint, "
            "which is how a table gets double-booked."
        )


def upgrade() -> None:
    """Apply the schema change."""
    if _is_mysql():
        _upgrade_mysql()
    else:
        _upgrade_sqlite()


def _upgrade_mysql() -> None:
    # 1. New columns, nullable for now so the backfill can populate them.
    op.add_column("reservations", sa.Column("slot_date", sa.Date(), nullable=True))
    op.add_column("reservations", sa.Column("slot_start", sa.Time(), nullable=True))
    op.add_column("reservations", sa.Column("party_size", sa.Integer(), nullable=True))
    op.add_column("reservations", sa.Column("version", sa.Integer(), nullable=True))
    op.add_column("reservations", sa.Column("updated_at", sa.DateTime(), nullable=True))

    _backfill_slots_mysql()

    # 2. Tighten now that every row has a value.
    op.alter_column("reservations", "slot_date", existing_type=sa.Date(), nullable=False)
    op.alter_column("reservations", "slot_start", existing_type=sa.Time(), nullable=False)
    op.alter_column("reservations", "party_size", existing_type=sa.Integer(), nullable=False)
    op.alter_column("reservations", "version", existing_type=sa.Integer(), nullable=False)

    # 3. ENUM: widen -> rewrite -> narrow (see the module docstring for why the
    #    intermediate widening is required under strict mode).
    _enums = ", ".join(repr(s) for s in _WIDENED_STATUSES)
    op.execute(f"ALTER TABLE reservations MODIFY status ENUM({_enums}) NOT NULL")
    op.execute("UPDATE reservations SET status = 'HELD' WHERE status = 'PENDING'")
    _enums7 = ", ".join(repr(s) for s in _NEW_STATUSES)
    op.execute(f"ALTER TABLE reservations MODIFY status ENUM({_enums7}) NOT NULL")

    # 4. Layer 3 of the booking guarantee: generated column + unique index.
    op.execute(
        f"ALTER TABLE reservations ADD COLUMN active_slot_key VARCHAR(64) "
        f"GENERATED ALWAYS AS ({ACTIVE_SLOT_KEY_SQL}) STORED"
    )
    op.create_index(_UNIQUE_INDEX, "reservations", ["active_slot_key"], unique=True)

    # 5. Retire the range-based columns the discrete slot replaces.
    op.drop_column("reservations", "end_time")
    op.drop_column("reservations", "reservation_time")

    op.create_index(_SLOT_INDEX, "reservations", ["slot_date", "table_id"], unique=False)


def _upgrade_sqlite() -> None:
    """Rebuild to the final schema, surviving a table that already has rows.

    SQLite supports neither ``ALTER COLUMN`` nor ``DROP CONSTRAINT``, so the
    change goes through ``batch_alter_table(recreate="always")``: create the new
    table, copy rows, rename.

    This runs in **two passes**, which looks wasteful but is forced by three
    separate SQLite restrictions, each verified against 3.50.4:

    * A NOT NULL column cannot be added to a non-empty table without a server
      default (``Cannot add a NOT NULL column with default value NULL``).
    * That default must be a **constant literal**. ``CURRENT_TIMESTAMP`` is
      rejected (``cannot add a column with non-constant default``), and a default
      may not reference another column, so the placeholder cannot itself be the
      backfill. Hence: pass 1 adds constant placeholders while ``reservation_time``
      still exists, an UPDATE derives the real slot from it, and pass 2 drops both
      the retired range columns and the placeholders.
    * The §5.3 generated column can only appear in a ``CREATE TABLE``, never in an
      ``ALTER TABLE``: SQLite rejects ``ADD COLUMN ... STORED`` outright (only
      VIRTUAL is addable, and the model declares STORED so the two dialect paths
      must not diverge). It therefore goes into the **final** rebuild — added any
      earlier and that rebuild's ``INSERT ... SELECT`` would try to write it and
      fail.

    Backfilling on SQLite is not optional. The unit-job guard
    ``test_main_database_upgrade_and_module_rollback_preserve_business_data``
    (M10) seeds rows at ``0003`` and upgrades past this revision, so this path is
    exercised with real data on every pull request.
    """
    op.execute("UPDATE reservations SET status = 'HELD' WHERE status = 'PENDING'")

    # Pass 1: add the new columns, keeping reservation_time for the backfill.
    # `recreate="always"` forces the copy-and-rename path so every operation
    # lands as one atomic rebuild rather than a sequence of half-applied ALTERs.
    #
    # The generated column is deliberately NOT added here. Batch mode copies data
    # with `INSERT INTO _alembic_tmp (...) SELECT ... FROM reservations`, and once
    # the source table has a generated column that statement lists it — which
    # SQLite rejects with "cannot INSERT into generated column". It goes into the
    # *final* rebuild instead; see pass 2 for why that placement is the only one
    # SQLite permits.
    with op.batch_alter_table("reservations", recreate="always") as batch_op:
        batch_op.add_column(
            sa.Column(
                "slot_date",
                sa.Date(),
                nullable=False,
                server_default=_SQLITE_PLACEHOLDER_DATE,
            )
        )
        batch_op.add_column(
            sa.Column(
                "slot_start",
                sa.Time(),
                nullable=False,
                server_default=_SQLITE_PLACEHOLDER_TIME,
            )
        )
        batch_op.add_column(
            sa.Column("party_size", sa.Integer(), nullable=False, server_default=sa.text("2"))
        )
        batch_op.add_column(
            sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1"))
        )
        batch_op.add_column(sa.Column("updated_at", sa.DateTime(), nullable=True))
        batch_op.alter_column(
            "status",
            existing_type=sa.Enum(*_NEW_STATUSES, name="reservationstatus"),
            existing_nullable=False,
        )

    # Derive the real slot from reservation_time, snapped DOWN to the frozen
    # 30-minute grid. Snapping up could move a booking into a slot the guest
    # never asked for; snapping down keeps it inside the window they selected.
    op.execute(sa.text(_BACKFILL_SLOTS_SQLITE))

    # Refuse to continue on a row that cannot be slotted: a reservation with no
    # slot is invisible to the availability query and to the unique constraint,
    # which is how a table gets double-booked. Bound parameter rather than an
    # interpolated literal, so this cannot drift from the placeholder the
    # add_column above uses (and so the file stays free of concatenated SQL, per
    # ARCHITECTURE.md §10 A03).
    unslotted = (
        op.get_bind()
        .execute(
            sa.text("SELECT COUNT(*) FROM reservations WHERE slot_date = :placeholder").bindparams(
                placeholder=_SQLITE_PLACEHOLDER_DATE
            )
        )
        .scalar_one()
    )
    if unslotted:
        raise RuntimeError(
            f"{unslotted} reservation row(s) have no usable reservation_time and "
            "cannot be backfilled into slot_date/slot_start. Resolve or delete "
            "them before running this migration."
        )

    # Pass 2: retire the range columns, and add the §5.3 generated column —
    # **in the same, final rebuild**, which is the only way SQLite allows it:
    #
    # * `ALTER TABLE ... ADD COLUMN ... STORED` is rejected outright ("cannot add
    #   a STORED column"); SQLite permits only VIRTUAL there, and the model
    #   declares STORED so the two paths must not diverge.
    # * A batch rebuild *after* the column exists copies data with
    #   `INSERT INTO _tmp (...) SELECT ...`, which lists the generated column and
    #   fails with "cannot INSERT into generated column".
    #
    # Adding it in the last rebuild avoids both: the new table is CREATEd with the
    # STORED column (legal), while the rows are copied from a source that does not
    # have it yet, so it is never in the INSERT column list and the database
    # computes every value itself.
    with op.batch_alter_table("reservations", recreate="always") as batch_op:
        batch_op.drop_column("end_time")
        batch_op.drop_column("reservation_time")
        batch_op.add_column(
            sa.Column(
                "active_slot_key",
                sa.String(length=64),
                sa.Computed(ACTIVE_SLOT_KEY_SQL, persisted=True),
                nullable=True,
            )
        )
        # The pass-1 placeholders are now redundant; drop them so the final DDL
        # matches the model (autogenerate would otherwise report drift).
        batch_op.alter_column("slot_date", existing_type=sa.Date(), server_default=None)
        batch_op.alter_column("slot_start", existing_type=sa.Time(), server_default=None)
        batch_op.alter_column("party_size", existing_type=sa.Integer(), server_default=None)
        batch_op.alter_column("version", existing_type=sa.Integer(), server_default=None)
        batch_op.create_unique_constraint(_UNIQUE_INDEX, ["active_slot_key"])
        batch_op.create_index(_SLOT_INDEX, ["slot_date", "table_id"], unique=False)

    # No batch rebuild may follow this point — see the comment above. The unique
    # index is built over data that already exists, so if the backfilled rows held
    # two active reservations for one slot it fails loudly here rather than
    # shipping a table whose constraint its own data already violates.


def downgrade() -> None:
    """Reverse the schema change.

    Lossy by nature, and stated as such: seven states collapse back onto three,
    so ``SEATED``/``COMPLETED``/``NO_SHOW``/``EXPIRED`` rows become ``CANCELLED``
    — the only pre-existing terminal state — and ``HELD`` becomes ``PENDING``.
    ``reservation_time`` is reconstructed from the slot, losing the original
    minute within the 30-minute grid. A downgrade is an emergency path, not a
    lossless round-trip; the reversibility test only requires that it runs and
    leaves no residue.
    """
    if _is_mysql():
        _downgrade_mysql()
    else:
        _downgrade_sqlite()


def _downgrade_mysql() -> None:
    op.drop_index(_SLOT_INDEX, table_name="reservations")
    op.drop_index(_UNIQUE_INDEX, table_name="reservations")
    op.drop_column("reservations", "active_slot_key")

    op.add_column("reservations", sa.Column("reservation_time", sa.DateTime(), nullable=True))
    op.add_column("reservations", sa.Column("end_time", sa.DateTime(), nullable=True))
    op.execute(sa.text(_RESTORE_TIMES_SQL))

    op.execute(
        "ALTER TABLE reservations MODIFY status "
        f"ENUM('PENDING', {', '.join(repr(s) for s in _NEW_STATUSES)}) NOT NULL"
    )
    op.execute(
        "UPDATE reservations SET status = 'PENDING' "
        "WHERE status IN ('HELD', 'SEATED', 'COMPLETED', 'NO_SHOW', 'EXPIRED')"
    )
    op.execute(
        "ALTER TABLE reservations MODIFY status ENUM('PENDING','CONFIRMED','CANCELLED') NOT NULL"
    )

    op.alter_column("reservations", "reservation_time", existing_type=sa.DateTime(), nullable=False)
    op.alter_column("reservations", "end_time", existing_type=sa.DateTime(), nullable=False)

    op.drop_column("reservations", "updated_at")
    op.drop_column("reservations", "version")
    op.drop_column("reservations", "party_size")
    op.drop_column("reservations", "slot_start")
    op.drop_column("reservations", "slot_date")


def _downgrade_sqlite() -> None:
    """Rebuild back to the range model, in two passes.

    Pass 1 adds the restored columns **nullable** and keeps ``slot_date`` /
    ``slot_start``; an UPDATE then derives ``reservation_time`` from them; pass 2
    tightens the columns and drops the slot ones.

    Doing it in one pass — as this originally did — added NOT NULL columns with no
    default (rejected on a non-empty table) *and* dropped the source columns in the
    same rebuild, so there was nothing left to derive the times from. A downgrade
    is an emergency path, but silently blanking every booking's time is not an
    acceptable emergency path.

    Still lossy by design: seven states collapse onto three, and ``reservation_time``
    lands on the slot start, losing the original minute within the 30-minute grid.
    """
    op.execute(
        "UPDATE reservations SET status = 'PENDING' "
        "WHERE status IN ('HELD', 'SEATED', 'COMPLETED', 'NO_SHOW', 'EXPIRED')"
    )

    # Pass 1: nullable, and slot_date/slot_start still present as the source.
    with op.batch_alter_table("reservations", recreate="always") as batch_op:
        batch_op.add_column(sa.Column("reservation_time", sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column("end_time", sa.DateTime(), nullable=True))
        batch_op.drop_index(_SLOT_INDEX)
        batch_op.drop_constraint(_UNIQUE_INDEX, type_="unique")
        batch_op.drop_column("active_slot_key")
        batch_op.drop_column("updated_at")
        batch_op.drop_column("version")
        batch_op.drop_column("party_size")

    # Derive the times from the slot before the slot columns disappear.
    op.execute(sa.text(_RESTORE_TIMES_SQLITE))

    # Pass 2: narrow the status ENUM back to three and drop the slot columns.
    with op.batch_alter_table("reservations", recreate="always") as batch_op:
        batch_op.alter_column(
            "status",
            existing_type=sa.Enum("PENDING", "CONFIRMED", "CANCELLED", name="reservationstatus"),
            existing_nullable=False,
        )
        batch_op.alter_column(
            "reservation_time", existing_type=sa.DateTime(), existing_nullable=True, nullable=False
        )
        batch_op.alter_column(
            "end_time", existing_type=sa.DateTime(), existing_nullable=True, nullable=False
        )
        batch_op.drop_column("slot_start")
        batch_op.drop_column("slot_date")
