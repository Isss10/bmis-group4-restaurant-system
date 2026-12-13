# M8 schema contract

The committed Alembic chain is the deployment authority; ORM metadata describes
the target schema. The early hand-written root-level SQL drafts were removed
during the pre-submission clean-up; there is now exactly one source of truth.

## dining_tables

| Column | SQL type | Constraints / default |
| --- | --- | --- |
| id | INTEGER | Primary key, autoincrement |
| table_no | VARCHAR(20) | NOT NULL, unique (`uq_dining_tables_table_no`) |
| zone | VARCHAR(50) | Nullable; free-form zone, null means unassigned |
| seats | INTEGER | NOT NULL, CHECK seats > 0 |
| status | VARCHAR(20) | NOT NULL, server and ORM default `available`; CHECK in available / occupied / inactive |

Migration `m8_dining_tables` follows `e72085d06f5b`. Upgrade creates only this
table with InnoDB / utf8mb4; downgrade drops only this table. All earlier migration
files are retained unchanged. Model discovery remains automatic and fails on
import errors; no model skip list is introduced.

`reservations.table_id` is currently an integer without a physical foreign key to
this catalogue. This PR does not silently add a foreign key or rewrite historical
reservation IDs. Import existing catalogue IDs before loading dependent records.

## Counts and availability

- Available catalogue: only `status = 'available'`.
- Operational capacity / M6 turnover denominator: `available` and `occupied`;
  exclude `inactive`.
- Future slot availability: reservation service checks active reservations and
  expired holds; catalogue status is not a replacement for that check.

## Reproduce locally

Use the project's Python 3.11 environment and configured disposable MySQL database:

```bash
python scripts/check_model_imports.py
python -m alembic heads
python -m alembic upgrade head
python -m src.data.dining_table_seed
python -m src.data.dining_table_seed  # inserts zero; preserves existing state
```

Do not run old uploaded migration snippets or use `create_all()` to substitute for
Alembic. Do not stamp a partially migrated database as head. Back up an existing
database before reconciling any manually created tables with the migration chain.

## Local CSV migration

The importer accepts UTF-8 (with optional BOM), preserves IDs and treats the whole
file as one transaction. Required headers: `id,table_no,seats`; optional headers:
`zone,status`. Omit status to use `available`; blank zone becomes null. Other
headers, invalid values and duplicate IDs or table numbers fail validation.

```csv
id,table_no,seats,zone,status
42,A42,4,main,available
43,B43,6,,occupied
```

```bash
python -m src.data.dining_table_import /path/to/tables.csv          # dry-run, rollback
python -m src.data.dining_table_import /path/to/tables.csv --apply  # commit
```

Identical existing records are skipped. A conflicting ID, table number or field
aborts the import; existing rows are never overwritten. Run this on a quiescent
database, before demo seeding, to avoid mixing real IDs with generated demo IDs.
No original legacy dataset was supplied, so an actual old-data conversion cannot
be claimed from the synthetic CSV regression tests.

## Existing drift outside this migration

DB-02 timestamp-default spelling and DB-03 Float versus Numeric money columns
must be assessed separately. The dining migration contains no unrelated ALTER,
DROP, timestamp normalization or money conversion. Evidence and remaining limits
are recorded in [M8 acceptance](../testing/member8/2026-12-10.md).
