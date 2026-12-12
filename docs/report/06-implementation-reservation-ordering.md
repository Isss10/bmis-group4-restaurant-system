<!--
  AUTHOR: M2 (KEYING CHEN)   SUPPORT: M5
  TARGET: 4–5 pages          STATUS: final draft v2 (11 Dec 2026)
  SCOPE: FR-RES-01..08, FR-ORD-01..05, NFR-01 and NFR-07
  RULE: no source code; diagrams use Mermaid and pseudocode is explanatory only.
-->

# 6. Implementation — Reservation and Ordering

Chapter 6 covers the customer journey from choosing a table to having an order
completed. The reservation component owns availability, temporary holds, conflict
detection and the booking state machine. The ordering component owns menu retrieval,
order submission and the order lifecycle. Together they cover FR-RES-01 to FR-RES-08
and FR-ORD-01 to FR-ORD-05. Section 6.3 is the service-side explanation of the
concurrency guarantee in NFR-01; the corresponding schema evidence belongs to
Chapter 5 §5.5.

The implementation separates HTTP handling, domain rules and persistence. Routers
translate token identity and request data into service calls. Reservation and ordering
services hold the business rules and raise typed domain errors; a shared middleware
turns those errors into the standard response envelope. Repository code owns database
sessions, locks and queries. This boundary lets the state machine, expiry decisions and
conflict outcomes be tested without starting MySQL or an HTTP server. MySQL-specific
locking and uniqueness behaviour is exercised separately by the integration suite.

## 6.1 Availability and slot selection (FR-RES-01)

Availability is defined over discrete thirty-minute slots from 11:00 through 21:30.
The slot list is generated from the opening hours and slot duration rather than stored
as a handwritten list. A date in the past and an off-grid or out-of-hours start time are
rejected with validation code `10001`. The discrete grid is also the basis of the unique
reservation key described in §6.3.

A slot is available when no reservation in an occupying state exists for its table,
date and start time. Occupancy depends on both state and, for a temporary hold, time.

Table 6.1. Reservation occupancy rules.

| State | Occupies the slot? | Explanation |
|---|---:|---|
| `HELD` before expiry | Yes | A customer is reserving the seat temporarily. |
| `HELD` at or after expiry | No | The dead hold must not block availability or a new booking. |
| `CONFIRMED` or `SEATED` | Yes | The guest is expected or currently present. |
| `COMPLETED` | No | The meal has ended, although the history remains. |
| `CANCELLED`, `NO_SHOW`, `EXPIRED` | No | Terminal states do not reserve a future table. |

The availability query applies the expiry test directly. It therefore returns the same
answer whether or not the cleanup sweep has run. The implementation currently enumerates
table identifiers 1–20 because the shared schema has no `dining_tables` catalogue on
`main`. It returns a table identifier and free slot starts, but not the label, seat count
or zone required by FR-RES-01, and it cannot yet reject a party larger than a table's
capacity. The analytics component has a read-only adapter for the agreed catalogue shape,
but that does not complete the reservation API. This limitation is recorded again in
§6.10.

## 6.2 Creating and confirming a booking (FR-RES-02)

Creating a reservation has two phases. The first validates the table identifier, dining
date, grid alignment, opening hours and positive party size. These checks need no
database transaction, so they finish before the critical section starts. The second phase
opens one transaction, resolves any expired hold for the exact slot, checks occupancy,
inserts a `HELD` row and writes its audit row. The expiry instant is calculated from the
configured hold lifetime, which defaults to 600 seconds. Keeping the lifetime in
configuration prevents the stored expiry and the sweep from interpreting it differently.

Creation never produces a `CONFIRMED` booking. Confirmation is a separate customer action.
The service checks ownership, detects that the hold has lapsed, and returns `20002` rather
than confirming a slot that may already have been given to somebody else. A successful
confirmation moves `HELD` to `CONFIRMED` and clears the expiry timestamp. A hold that is
never confirmed eventually becomes `EXPIRED` and stops occupying its slot.

## 6.3 Conflict detection under concurrency (FR-RES-03)

FR-RES-03 requires at most one active reservation for a `(table, date, slot start)` and
requires every losing concurrent request to receive `20001`, never a duplicate row. The
implementation combines an early conflict check with a database constraint that remains
effective even when two requests pass that check simultaneously.

The database runs at **READ COMMITTED**. This isolation level is intentional. A locking
read of an existing row takes an exclusive InnoDB record lock, which serialises changes to
that row. However, two locking reads for a slot that has no row yet do not lock the same
record under READ COMMITTED, so two inserts can still race into an empty slot. A plain
“select, then insert” algorithm is therefore insufficient. The unique constraint is the
layer that makes the guarantee independent of request timing.

The booking critical section is shown in Figure 6.1.

```mermaid
flowchart TD
    A["POST reservation<br/>authenticated customer"] --> B["Validate grid, date,<br/>hours and party size"]
    B -->|invalid| V["10001 · HTTP 422"]
    B -->|valid| C["BEGIN transaction"]
    C --> D["Lock existing rows for<br/>table + date + slot"]
    D --> E["Mark any lapsed HELD row<br/>EXPIRED and flush"]
    E --> F{"Does a live row<br/>still occupy the slot?"}
    F -->|yes| G["Roll back<br/>20001 · HTTP 409"]
    F -->|no| H["INSERT HELD row<br/>and audit entry"]
    H --> I{"Unique key<br/>accepted?"}
    I -->|no| J["Translate constraint violation<br/>to 20001 · HTTP 409"]
    I -->|yes| K["COMMIT<br/>code 0"]
```

*Figure 6.1. The booking critical section. The pre-check gives an ordinary conflict a
clear business response; the unique constraint guarantees correctness when two empty-slot
requests execute at the same instant.*

The persistence sequence has four properties that matter:

1. **The check and insert share one transaction.** A confirmation or expiry cannot commit
   between the occupancy decision and the new row without being visible to the transaction.
2. **Expired holds are released before insertion.** The transaction changes a lapsed
   `HELD` row to `EXPIRED`, flushes that change and then rechecks occupancy. The flush is
   required because the database-generated active key must become null before the new
   hold is inserted.
3. **The generated key includes only active states.** Its value is
   `table_id#slot_date#slot_start` for `HELD`, `CONFIRMED` and `SEATED`; it is null for
   terminal states. A unique index on that value permits unlimited historical rows but at
   most one active row for a slot. A cancelled or expired row therefore releases the slot
   without deleting its audit history.
4. **The reservation audit is in the same transaction.** The booking and its creation
   audit row either both commit or both roll back.

If the unique index rejects an insert, the service translates the database integrity error
into business code `20001` and the middleware returns HTTP 409 with the standard envelope.
The raw constraint message is not exposed. A separate update path locks the reservation
row, validates the legal source state and uses the optimistic version column. If another
writer changed that row since it was read, the version check fails and the service returns
`20004`, telling the client to reload. Thus `20001` denotes competition for an insert into
a free slot, while `20004` denotes a stale update to an existing record; conflating them
would make client recovery incorrect.

The strength of this design is demonstrated at the required scale. The MySQL acceptance
test creates fifty authenticated customers and a barrier that releases their booking
requests together. It repeats this for ten different dining dates. Every round must report
exactly one success, forty-nine `(409, 20001)` conflicts, no unexpected response, and
exactly one active database row. The lighter HTTP race with ten workers and five repeats
remains as a quick regression test. Together they cover both the required NFR-01 magnitude
and repeated endpoint behaviour.

## 6.4 Hold expiry without relying on the sweep (FR-RES-04)

Expiry has two complementary mechanisms. A sweep searches for lapsed `HELD` rows, changes
each to `EXPIRED`, writes an expiry audit row and releases its active key. The sweep is
idempotent, leaves live holds and confirmed bookings unchanged, and can be restricted to
one slot. It is exposed through a staff-only endpoint so an operator or scheduler can run
the same service method.

The safety mechanism is the query predicate, not the sweep. Availability excludes a
`HELD` row when `expires_at <= now`, and the booking transaction performs the same test
while holding the exact-slot rows. Consequently, a hold stops blocking a booking at the
instant it expires even if no sweep has run. The booking path also transitions the lapsed
row before inserting, which reconciles the query rule with the active-key index. A test
explicitly leaves the sweep uninvoked and verifies that the expired hold is reported free.

No periodic scheduler is configured in the current deployment. This does not permit a
stale hold to block a real booking, but it does mean terminal cleanup happens through the
booking/confirmation paths or the operational endpoint rather than automatically. The
report therefore claims the correctness property required by FR-RES-04, not the existence
of a deployed timer.

## 6.5 Reservation state machine (FR-RES-05, FR-RES-07)

The reservation aggregate has seven states and one explicit transition table. The table is
the authority used by both the specific customer actions and the generic staff status
update.

Table 6.2. Legal reservation transitions.

| From | To | Trigger |
|---|---|---|
| `HELD` | `CONFIRMED` | Customer confirms a live hold. |
| `HELD` | `CANCELLED` | Customer or staff cancels the hold. |
| `HELD` | `EXPIRED` | Expiry sweep or booking-time release. |
| `CONFIRMED` | `SEATED` | Staff seats the guest. |
| `CONFIRMED` | `CANCELLED` | Customer or staff cancels the booking. |
| `CONFIRMED` | `NO_SHOW` | Staff records that the guest did not arrive. |
| `SEATED` | `COMPLETED` | Staff completes the meal. |

`COMPLETED`, `CANCELLED`, `NO_SHOW` and `EXPIRED` are terminal. An unknown reservation
returns `40001`; an illegal transition returns `20003`. The source state is checked while
the row is locked, not against an earlier unlocked read. The complete 49-cell
source/target matrix is tested: seven legal edges succeed and the other forty-two return
`20003`.

`NO_SHOW` remains distinct from `CANCELLED` because FR-ANA-04 calculates the no-show rate
as `NO_SHOW / (NO_SHOW + COMPLETED)`. Merging the two would remove the numerator and mix a
late cancellation with an actual failure to attend. `COMPLETED` is terminal but not
occupying: the booking history remains, while the table becomes available for a later
slot. This is why terminality and occupancy are represented as separate properties in
Table 6.1.

## 6.6 Staff access and auditing (FR-RES-06, FR-RES-08)

All authenticated roles may list reservations, but the router derives scope from the
verified token. Staff receive all rows; a customer receives only reservations whose owner
matches the token subject. A customer reading or cancelling another owner's reservation
receives `30003` and HTTP 403. Ownership is checked during the cancel transaction under the
row lock, so the identity cannot be widened through a request field. Staff status updates
use the same transition table as customer actions.

Every successful reservation write records the actor when one exists, the action, the
changed before/after fields, and the request identifier. Creation, ordinary transitions,
cancellation, no-show and expiry have auditable outcomes. A rejected transition or failed
ownership check writes nothing. A system expiry records no human actor rather than
inventing one. The audit row is appended in the same database session as the state change,
so a failure in either rolls back both.

The manager-only aggregate endpoint is a read boundary for analytics. It returns total and
per-state reservation counts, seatings by table/date, and demand by weekday/hour, all
filtered by dining date. Ratios such as the no-show rate remain analytics policy and are
not calculated inside the reservation service.

## 6.7 Menu retrieval (FR-ORD-01)

The public menu endpoint accepts an optional category filter and returns the dish name,
category, description, price and image URL. The customer page uses the category values in
the response to group and filter the menu. Menu reads remain public so a visitor can browse
before authenticating; write operations require a customer token.

Two parts of FR-ORD-01 are not fully represented by the current contract. The database has
no dish availability flag, and the response schema does not expose one. Dishes can be
listed and ordered while their availability is not modelled. This is a functional gap even
though category display and dish details work.

## 6.8 Order submission and price integrity (FR-ORD-02, FR-ORD-03)

The customer interface requires a reservation identifier before submission. On the
supported path, the ordering service asks the reservation service for that booking under
the authenticated customer's ownership scope and rejects a booking that is not active.
Ordering does not query the reservation table directly, so the meaning of an active booking
remains owned by the reservation state machine.

The API request schema still declares `reservation_id` as optional for compatibility with
earlier ordering tests and legacy rows. When it is absent, the service does not perform the
required reservation validation. FR-ORD-02 is therefore met by the customer page and the
normal submitted payload, but it is not yet enforced for every direct API caller. Making
the field mandatory and migrating the remaining test fixtures is the completion action
recorded in §6.10.

Price integrity is implemented correctly. The browser sends dish identifiers and
quantities, not authoritative prices. The service loads each dish, copies its current price
into the order item, and calculates the order total using exact decimal arithmetic stored
in `NUMERIC(10,2)` columns. Later menu changes therefore cannot rewrite historical orders.
This supports reproducible revenue, loyalty calculations and invoices. A foreign key alone
would resolve the current menu price at read time and silently change past transactions.

## 6.9 Order lifecycle and cross-module handoff (FR-ORD-04, FR-ORD-05)

Staff can list orders and advance them through `PENDING → ACCEPTED → PREPARING → SERVED →
COMPLETED`, or cancel from any non-terminal state. Stored legacy values are normalised to
the uppercase vocabulary on read. The transition checks an explicit allowed-edge table
while the order row is locked, and each successful change records an audit entry. Illegal
edges return `20003`.

Reaching `COMPLETED` triggers the logical completion handoff required by FR-ORD-05. For an
order linked to an authenticated customer, the ordering service invokes the loyalty
service in the same database transaction, passing the recorded total. Points and the order
status therefore commit or roll back together. Review eligibility is not copied into a
second table: the review module asks ordering whether this customer has a completed order
containing the dish. That keeps completion as the single fact behind both downstream
behaviours and avoids direct cross-module table access.

This is a synchronous method handoff in the current monolith, not a message broker. The
report uses “completion event” to mean the transactionally coupled domain event, not a
published asynchronous message. An order without a customer identifier still completes and
is audited, but no loyalty award is possible because there is no account to credit.

## 6.10 Verification and remaining limitations

The following checks were run against the implementation described above. Reservation and
ordering unit suites use SQLite; the contention acceptance test uses MySQL 8 with the full
Alembic chain.

Table 6.3. Verification evidence and requirement status.

| Check | Evidence | Status |
|---|---|---|
| Reservation domain | 120 unit tests: lifecycle, occupancy, expiry, ownership, audit, aggregates and migration behaviour | Pass |
| State machine | All 49 source/target pairs; 7 legal, 42 rejected with `20003` | Pass |
| Expiry without sweep | Expired hold reported free before any sweep | Pass |
| NFR-01 contention | 50 simultaneous customers × 10 dates; each round 1 success, 49 `20001`, 1 active row | Pass |
| Order lifecycle | Unit tests cover legal chain, cancellation and terminal rejection | Pass |
| Price snapshot | MySQL integration verifies persisted decimal price and item total | Pass |
| FR-RES-01 completeness | Table catalogue, label/zone/seats and capacity validation absent | Partial |
| FR-ORD-01 completeness | Dish availability is not modelled or returned | Partial |
| FR-ORD-02 enforcement | Customer UI requires a reservation, but API schema still allows omission | Partial |

The first two partial requirements depend on shared contracts or other modules rather than
on the conflict algorithm. Completing FR-RES-01 requires the frozen `dining_tables`
catalogue to enter the shared migration chain, after which reservation availability can
read table metadata and validate party capacity. Completing FR-ORD-01 requires an agreed
dish-availability field. Completing FR-ORD-02 requires making `reservation_id` mandatory in
the request schema and updating legacy test fixtures. These are explicit final-integration
tasks; none is hidden behind a claim that the whole objective is finished.

