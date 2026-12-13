# DB-03 and local-file migration: M8 follow-up

This follow-up depends on dining-table PR #82 and appends `m8_money_numeric`
after `m8_dining_tables`. It is separate from the dining-table creation revision.
Earlier migrations are unchanged.

## DB-03 behavior

The three ordering-money columns (`dishes.price`, `orders.total_price`,
`order_items.price`) become DECIMAL(10,2). ORM annotations now use Decimal;
HTTP response numbers retain the existing API contract. Ordering rejects totals
of 100,000,000 or more before a database write, matching decimal storage capacity.

An online preflight reads the actual stored binary amount, rather than a FLOAT's
shortened display or the ORM's two-place result conversion. It rounds to a
candidate cent amount and verifies two properties:

1. Encoding that cent amount recreates the original float representation.
2. Neither adjacent cent amount encodes to the same float.

This permits representational noise such as the FLOAT expansion of 12.35 but
rejects genuine sub-cent input and already ambiguous large floats. For example,
a MySQL FLOAT holding a value originally entered as 131072.01 cannot reliably
identify that original cent amount; the migration reports the table/column/ID
and refuses to guess. Non-finite, negative and out-of-range values also block.
Every column is checked before the first ALTER, because MySQL DDL commits
implicitly. The CLI report includes row counts, original/recovered amounts,
totals and a SHA-256 fingerprint for reconciliation with M5.

```bash
python -m src.data.money_migration --output reports/db03-before.json
# Stop application writers, take a database backup, reconcile any reported IDs.
alembic upgrade head
python -m src.data.money_migration --output reports/db03-after.json
```

Run this in a maintenance window with writers stopped. Preflight is a read-only
snapshot and is not a substitute for stopping concurrent writes. The migration
requires an online connection; `alembic upgrade ... --sql` intentionally stops
at DB-03 because it cannot validate stored values. No schema check or warning is
suppressed. Shared audit comments, defaults and unrelated index drift remain
outside this revision.

Downgrade first verifies all current amounts remain uniquely representable as
cents in the old float format. It aborts before DDL if new decimal data cannot
safely return to FLOAT. Recoverable old data round-trips with the same MySQL float
bits, IDs and quantities. A database backup is still required for operational
rollback and for interruptions during MySQL's non-transactional DDL.

## Local-file import

`src.data.legacy_import` accepts one UTF-8 JSON export with `format_version: 1`
and these arrays: `dining_tables`, `dishes`, `reservations`, `orders`,
`order_items`. See the explicitly synthetic
[example export](../../../tests/fixtures/member8/legacy-history.json).
An omitted array means no records of that type, rather than deleting its table.

```bash
python -m src.data.legacy_import /path/to/history.json --report reports/import-dry-run.json
python -m src.data.legacy_import /path/to/history.json --apply --report reports/import-applied.json
# Re-run the same file: zero inserts; existing records and an audit entry remain.
python -m src.data.legacy_import /path/to/history.json --apply --report reports/import-repeat.json
```

JSON numeric tokens are parsed as Decimal, and monetary values must fit exact
non-negative cents. Strings such as `"12.35"` are also accepted. Apply DB-03 first;
the importer rejects remaining FLOAT columns.

The importer validates the whole file and all references, preserves primary keys,
loads parents before children, and commits one transaction. Matching existing
records are skipped; conflicting records, duplicate IDs, missing references,
invalid states, sub-cent prices or inconsistent order totals abort the batch.
Order totals must equal quantity times line-item price snapshots. Historical
menu prices are not substituted for those snapshots. CLI default behavior is
dry-run with rollback; `--apply` is required to commit. The lower-level Python
function leaves commit/rollback ownership with its caller.

It records an audit summary containing the source hash and inserted/skipped
counts in the same transaction. It does not replay historical loyalty awards,
create membership accounts, fabricate passwords or infer that a guest owns an
existing member account. Reservation and member-order user IDs must explicitly
map to existing membership users. Reservations preserve dates, status and expiry,
follow the 30-minute slot grid, and begin at version 1; existing active-slot
uniqueness remains enforced by the database.

### Mapping the old schema draft

The early root-level `schema.sql` draft was DDL only and contained no source records; it was
removed during the pre-submission clean-up. Its
`customers`, `restaurant_tables`, `bookings` layout differs from current models.
An actual export must deliberately map `table_number` / `capacity` to `table_no`
/ `seats`, split booking date/time onto the slot grid, and provide an explicit
current reservation status and membership-ID mapping. No automatic guessing of
status or identity is performed. The JSON reader accepts old ordering money
names `total_amount` and `unit_price` as aliases for `total_price` and `price`.
Other unmapped fields fail validation instead of disappearing silently.

## Source-data discovery and its limit

Checked the supplied workspace, tracked files on the remote M8 branch, and
project-related filenames under Desktop, Documents and Downloads, including
project-named archives. No original business-history dataset was identified.
The supplied PDF, Markdown notes, Python snippets, root schema draft and testing
JSON files are project descriptions, code, DDL or test evidence, not an original
business-data export. The related WeChat attachment directory could not be
listed because of macOS access restrictions; native application access did not
provide an operable attachment search. It has not been bypassed.

Consequently this delivery proves and implements local-file migration with an
explicit synthetic fixture and nonempty database tests. It does not claim an
unseen original dataset was found or migrated. A real export can be processed
by these commands once it is accessible. Original amounts that a legacy FLOAT
has already made ambiguous still require reconciliation against that export.

## Verification

Measured results and links to the final GitHub Actions run are maintained in the
follow-up PR description. The tests cover:

- Float32 cent recovery, sub-cent rejection, ambiguous adjacent cents, range and finite checks.
- Nonempty SQLite up/down migration and a bad last column blocking all DDL.
- Real MySQL decimal values and totals, preservation of IDs/quantity and original float bits on rollback.
- An ambiguous MySQL amount rejecting migration before any of the three columns changes.
- Default dry-run, atomic conflict rollback, repeated-file idempotency and one committed audit entry.
- Imported reservation/member/order/item references with a real existing membership account.
- Existing ordering, membership, booking concurrency, loyalty and M6 integration regression suites.
