# 5. Database Design

Author: M8 (YUANYUAN XUE). Implementation baseline: main `20c9435` plus
`m8_dining_tables`. Acceptance evidence: [M8 verification](../testing/member8/2026-12-10.md).

## 5.1 Platform and storage engine

The system stores reservations, orders, membership and review data in self-hosted
MySQL 8 with InnoDB. InnoDB provides transactions, row locks and unique indexes;
these are required for concurrent booking, rather than optional optimizations.
The dining catalogue uses utf8mb4 so table labels and zone names can contain Chinese
text. SQLite supports isolated unit tests and migration reversibility checks; it
does not substitute for MySQL evidence about locking or generated columns.

Connections explicitly select READ COMMITTED and strict SQL mode. Under READ
COMMITTED, a lock on an existing reservation serializes updates, but a query for
a missing reservation does not prevent two contenders from inserting. The unique
active-slot key therefore supplies a distinct and necessary final safeguard.

## 5.2 Physical relationships

Figure 5.1 shows relationships declared as foreign keys in the current models.
User and dish references stored as scalar identifiers elsewhere are not depicted
as enforced foreign keys.

```mermaid
erDiagram
    USERS ||--o{ AUTH_SESSIONS : authenticates
    AUTH_SESSIONS ||--o{ USED_REFRESH_TOKENS : consumes
    RESERVATIONS o|--o{ ORDERS : associated_with
    ORDERS ||--o{ ORDER_ITEMS : contains
    DISHES ||--o{ ORDER_ITEMS : purchased_as
    REVIEWS ||--o| REVIEW_MODERATION : moderated_by
    COUPONS ||--o{ USER_COUPONS : issued_as
    POINTS_LEDGER ||--o{ POINTS_ALLOCATIONS : earned_entry
    POINTS_LEDGER ||--o{ POINTS_ALLOCATIONS : spent_entry
```

`dining_tables.id` and `reservations.table_id` are logically related, but the
current reservation column has no physical catalogue foreign key. Historical
bookings can therefore contain IDs absent from the catalogue. The M8 migration
adds the catalogue without silently rejecting or rewriting those bookings.
`audit_logs` and `dish_rating_stats` are independent persistence tables; ratings
and audit updates are coordinated by application transactions.

## 5.3 Principal table specifications

| Entity | Stored data and constraints | Purpose |
| --- | --- | --- |
| dining_tables | Integer ID; unique table_no; nullable zone; positive seats; status constrained to available / occupied / inactive | Authoritative physical table catalogue |
| reservations | User/table IDs; slot_date, slot_start, party_size; seven-state status; version; expires_at; generated active_slot_key | Concurrent booking and lifecycle |
| dishes | Name/category; description/image; price | Menu catalogue |
| orders | Optional reservation and member references; customer name; total_price; status; created_at | Order header and ownership |
| order_items | Foreign keys to order/dish; quantity; price snapshot | Preserves the purchase price when a menu price changes |
| users / auth_sessions / used_refresh_tokens | Account data, refresh-session state and consumed token records | Authentication and token replay prevention |
| points_ledger / points_allocations | Signed point events, expiry and links from spends to earns | Traceable point accounting |
| coupons / user_coupons | Discount definition, validity, issuance and redemption state | Coupon rules and per-user ownership |
| reviews / review_moderation | Rating/content and moderation state | Order verification and public-review eligibility are application rules |
| dish_rating_stats | Per-dish review count, Bayesian score and global mean | Ranking without recalculating all raw ratings on every read |
| audit_logs | Actor, action, entity and before/after snapshots | Traceable back-office changes with credential redaction |

The dining status has both an ORM default and a SQL server default of
`available`. This matters for local-file imports and direct SQL writes, which
bypass ORM defaults. Named CHECK and unique constraints protect catalogue rows
independently of API validation. The complete catalogue contract is in
[schema.md](../contracts/schema.md).

Money types require a qualification: the current ordering models declare
Numeric(10,2), while their initial migration created Float columns. The separate
DB-03 revision `m8_money_numeric` now converts these columns after an online
preflight proves that each stored float identifies one unique cent amount.
Ambiguous values block before DDL and require original-source reconciliation.
See [DB-03 and local-file migration](../testing/member8/DB03-AND-LEGACY-MIGRATION.md).

## 5.4 Discrete slot grid

Reservations identify a table and discrete slot with `table_id`, `slot_date` and
`slot_start`; the service validates the 30-minute grid. Unlike an arbitrary time
range, this representation can participate in an indexed uniqueness invariant.
No extra `time_slots` table is declared by the current schema.

## 5.5 Concurrency correctness

The database layer supplies three complementary mechanisms. First, the booking
critical section and its audit event share a transaction, so a failed booking
cannot leave a partial business write. `SELECT FOR UPDATE` serializes edits to
existing rows. Second, SQLAlchemy uses `reservations.version` as its
`version_id_col`: a stale update matches zero rows and raises `StaleDataError`,
which the service translates to code 20004. This prevents lost status updates.

Third, `uq_active_reservation` uniquely indexes the generated `active_slot_key`.
The key concatenates table, date and start time for HELD, CONFIRMED and SEATED
rows, and becomes NULL for terminal rows. Multiple NULL values are allowed, so
cancellation or completion releases the slot while retaining booking history.
Two simultaneous inserts for the same active slot collide even if both passed
the earlier availability check. The service translates the unique violation to
code 20001. The guarantee is not attributed to optimistic locking alone: an
optimistic version protects existing rows, not competing new inserts.

MySQL verification includes the existing 50-contender booking test and the
ordering suite's two-session stale-write test. Final run results are recorded in
the M8 acceptance note, rather than inferred from historical CI screenshots.

## 5.6 Seat holds and expiry

HELD rows carry `expires_at`; confirmed and terminal bookings do not remain
pending holds. Availability excludes expired HELD rows even if the periodic
cleanup has stopped. Before a new booking takes an expired slot, the booking
transaction releases its stale hold, because the generated unique key depends on
status, not wall-clock time. The cleanup job improves housekeeping; correctness
also resides in the critical section.

## 5.7 Indexing and analytics

The reservation date/table index supports per-day availability queries; the
unique active-slot index is also an integrity constraint. Order reservation IDs
and item foreign keys support association queries. The loyalty ledger indexes
user/time and expiry; coupons index their validity window. Rating aggregates
serve ranking reads without repeatedly scanning all review rows.

The dining catalogue's primary key gives a stable ordering for availability
responses, while the table number has a named unique constraint. M6's existing
reader aggregates operational table counts and seats by zone. Available-table
APIs return only `available`; M6 turnover uses `available` plus `occupied` and
excludes `inactive`. These are different questions and must use different counts.

## 5.8 Migration and local-file strategy

Alembic is the deployment path. The chain begins with review tables (0001), audit
logs (0002), reservations (0003) and membership authentication (0004). Ordering
and loyalty revisions plus `m4_order_member` form one history branch; the
reservation end-time revision forms the other. `b7e4c1a9d2f3` merges them and
implements the discrete-slot state machine; `e72085d06f5b` adds the order's
reservation reference. M8 appends `m8_dining_tables` after that head, then the
separate guarded `m8_money_numeric` revision. Existing revision files are not
edited or removed.

Model discovery imports every module under src except generated migration files.
An import failure is fatal: skipping a model would hide its table from
Alembic autogenerate and could produce an unintended DROP. Table-completeness
and up/down/up tests validate the chain. The CI drift step remains non-blocking,
so a green aggregate job must not be described as proof of zero metadata drift.

The local CSV importer preserves table IDs. A JSON importer additionally
migrates table, dish, reservation, order and item history with preserved IDs,
explicit existing-member references and exact-cent prices. It validates duplicate
keys, ownership, capacity, slot grid and order totals, skips identical records,
and rejects conflicts. Default execution is a dry-run rollback; `--apply` commits
one transaction including its audit summary. Nonempty MySQL tests prove both
reservation links and order-price snapshots. Searches did not identify an
accessible original legacy dataset, so the supplied migration example is
explicitly synthetic; unseen original-data conversion is not claimed.

## 5.9 Demonstration seed and limitations

M8 seeds five named tables: three available, one occupied and one inactive.
This produces 3 available tables and 4 operational tables with 20 operational
seats. Re-running the seed inserts zero records and preserves edited table
status. The seed is explicitly a small demonstration catalogue, not evidence
that the earlier proposed large historical dataset was delivered.

DB-02 concerns timestamp default expressions; insertion behavior was verified.
DB-03 ordering-money storage is fixed by a separate guarded migration, with
original-value reconciliation still required if the preflight detects ambiguous
legacy floats. The acceptance notes distinguish these outcomes from the
dining-table creation migration and from migration of any original data file.
The original remote member8 branch also contained deleted shared migrations and
tracked environment files; the repair is based on current main and carries only
reviewable source, tests and documentation.
