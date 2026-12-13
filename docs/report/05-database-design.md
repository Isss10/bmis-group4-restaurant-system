# 5. Database Design

**Author** YUANYUAN XUE (M8)

**Requirements covered** FR-RES-02, FR-RES-03, FR-RES-04, FR-RES-05, FR-RES-08,
FR-ORD-03, FR-ANA-02, NFR-01, NFR-05 and NFR-07.

## 5.1 Overview and choice of isolation level

Two guests can see the same free table at 19:00. Both may submit valid requests,
but only one can hold the slot. A third guest looking at tomorrow's availability
should still be able to book that table. The database must distinguish the
physical resource, the time of a visit and the temporary right to occupy it.

MySQL 8 stores the records in InnoDB tables. SQLAlchemy maps the business
entities to those tables and Alembic versions the schema. The dining catalogue
uses utf8mb4 for multilingual table labels and zones. The Docker configuration
sets READ COMMITTED at server startup and the connection setup explicitly selects
it for each MySQL session (NFR-07).

A plain read at READ COMMITTED sees a snapshot of committed data as of that
statement. If one transaction inserts a hold and then rolls back, another
guest's ordinary availability query never sees that provisional hold. If the
first transaction commits instead, a later query in the same session can see
the new booking. This is useful for short searches followed by a separate
booking request. A consistent snapshot across every read would still be out of
date by the time a guest decided to book.

READ UNCOMMITTED would allow a provisional change to influence a search.
REPEATABLE READ can retain an earlier snapshot across ordinary reads, and
InnoDB can take additional gap locks during locking range searches. SERIALIZABLE
can introduce contention even between reads and writes. With READ COMMITTED,
ordinary searches for a missing slot do not reserve the gap. Non-repeatable
reads and phantoms remain possible. Section 5.5 explains how the write path
handles this trade-off without relying on a previous search result.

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

**Figure 5.1. Foreign keys between the principal tables**

`dining_tables.id` and `reservations.table_id` are logically related, but the
current reservation column has no physical catalogue foreign key. Historical
bookings can therefore contain IDs absent from the catalogue. The M8 migration
adds the catalogue without silently rejecting or rewriting those bookings.
`audit_logs` and `dish_rating_stats` are independent persistence tables; ratings
and audit updates are coordinated by application transactions.

## 5.3 Principal table specifications

**Table 5.1. Principal tables and integrity rules**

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

## 5.4 Discrete slot grid and validation

Reservations identify a table and discrete slot with `table_id`, `slot_date` and
`slot_start`; the service validates the 30-minute grid. Unlike an arbitrary time
range, this representation can participate in an indexed uniqueness invariant.
No extra `time_slots` table is declared by the current schema.

The service checks the time grid and the allowed state transitions before
accepting a change. Database constraints independently enforce structural
rules such as positive seating capacity. A valid time and a valid party size
can still be submitted by two different people for the same slot. Validation
alone cannot decide which request should succeed.

## 5.5 Three layers of booking protection (FR-RES-03, NFR-01)

Figure 5.2 separates the two races. An edit targets a reservation that already
exists. A new booking can race before there is any reservation to lock. The
repository keeps the business write and its audit record in one transaction,
so a rollback cannot leave a successful booking event for a failed insert
(FR-RES-08, NFR-05).

```mermaid
flowchart TD
    A["Validated request"] --> B["1. Lock matching rows and check current state"]
    B --> C{"Operation"}
    C -->|Update| D["2. Compare the stored version"]
    D -->|Stale| E["Roll back: 20004"]
    D -->|Current| F["3. Enforce the unique active slot"]
    C -->|Insert| F
    F -->|Duplicate| G["Roll back: 20001"]
    F -->|Valid| H["Commit the change and its audit record"]
```

**Figure 5.2. Protection against concurrent edits and competing bookings**

**Layer 1 — lock the existing row.** Suppose a waiter is seating a party while
another operator tries to cancel the same booking. A locking read holds the
reservation until the first transaction finishes. The second operator's request
then checks the transition against the resulting state. Without the lock,
both operators could make their decisions from the same old status. A version
check could still reject one write, but only after both had worked on that
assumption. The lock also coordinates the release of lapsed holds with a new
booking for that slot.

**Layer 2 — detect stale edits.** A lock starts when acquired. It cannot tell
whether an object loaded earlier has already gone stale. If two sessions
load version 4 and one commits version 5, the other session's version-4 update
matches no row. SQLAlchemy reports a stale write and the service returns
20004. Without the version predicate, an update based on an earlier read could
overwrite a committed change after waiting for a lock. Slot uniqueness would
still hold because both edits affect the same reservation.

**Layer 3 — enforce uniqueness for active bookings.** When two guests request
an empty slot, neither has an existing row to lock or a version to compare.
Both may pass the occupancy check. The generated column `active_slot_key`
combines the table, date and start time for HELD, CONFIRMED and SEATED rows.
The unique index `uq_active_reservation` allows only one such key. If the
first insert commits, a competing insert fails and the service returns 20001.
Without this index, both bookings could commit.

For COMPLETED, CANCELLED, EXPIRED and NO_SHOW rows the generated key is NULL.
MySQL allows multiple NULL entries in the unique index. A cancellation therefore
frees the slot for another party while the original row remains available for
reporting. A permanent unique key on table and time alone would prevent rebooking.

**Table 5.2. Expected results for independent concurrency checks**

| Scenario | Observable result |
| --- | --- |
| Two operators changing the same row | The second transition is checked against the current state |
| An older session writes a superseded version | Error 20004 and no lost update |
| 50 guests request one free slot | One success, 49 conflicts with code 20001 and one active row |
| A new guest books after cancellation | One new active row and the earlier terminal record |

The [MySQL verification record](../testing/member8/2026-12-10.md) covers the
ten-round booking race and the two-session stale-write test. SQLite unit tests
exercise the business rules separately. The distinction matters because the
locking behaviour under evaluation belongs to InnoDB.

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

## 5.9 Interpretation of demonstration data

The small catalogue fixture illustrates why a dashboard and an availability
screen can show different counts. It contains three available tables, one
occupied table and one inactive table. A customer sees three available tables.
The manager counts four operational tables with 20 seats. For eight seatings in
one day the turnover is therefore 2.0 seatings per operational table. Using
only the three free tables would inflate this figure to 2.67 and make it change
whenever a party sat down. A catalogue alone supplies the denominator. The
numerator and the hourly demand distribution require dated reservations.
