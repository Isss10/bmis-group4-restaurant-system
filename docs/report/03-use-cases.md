<!--
  AUTHOR: M3 (RANXI HE)   SUPPORT: M2, M5
  TARGET: 6–7 pages       DUE: 20 Nov 2026 (drafted 13 Dec 2026)
  STATUS: drafted
  SOURCES: docs/requirements/REQUIREMENTS.md §2 (actors), §3 (five Mermaid use-case
           diagrams, already drawn and reviewed), §4 (FR tables), §6.1 (implemented
           loyalty rules); docs/report/02-requirements.md (Table 2.8 role matrix);
           group handbook §4.4 (roles), §4.5 (state vocabularies)
  RULE: no source code. Describe and explain only.
-->

# 3. Use Cases & Requirements Modelling

Chapter 2 recorded *what* the system must do, as a register of `FR-*` and `NFR-*`
identifiers. A register alone does not show that every requirement has someone who
triggers it, or that the requirements fit together into workflows a restaurant can
actually run. This chapter supplies that missing layer: it names the actors, draws
the use cases they participate in, describes the behaviour of the use cases that
carry the project's technical claims, and finally maps every functional requirement
onto at least one use case so that no requirement is left unmodelled.

The five use-case diagrams were authored and reviewed as part of the requirements
specification (`REQUIREMENTS.md` §3.1–3.5). They are reproduced here unchanged
rather than redrawn, so that the report and the specification cannot drift apart.
What this chapter adds is the interpretation of each diagram, the use-case
description tables that the marking rubric asks for and that do not exist
elsewhere, the reservation state machine, and the coverage matrix.

---

## 3.1 Modelling approach and notation

The chapter uses a single, conventional notation throughout, stated once here so
that the diagrams need no repeated legends.

**Actors** are drawn as circles carrying a role name. An actor is a role, not a
person: one person may act as a customer in the morning and, with a different
account, as a waiter at work. **Use cases** are drawn as rectangles carrying a
verb phrase, because the tool used for the source diagrams renders flowchart
nodes rather than ellipses; the semantics are unchanged and every reader of the
final PDF sees the same shapes the reviewers approved. **The system boundary** is
implied rather than boxed: everything that is not an actor circle is inside the
system. **Relations** are dashed arrows, labelled `include` or `extend`.

The two relation types are used with their standard meanings and the distinction
is load-bearing in this project:

- **`«include»`** marks behaviour the base use case *always* performs. The
  included use case is not independently triggerable — a customer cannot ask the
  system to "validate a slot conflict" on its own; it happens as a step of
  creating a reservation. Three such relations appear in the reservation module
  (§3.3.1) and each corresponds to a guarantee the project claims.
- **`«extend»`** marks behaviour that happens *conditionally*, at a defined
  extension point, and that is meaningless without the base use case. Rejecting a
  booking with `20001` is an extension of creating a reservation: it occurs only
  when a competing booking wins the race, and it has no life of its own.

**System actors.** One actor in this system is not a person. The hold-expiry job
is modelled as an actor because it initiates behaviour — it expires stale seat
holds every 60 seconds — with no human present and no token. Modelling it as an
actor rather than as an internal timer matters for two reasons. It gives the
expiry behaviour a named owner in the traceability chain (FR-RES-04), and it
makes visible the fact that expiry is a *triggered* concern rather than an
incidental side effect of a query. Chapter 6 returns to the point that correctness
must not depend on this actor running at all.

**Use-case identifiers.** `REQUIREMENTS.md` numbers use cases locally inside each
diagram, restarting at `UC1` in all five. That is convenient inside one diagram
and ambiguous across the report: "UC3" would mean four different things depending
on the module, and Chapters 6–10 are expected to cite use cases back. This
chapter therefore re-identifies every use case with a module prefix, keeping the
diagram's own ordering so the mapping stays mechanical.

Table 3.1. Use-case identifier mapping between the requirements specification and
this chapter.

| Module | Diagram in `REQUIREMENTS.md` | Local identifiers | Identifiers used here | Count |
|---|---|---|---|---|
| Reservation | §3.1 | `UC1`–`UC12` | `UC-RES-01`–`UC-RES-12` | 12 |
| Ordering | §3.2 | `UC1`–`UC10` | `UC-ORD-01`–`UC-ORD-10` | 10 |
| Membership & Loyalty | §3.3 | `UC1`–`UC11` | `UC-MEM-01`–`UC-MEM-11` | 11 |
| Ratings & Reviews | §3.4 | `UC1`–`UC9` | `UC-REV-01`–`UC-REV-09` | 9 |
| Analytics | §3.5 | `UC1`–`UC8` | `UC-ANA-01`–`UC-ANA-08` | 8 |

**Error codes.** The description tables cite the frozen five-digit application
codes rather than HTTP statuses alone, because the code identifies the business
case while the status identifies the protocol outcome. Both are given where a
table names a failure: for example a booking conflict is `20001` over HTTP 409,
while an illegal state transition is `20003` over HTTP 422. Chapter 2 §2.2.6
explains why the distinction is useful to a client, and Chapter 11 covers the
catalogue as a whole.

---

## 3.2 Actors

Five actors appear across the five diagrams: four human roles and one system
actor. The human roles are frozen by the collaboration handbook (§4.4) and are not
extended here; Table 2.8 in Chapter 2 is the authority for which endpoint group
each role may reach, and this chapter does not repeat that matrix.

Table 3.2. Actors, their scope in the diagrams, and the role claim carried in the
session.

| Actor | Kind | Participates in | Role claim |
|---|---|---|---|
| Customer | Human | Reservation, Ordering, Membership & Loyalty, Ratings & Reviews | `customer` |
| Waiter | Human | Reservation, Ordering, Ratings & Reviews | `waiter` |
| Manager | Human | Membership & Loyalty, Analytics | `manager` |
| Admin | Human | Membership & Loyalty | `admin` |
| Hold-expiry job | System | Reservation | none (no session) |

Three properties of this set are worth stating explicitly, because they shape
several use cases below.

**The roles are hierarchical, not disjoint, on the staff side.** Admin ⊃ Manager ⊃
Waiter: an administrator may do everything a manager may, and a manager may do
everything a waiter may. The diagrams draw only the *lowest* role that needs a
given use case — the analytics diagram shows Manager, not Manager and Admin — so
that each diagram names the least privilege required. The server-side
enforcement that makes this safe is FR-MEM-02, and Chapter 8 describes it.

**The customer role is genuinely disjoint.** A customer is not a weaker waiter; it
is an end-user role with its own resource-ownership rules. The practical
consequence appears repeatedly in §3.4: a customer may cancel *their own*
reservation and read *their own* points balance, and the server verifies ownership
rather than trusting an identifier supplied in the request. This is why "list
reservations" is two use cases (`UC-RES-04` and `UC-RES-05`) rather than one with
a filter parameter — the two differ in what the server is willing to return, not
only in what the client asks for.

**The staff roles do not appear in the customer-facing modules beyond
moderation.** A waiter appears in the reviews module only to work the moderation
queue, because review submission itself is restricted to customers whose
completed order contains the dish (FR-REV-01). Modelling a waiter as able to
submit a review would describe a permission the system deliberately withholds.

---

## 3.3 Use-case diagrams

One diagram per module, in the order the requirements specification uses. Each is
followed by the reading that the diagram alone does not carry.

### 3.3.1 Reservation module

Figure 3.1. Reservation module use cases (Objective a).

```mermaid
flowchart LR
    C((Customer))
    W((Waiter))
    JOB((Hold-expiry job))

    C --> UC1[Browse available tables and slots]
    C --> UC2[Create reservation]
    C --> UC3[Cancel own reservation]
    C --> UC4[View own reservations]
    W --> UC5[View all reservations]
    W --> UC6[Update reservation status]
    W --> UC7[Mark no-show]
    JOB --> UC8[Expire stale seat holds]

    UC2 -.->|include| UC9[Validate slot conflict under lock]
    UC2 -.->|include| UC10[Create temporary seat hold]
    UC6 -.->|include| UC11[Validate state-machine transition]
    UC2 -.->|extend| UC12[Reject: slot already booked 20001]
    UC10 -.->|extend| UC8
```

The diagram separates four customer-facing use cases (`UC-RES-01` to `UC-RES-04`)
from three staff operations (`UC-RES-05` to `UC-RES-07`) and one system-triggered
use case (`UC-RES-08`). The split is not cosmetic: the staff use cases are the
only ones reachable with a staff session, and `UC-RES-05` returns every
reservation while `UC-RES-04` returns only the caller's own.

Three `«include»` relations carry the module's guarantees. Creating a reservation
always validates the slot conflict (`UC-RES-09`) and always creates a temporary
seat hold (`UC-RES-10`); updating a status always validates the transition
(`UC-RES-11`). None of the three can be skipped by a caller, which is exactly why
they are modelled as included rather than as optional steps.

The `«extend»` from `UC-RES-02` to `UC-RES-12` is the project's central
concurrency claim in modelling form. A booking attempt that loses a race does not
produce a second row; it produces a rejection carrying `20001`. NFR-01 turns this
extension into the measurable property that fifty simultaneous requests for one
table and slot yield exactly one success and forty-nine `20001` responses, and
Chapter 12 reports the evidence. The second `«extend»`, from `UC-RES-10` to
`UC-RES-08`, records that the seat hold is the thing the expiry job eventually
clears — the hold is created inside the booking flow but released by a different
actor on a different schedule.

### 3.3.2 Ordering module

Figure 3.2. Ordering module use cases (Objectives a, b).

```mermaid
flowchart LR
    C((Customer))
    W((Waiter))

    C --> UC1[Browse menu by category]
    C --> UC2[View dish detail]
    C --> UC3[Submit food order]
    W --> UC4[View food-order list]
    W --> UC5[Update order status]

    UC3 -.->|include| UC6[Attach order to an active reservation]
    UC3 -.->|include| UC7[Snapshot dish prices into order items]
    UC5 -.->|include| UC8[Emit order-completed event]
    UC8 -.->|extend| UC9[Membership: award points]
    UC8 -.->|extend| UC10[Reviews: unlock review eligibility]
```

Two included use cases define what an order *is* in this system. `UC-ORD-06`
attaches the order to an active reservation, which is what makes a food order a
restaurant service rather than a free-floating basket (FR-ORD-02). `UC-ORD-07`
copies each dish's current price into the order line at submission time, so a
later menu change cannot retroactively alter what a customer was charged
(FR-ORD-03). The second is a modelling decision with a financial consequence, and
it is the reason an order line stores its own price rather than referencing the
menu.

The pair of `«extend»` relations leaving `UC-ORD-08` is the only place in the
five diagrams where one module's use case extends into two others. When staff
advance an order to `COMPLETED`, the system emits a completion event; that event
is what awards loyalty points and what unlocks review eligibility for the dishes
in the order. FR-ORD-05 exists precisely to make this coupling an explicit
requirement rather than an emergent side effect, and the modelling choice of an
*event* rather than a direct call is deliberate: the ordering module does not
write to the points ledger or the review tables. It announces a fact that other
modules consume. Chapter 6 describes the ordering side of this boundary and
Chapter 8 the membership side.

### 3.3.3 Membership & Loyalty module

Figure 3.3. Membership and Loyalty module use cases (Objective c).

```mermaid
flowchart LR
    C((Customer))
    M((Manager))
    A((Admin))

    C --> UC1[Register]
    C --> UC2[Log in]
    C --> UC3[View points balance and tier]
    C --> UC4[Redeem coupon on an order]
    M --> UC5[Configure coupons and tiers]
    M --> UC6[Query audit log]
    A --> UC7[Manage users and roles]

    UC2 -.->|include| UC8[Issue JWT access and refresh tokens]
    UC4 -.->|include| UC9[Validate coupon stacking rules]
    UC4 -.->|include| UC10[Append points-ledger entries]
    UC7 -.->|include| UC11[Write permission-grant audit entry]
```

This diagram is where the role hierarchy of §3.2 becomes visible as separate
actors. Coupon and tier configuration (`UC-MEM-05`) and audit-log queries
(`UC-MEM-06`) belong to the Manager; user and role administration (`UC-MEM-07`)
belongs to the Admin alone. Drawing them against three distinct actors makes the
separation of duties legible: the role that can grant permissions is not the role
that configures commercial rules.

Two included use cases are worth naming. `UC-MEM-08` — issuing access and refresh
tokens — is included by sign-in, so no flow in the system can obtain a session
without it. `UC-MEM-10` appends entries to the points ledger, and it is included
by coupon redemption rather than being a standalone operation: the ledger is
append-only (FR-MEM-03), so a balance is always derived by summing eligible
entries and is never edited in place. That constraint is what makes the balance
auditable, and it is why the diagram shows an *append* rather than an *update*.

### 3.3.4 Ratings & Reviews module

Figure 3.4. Ratings and Reviews module use cases (Objective c).

```mermaid
flowchart LR
    C((Customer))
    W((Waiter))

    C --> UC1[Submit review for a dish]
    C --> UC2[Browse dish reviews and rankings]
    W --> UC3[Work moderation queue]
    W --> UC4[Approve or reject a review]

    UC1 -.->|include| UC5[Verify customer ordered this dish]
    UC1 -.->|include| UC6[Apply rate limit]
    UC2 -.->|include| UC7[Rank by Bayesian average]
    UC4 -.->|include| UC8[Write review-moderation audit entry]
    UC1 -.->|extend| UC9[Reject: not order-verified]
```

Review submission (`UC-REV-01`) carries two included checks and one extension, and
together they encode the module's integrity rules. The order-verification check
(`UC-REV-05`) is what makes a review a statement about a meal the customer
actually ate; the rate limit (`UC-REV-06`) bounds how many such statements one
account can produce per minute, five by default. The extension `UC-REV-09` is the
failure branch of the first check: a customer who did not order the dish is
authenticated and otherwise permitted to review, so the rejection is an ownership
failure rather than a missing credential.

Browsing reviews (`UC-REV-02`) includes Bayesian ranking (`UC-REV-07`). This is a
requirement, not an implementation preference: FR-REV-03 states that a dish with
one five-star review must not outrank a dish with two hundred reviews averaging
4.8. The confidence parameter that governs how much a sparse sample is pulled
toward the prior is one of the business rules the requirements register still
lists as open (§6, question 7), so this chapter names the mechanism without
fixing a number.

Moderation (`UC-REV-03`, `UC-REV-04`) is drawn against the Waiter because
FR-REV-05 holds every new review in `PENDING` until staff act on it, and rejected
reviews never appear publicly. The included audit write (`UC-REV-08`) reflects
FR-XX-03: a moderation decision is a back-office state change and is therefore
recorded with its before and after state.

### 3.3.5 Analytics module

Figure 3.5. Analytics module use cases (Objective e).

```mermaid
flowchart LR
    M((Manager))

    M --> UC1[View revenue trend]
    M --> UC2[View table turnover]
    M --> UC3[View hourly demand heat map]
    M --> UC4[View no-show rate]
    M --> UC5[Get dish recommendations]

    UC1 -.->|include| UC6[Read aggregates from ordering module]
    UC2 -.->|include| UC7[Read aggregates from reservation module]
    UC4 -.->|include| UC7
    UC5 -.->|include| UC8[Run hybrid recommender offline]
```

The analytics diagram has a single actor and five manager-facing use cases, but
its structure encodes one architectural rule that the handbook fixes: the
dashboard never writes cross-module SQL. Revenue reads aggregates from the
ordering module (`UC-ANA-06`); turnover and no-show rate read aggregates from the
reservation module (`UC-ANA-07`). Modelling those reads as included use cases
rather than as implementation detail makes the dependency direction explicit —
analytics consumes what the other modules publish, and does not reach into their
tables. Chapter 10 describes how that boundary is enforced.

Two of the five use cases depend on modelling decisions made elsewhere in this
chapter. The no-show rate (`UC-ANA-04`) is computable only because `NO_SHOW` is a
distinct terminal state rather than a kind of cancellation, which §3.5 explains.
The recommender (`UC-ANA-05`) runs offline (`UC-ANA-08`) and is evaluated with
Precision@K and MAE rather than being judged by the dashboard's appearance; its
weighting between collaborative and content signals is the second of the
register's open business rules.

---

## 3.4 Use-case descriptions

The diagrams show which use cases exist and how they relate. They do not show
what a use case *does* — its preconditions, its steps, its failure branches. That
is what the rubric asks for, and it is the part of this chapter that did not exist
anywhere in the repository before now.

Five use cases are described in full because they carry the project's technical
weight: the booking conflict guarantee, the price snapshot, review verification,
coupon evaluation, and state-machine enforcement. The remainder are summarised in
Table 3.8, which is sufficient to establish that each one has an actor, a trigger
and a failure behaviour.

### 3.4.1 Create reservation

Table 3.3. `UC-RES-02` — Create reservation.

| Field | Description |
|---|---|
| **Use case** | Create reservation (`UC-RES-02`) |
| **Primary actor** | Customer |
| **Supporting actor** | Hold-expiry job, indirectly, through the seat hold it will later clear |
| **Preconditions** | The caller holds a valid customer session. The requested date is today or later. The requested slot start lies on the frozen 30-minute grid within operating hours. |
| **Trigger** | The customer submits a table, a date, a slot start and a party size. |
| **Main success scenario** | 1. The system validates the request shape and rejects malformed input with `10001` / HTTP 422.<br>2. The system derives the customer identity from the session, never from the request body.<br>3. The system checks whether the requested table and slot is already occupied (`UC-RES-09`).<br>4. Finding the slot free, the system creates a temporary seat hold (`UC-RES-10`): a reservation row in state `HELD` with an expiry ten minutes after creation.<br>5. The system records an audit entry naming the actor, the resulting state and the request identifier.<br>6. The system returns the created reservation in the frozen success envelope. |
| **Postconditions** | One `HELD` reservation exists for the table and slot, and it occupies that slot until it is confirmed, cancelled or expired. No other row was created. |
| **Extensions and alternative flows** | **3a. Slot already booked.** A competing request commits first. The system rejects with `20001` / HTTP 409 and writes no row (`UC-RES-12`). This is the externally visible evidence for NFR-01.<br>**3b. Expired hold in the way.** A previous `HELD` row exists but its expiry has passed. It does not count as occupying, so the slot is treated as free and the stale row is swept.<br>**4a. Concurrent insert loses the race.** Two requests pass the availability check simultaneously; the database's uniqueness constraint rejects the loser, which the system maps to the same `20001` as 3a so the client sees one consistent failure.<br>**1a. Validation failure.** A past date, a slot off the grid, or a missing field yields `10001` / HTTP 422.<br>**Auth.** No credential yields `30001` / HTTP 401; a malformed, expired or revoked credential yields `30002` / HTTP 401; a staff session attempting a customer-only operation yields `30003` / HTTP 403. |
| **Satisfies** | FR-RES-02, FR-RES-03, FR-RES-08 |

Two aspects of this description deserve comment. First, the conflict check at step
3 and the constraint behind step 4a are not redundant. The check exists so that
the common, predictable case produces a clean `20001` without an exception path;
correctness comes from the uniqueness constraint, which cannot be forgotten by a
code path the way a lock can. A reader who asks "why both?" is asking the right
question, and Chapter 4 answers it in terms of the storage design.

Second, the model places explicit customer confirmation *inside* this use case
rather than creating a separate "confirm reservation" use case. The requirement
(FR-RES-02) is that a reservation reaches `CONFIRMED` only on explicit customer
confirmation, and that confirmation is a transition out of `HELD` performed by the
same actor on the same resource. It is therefore described as a continuation of
`UC-RES-02` and as the `HELD → CONFIRMED` edge of §3.5, not as an independent
goal.

### 3.4.2 Submit food order

Table 3.4. `UC-ORD-03` — Submit food order.

| Field | Description |
|---|---|
| **Use case** | Submit food order (`UC-ORD-03`) |
| **Primary actor** | Customer |
| **Preconditions** | The caller holds a valid customer session. An active reservation exists for that customer — one in `HELD`, `CONFIRMED` or `SEATED`. The referenced dishes exist and are available. |
| **Trigger** | The customer submits an order containing one or more dish references with quantities, attached to a reservation. |
| **Main success scenario** | 1. The system validates the request shape; malformed input yields `10001` / HTTP 422.<br>2. The system resolves the reservation and verifies that it belongs to the caller.<br>3. The system attaches the order to that reservation (`UC-ORD-06`).<br>4. For each line, the system copies the dish's current price into the order item (`UC-ORD-07`).<br>5. The system writes the order in state `PENDING` with its items, in one transaction.<br>6. The system returns the created order in the frozen success envelope. |
| **Postconditions** | One `PENDING` order exists, bound to the reservation, and each order line carries its own frozen unit price. No menu row was modified. |
| **Extensions and alternative flows** | **2a. Reservation not found.** `40001` / HTTP 404.<br>**2b. Reservation belongs to another customer.** `30003` / HTTP 403. The caller is authenticated and simply may not attach an order to someone else's booking; returning 404 here would hide the ownership rule.<br>**2c. Reservation is not active.** A cancelled, expired, no-show or completed reservation cannot carry a new order; rejected with `10001` / HTTP 422.<br>**1a. Empty or malformed order.** `10001` / HTTP 422.<br>**Auth.** `30001` / HTTP 401 when no credential is supplied, `30002` / HTTP 401 when it is invalid. |
| **Satisfies** | FR-ORD-02, FR-ORD-03 |

The price snapshot at step 4 is the reason an order line is a value rather than a
reference. If the line stored only a dish identifier and resolved the price at
read time, a menu update would silently rewrite the history of every order placed
before it — which would make revenue reporting wrong and would make a customer's
receipt disagree with what they were charged. FR-ORD-03 states the requirement in
one sentence; the modelling consequence is that `UC-ORD-07` is *included*, not
optional, and cannot be bypassed by any caller.

### 3.4.3 Submit review

Table 3.5. `UC-REV-01` — Submit review for a dish.

| Field | Description |
|---|---|
| **Use case** | Submit review for a dish (`UC-REV-01`) |
| **Primary actor** | Customer |
| **Preconditions** | The caller holds a valid customer session. A `COMPLETED` order belonging to that customer contains the dish being reviewed. |
| **Trigger** | The customer submits a rating and review text for a dish, identifying the order it relates to. |
| **Main success scenario** | 1. The system validates the request shape; malformed input yields `10001` / HTTP 422.<br>2. The system verifies that the caller ordered this dish in a completed order (`UC-REV-05`).<br>3. The system verifies that no review already exists for this dish, customer and order combination.<br>4. The system applies the submission rate limit (`UC-REV-06`), five per minute per user by default.<br>5. The system stores the review in state `PENDING`.<br>6. The system returns the created review in the frozen success envelope. |
| **Postconditions** | One `PENDING` review exists and is not publicly visible. No ranking changed, because only approved reviews contribute to it. |
| **Extensions and alternative flows** | **2a. Not order-verified.** The caller is authenticated and may review in general, but did not order this dish. Rejected with `30003` / HTTP 403 (`UC-REV-09`).<br>**3a. Duplicate review.** The same dish, customer and order already has a review; rejected rather than silently overwritten.<br>**4a. Rate limit exceeded.** The submission is refused and the limit hit is recorded; the review is not stored.<br>**Auth.** `30001` / HTTP 401 or `30002` / HTTP 401 as above. |
| **Satisfies** | FR-REV-01, FR-REV-02, FR-REV-04, FR-REV-05 |

The precondition is what distinguishes this module's reviews from a general
comment system: eligibility is a query over the reservation and order records,
not a flag on the account. Two consequences follow. A customer who has never
ordered cannot review at all, which is the point. And a review's credibility is
traceable to a specific completed order, so a dispute about whether a review is
genuine can be settled by looking at that order rather than by trusting the
reviewer.

### 3.4.4 Redeem coupon on an order

Table 3.6. `UC-MEM-04` — Redeem coupon on an order.

| Field | Description |
|---|---|
| **Use case** | Redeem coupon on an order (`UC-MEM-04`) |
| **Primary actor** | Customer |
| **Preconditions** | The caller holds a valid customer session. The account holds a coupon that is unspent and within its validity window. The order subtotal meets the coupon's minimum spend. |
| **Trigger** | The customer asks the system to apply a coupon to an order, either as a quotation or as a redemption. |
| **Main success scenario** | 1. The system validates ownership, availability, validity and minimum spend against the original subtotal.<br>2. The system applies the applicable membership tier discount first.<br>3. The system evaluates the coupon against the stacking rules (`UC-MEM-09`): an `EXCLUSIVE` coupon may not combine with another coupon; among `STACKABLE` coupons, percentage discounts are applied before fixed amounts.<br>4. Each discount is rounded to cents and capped at the amount still payable, so the total can never go negative.<br>5. For a quotation, the system returns the computed payable amount and leaves the coupon unspent.<br>6. For a redemption, the system appends the corresponding entries to the points ledger (`UC-MEM-10`) and writes an audit row. |
| **Postconditions** | A quotation changes nothing. A redemption consumes the coupon and appends ledger entries; no existing ledger entry was modified. |
| **Extensions and alternative flows** | **1a. Coupon not owned, already spent or expired.** Rejected; no discount applied.<br>**1b. Minimum spend not met.** Rejected against the original subtotal, before any tier discount.<br>**3a. `EXCLUSIVE` coupon combined with a second coupon.** Rejected as a whole rather than partially applied.<br>**Auth.** `30001` / HTTP 401 or `30002` / HTTP 401 as above. |
| **Satisfies** | FR-MEM-03, FR-MEM-05, FR-MEM-06 |

Two modelling points carry weight here. The distinction between quotation and
redemption at steps 5 and 6 exists because a customer must be able to see what a
coupon would do before committing to it; a quote that consumed the coupon would
make comparison impossible. And the append-only ledger at step 6 means the
redeem operation *adds* rows rather than updating a balance column, which is what
makes the balance reconstructible and auditable after the fact.

The evaluation order in step 3 is documented as implemented behaviour in the
requirements register (§6.1) because the register still lists the general
stacking policy as an open business rule. This chapter reports the behaviour the
system has, and does not present it as a decision the group has ratified.

### 3.4.5 Update reservation status

Table 3.7. `UC-RES-06` — Update reservation status.

| Field | Description |
|---|---|
| **Use case** | Update reservation status (`UC-RES-06`) |
| **Primary actor** | Waiter (Manager and Admin may perform it as well) |
| **Preconditions** | The caller holds a session whose role is waiter, manager or admin. The target reservation exists. |
| **Trigger** | A staff member requests a status change for one reservation. |
| **Main success scenario** | 1. The system authenticates the caller and checks that the role is permitted; an authenticated but insufficient role yields `30003` / HTTP 403.<br>2. The system loads the reservation, taking a row lock so that two staff members changing the same reservation serialise.<br>3. The system checks the requested transition against the allowed-transition table (`UC-RES-11`).<br>4. Finding the transition legal, the system writes the new status and releases or retains the slot according to whether the new status is active.<br>5. The system appends an audit row naming the actor, the before and after status and the request identifier, inside the same transaction as the change.<br>6. The system returns the updated reservation in the frozen success envelope. |
| **Postconditions** | The reservation holds the new status. If the new status is terminal, the slot is free for another booking without any application code having to release it. If the audit write failed, the status change did not happen either. |
| **Extensions and alternative flows** | **3a. Illegal transition.** The requested target is not permitted from the current state. Rejected with `20003` / HTTP 422 and no change is written.<br>**4a. Concurrent modification.** Another writer committed between the read and the write. Rejected with `20004` / HTTP 409; the client must reload and retry.<br>**2a. Reservation not found.** `40001` / HTTP 404.<br>**Auth.** `30001` / HTTP 401 or `30002` / HTTP 401 as above. |
| **Satisfies** | FR-RES-05, FR-RES-06, FR-RES-08 |

The audit write at step 5 is deliberately inside the transaction rather than after
it. A status change that succeeded while its audit row failed would leave exactly
the kind of unexplained state that an audit log exists to prevent, so the two are
made to succeed or fail together.

Step 4's "releases or retains the slot" is worth reading carefully, because it is
where the state machine of §3.5 meets the storage design of Chapter 5. Whether a
reservation occupies its slot is not a flag the application maintains; it follows
from the status itself. A booking that becomes `CANCELLED`, `NO_SHOW`, `EXPIRED`
or `COMPLETED` stops occupying its slot as a direct consequence of the status
change, and no separate "release the table" step can be forgotten.

### 3.4.6 Remaining use cases

Table 3.8. The remaining use cases, with their actors, triggers and principal
failure behaviour.

| ID | Use case | Primary actor | Trigger | Principal failure behaviour | FR |
|---|---|---|---|---|---|
| UC-RES-01 | Browse available tables and slots | Customer | Requests availability for a date | `10001` for a past date; free slots only | FR-RES-01 |
| UC-RES-03 | Cancel own reservation | Customer | Cancels their own booking | `30003` if the booking is not theirs; `40001` if absent | FR-RES-06 |
| UC-RES-04 | View own reservations | Customer | Lists their own bookings | `30001`/`30002` without a valid session | FR-RES-06 |
| UC-RES-05 | View all reservations | Waiter | Lists every booking | `30003` for a customer session | FR-RES-06 |
| UC-RES-07 | Mark no-show | Waiter | Records that a confirmed guest did not arrive | `20003` unless the booking is `CONFIRMED` | FR-RES-07 |
| UC-RES-08 | Expire stale seat holds | Hold-expiry job | 60-second sweep | No user-visible failure; correctness does not depend on it | FR-RES-04 |
| UC-RES-09 | Validate slot conflict under lock | — (included) | Step of `UC-RES-02` | Feeds `20001` | FR-RES-03 |
| UC-RES-10 | Create temporary seat hold | — (included) | Step of `UC-RES-02` | Ten-minute hold; feeds `UC-RES-08` | FR-RES-02, FR-RES-04 |
| UC-RES-11 | Validate state-machine transition | — (included) | Step of `UC-RES-06` | Feeds `20003` | FR-RES-05 |
| UC-RES-12 | Reject: slot already booked | — (extension) | Lost booking race | `20001` / HTTP 409 | FR-RES-03, NFR-01 |
| UC-ORD-01 | Browse menu by category | Customer | Opens the menu | Empty category renders as empty, not as an error | FR-ORD-01 |
| UC-ORD-02 | View dish detail | Customer | Selects a dish | `40001` for an unknown dish | FR-ORD-01 |
| UC-ORD-04 | View food-order list | Waiter | Lists live orders | `30003` for a customer session | FR-ORD-04 |
| UC-ORD-05 | Update order status | Waiter | Advances or cancels an order | `20003` for an illegal transition; `20004` on a stale write | FR-ORD-04 |
| UC-ORD-06 | Attach order to an active reservation | — (included) | Step of `UC-ORD-03` | Feeds `30003` / `40001` | FR-ORD-02 |
| UC-ORD-07 | Snapshot dish prices into order items | — (included) | Step of `UC-ORD-03` | No failure branch; price is read inside the transaction | FR-ORD-03 |
| UC-ORD-08 | Emit order-completed event | — (included) | Step of `UC-ORD-05` on reaching `COMPLETED` | Emitted once per completed order | FR-ORD-05 |
| UC-ORD-09 | Membership: award points | — (extension) | Order-completed event | Award is idempotent per order | FR-ORD-05, FR-MEM-03 |
| UC-ORD-10 | Reviews: unlock review eligibility | — (extension) | Order-completed event | Eligibility is derived, not stored | FR-ORD-05, FR-REV-01 |
| UC-MEM-01 | Register | Customer | Public registration | Always assigns the customer role | FR-MEM-01 |
| UC-MEM-02 | Log in | Any role | Submits credentials | `30002` on invalid credentials | FR-MEM-01 |
| UC-MEM-03 | View points balance and tier | Customer | Opens their loyalty view | Balance derived from unexpired ledger entries | FR-MEM-04 |
| UC-MEM-05 | Configure coupons and tiers | Manager | Changes commercial rules | `30003` for a non-manager session | FR-MEM-04, FR-MEM-06 |
| UC-MEM-06 | Query audit log | Manager | Queries audit entries | `30003` for a non-manager session | FR-MEM-06, FR-XX-03 |
| UC-MEM-07 | Manage users and roles | Admin | Creates accounts, changes roles | `30003` for a non-admin session; role change invalidates old sessions | FR-MEM-01, FR-MEM-06 |
| UC-MEM-08 | Issue JWT access and refresh tokens | — (included) | Step of `UC-MEM-02` | 60-minute access token, seven-day refresh session | FR-MEM-01 |
| UC-MEM-09 | Validate coupon stacking rules | — (included) | Step of `UC-MEM-04` | Feeds the `EXCLUSIVE` / `STACKABLE` rejection | FR-MEM-05 |
| UC-MEM-10 | Append points-ledger entries | — (included) | Step of `UC-MEM-04` | Append-only; never updates in place | FR-MEM-03, FR-MEM-06 |
| UC-MEM-11 | Write permission-grant audit entry | — (included) | Step of `UC-MEM-07` | Written with the role change, in one transaction | FR-MEM-06, FR-XX-03 |
| UC-REV-02 | Browse dish reviews and rankings | Customer | Opens a dish's reviews | Only approved reviews appear | FR-REV-03, FR-REV-05 |
| UC-REV-03 | Work moderation queue | Waiter | Opens pending reviews | `30003` for a customer session | FR-REV-05 |
| UC-REV-04 | Approve or reject a review | Waiter | Decides a pending review | Rejected reviews never become public | FR-REV-05, FR-XX-03 |
| UC-REV-05 | Verify customer ordered this dish | — (included) | Step of `UC-REV-01` | Feeds `30003` | FR-REV-01 |
| UC-REV-06 | Apply rate limit | — (included) | Step of `UC-REV-01` | Five per minute per user by default | FR-REV-04 |
| UC-REV-07 | Rank by Bayesian average | — (included) | Step of `UC-REV-02` | Confidence parameter still open in the register | FR-REV-03 |
| UC-REV-08 | Write review-moderation audit entry | — (included) | Step of `UC-REV-04` | Before/after snapshot recorded | FR-XX-03 |
| UC-REV-09 | Reject: not order-verified | — (extension) | Failed verification | `30003` / HTTP 403 | FR-REV-01 |
| UC-ANA-01 | View revenue trend | Manager | Selects a date range | Zero-fills missing days rather than returning empty | FR-ANA-01 |
| UC-ANA-02 | View table turnover | Manager | Selects a date range | Empty when no valid table records exist | FR-ANA-02 |
| UC-ANA-03 | View hourly demand heat map | Manager | Selects a date range | Empty when no qualifying reservations exist | FR-ANA-03 |
| UC-ANA-04 | View no-show rate | Manager | Selects a date range | `NO_SHOW / (NO_SHOW + COMPLETED)` | FR-ANA-04 |
| UC-ANA-05 | Get dish recommendations | Manager | Requests recommendations | Evaluated offline with Precision@K and MAE | FR-ANA-05 |
| UC-ANA-06 | Read aggregates from ordering module | — (included) | Step of `UC-ANA-01` | No cross-module SQL is written | FR-ANA-01 |
| UC-ANA-07 | Read aggregates from reservation module | — (included) | Step of `UC-ANA-02`, `UC-ANA-04` | No cross-module SQL is written | FR-ANA-02, FR-ANA-04 |
| UC-ANA-08 | Run hybrid recommender offline | — (included) | Step of `UC-ANA-05` | Weighting still open in the register | FR-ANA-05 |

---

## 3.5 Reservation state machine

The reservation lifecycle is the one place where the modelling must be exact,
because three other chapters depend on it: Chapter 6 describes the implementation,
Chapter 10 computes a metric from it, and Chapter 12 tests it. It is also where
the requirements specification and the running system have converged during the
project, and §3.5.4 records that convergence rather than describing a plan that
was never built.

### 3.5.1 States and transitions

Seven states are modelled. Three are *active* — they occupy the table and slot —
and four are *terminal* — nothing leaves them, and none of them occupies a slot.

Figure 3.6. Reservation state machine. The three active states occupy the table
and slot; the four terminal states release it.

```mermaid
stateDiagram-v2
    [*] --> HELD
    HELD --> CONFIRMED : customer confirms
    HELD --> CANCELLED : customer or staff cancels
    HELD --> EXPIRED : hold passes its expiry
    CONFIRMED --> SEATED : staff seat the guest
    CONFIRMED --> CANCELLED : customer or staff cancels
    CONFIRMED --> NO_SHOW : staff record a no-show
    SEATED --> COMPLETED : staff close the meal
    COMPLETED --> [*]
    CANCELLED --> [*]
    NO_SHOW --> [*]
    EXPIRED --> [*]
```

Table 3.9. Reservation transitions. The occupancy column records whether a
reservation in that state occupies its table and slot.

| From | Permitted targets | Occupies slot | Notes |
|---|---|---|---|
| `HELD` | `CONFIRMED`, `CANCELLED`, `EXPIRED` | Yes, while unexpired | Created by `UC-RES-02`; carries a ten-minute expiry |
| `CONFIRMED` | `SEATED`, `CANCELLED`, `NO_SHOW` | Yes | Reached only on explicit customer confirmation |
| `SEATED` | `COMPLETED` | Yes | Guest has arrived; the only way out is completion |
| `COMPLETED` | — (terminal) | No | The review-eligibility gate for FR-REV-01 |
| `CANCELLED` | — (terminal) | No | Cancelled by the customer or by staff |
| `NO_SHOW` | — (terminal) | No | Confirmed but the guest never arrived |
| `EXPIRED` | — (terminal) | No | A `HELD` row whose expiry passed |

Any transition not listed in Table 3.9 is rejected with `20003` over HTTP 422,
whatever the request says. `COMPLETED → SEATED` is unreachable by design: a meal
that has been closed cannot be re-opened, and a staff member who needs to correct
a mistake creates a new booking rather than rewinding an old one.

The legal transitions are expressed in the running system as an explicit
allowed-transition table consulted on every status change, rather than as
conditionals scattered through the service. Modelling it as a table rather than
as prose has a practical benefit that Chapter 12 relies on: the set of legal
transitions is a single inspectable artefact, so a test can assert that the
implementation permits exactly the transitions this chapter documents and no
others.

### 3.5.2 Why `NO_SHOW` is not a kind of `CANCELLED`

FR-RES-07 requires a distinct terminal state for a confirmed guest who never
arrived, and the reason is arithmetic rather than aesthetics. The no-show rate
(FR-ANA-04) is defined as `NO_SHOW / (NO_SHOW + COMPLETED)`. If a no-show were
recorded as a cancellation, the numerator would be indistinguishable from a guest
who cancelled in advance, and the ratio would silently measure something else. A
restaurant that cannot tell "they cancelled yesterday" from "they never showed
up" cannot manage its seating policy, which is the operational purpose the metric
serves.

The same reasoning explains why `COMPLETED` is a state of its own rather than an
implied outcome of `SEATED`. Review eligibility (FR-REV-01) is a query over the
reservation and order records, so a completed meal must be identifiable as such
rather than inferred from timestamps.

### 3.5.3 Occupancy and hold expiry

Whether a reservation occupies its slot follows from its status: the three active
states do, the four terminal states do not. Two consequences matter for the rest
of the report.

**A terminal transition releases the slot without an explicit release step.** When
a booking becomes `CANCELLED`, `NO_SHOW`, `EXPIRED` or `COMPLETED`, the table
becomes bookable again as a direct consequence of the status change. There is no
separate "free the table" operation that a code path could forget, which removes
one class of bug from the booking flow entirely.

**Expiry is correct even if the sweep never runs.** FR-RES-04 requires that an
expired hold must not count as occupying, and the requirement is met on the query
side rather than by trusting the background job: every occupancy query treats a
`HELD` row as occupying only while its expiry is still in the future. The
hold-expiry job of §3.3.1 is therefore an optimisation — it keeps the table small
and keeps the stored state consistent with what the queries already assume — and
not the mechanism that guarantees correctness. Chapter 6 describes how the
implementation achieves this.

### 3.5.4 Relationship to the rest of the report

Three chapters consume this model directly. Chapter 6 describes the reservation
and ordering implementation and refers to these transitions by name. Chapter 10
computes the no-show rate from the `NO_SHOW` and `COMPLETED` states defined here,
and its dashboard reads aggregates rather than this table. Chapter 12 tests the
transition table as a whole, including the negative cases that must return
`20003`.

The specification this chapter implements was written before the code existed, and
at that time it recorded a gap: the reservation service implemented only creation
and cancellation, with no explicit transition table and no handling of `SEATED`,
`NO_SHOW` or `EXPIRED`. That gap has since been closed — the seven-state flow and
the uppercase status vocabulary entered the main branch together, and the staff
back-office of Chapter 7 was built against them. The model above therefore
describes behaviour the system has, not behaviour it was merely meant to have. The
ordering module has an analogous six-state machine (`PENDING → ACCEPTED →
PREPARING → SERVED → COMPLETED`, with `CANCELLED` reachable from the first three)
which Chapter 6 covers; it is not repeated here because only the reservation
lifecycle is depended on by a metric in Chapter 10.

---

## 3.6 Requirement-to-use-case coverage

Every functional requirement must be realised by at least one use case. A
requirement with no use case is a requirement nobody modelled, and Chapter 12
would have nothing to evaluate it against. Table 3.10 is that check.

Table 3.10. Functional requirements and the use cases that realise them.

| Requirement | Use case(s) | Notes |
|---|---|---|
| FR-RES-01 | UC-RES-01 | See the gap note below |
| FR-RES-02 | UC-RES-02, UC-RES-10 | Hold created, confirmed only on explicit action |
| FR-RES-03 | UC-RES-09, UC-RES-12 | Conflict check plus uniqueness constraint |
| FR-RES-04 | UC-RES-08, UC-RES-10 | Correct on the query side; the job is an optimisation |
| FR-RES-05 | UC-RES-06, UC-RES-11 | Table 3.9 is the transition set |
| FR-RES-06 | UC-RES-03, UC-RES-04, UC-RES-05, UC-RES-06 | Staff list and change; customers see and cancel their own |
| FR-RES-07 | UC-RES-07 | Distinct terminal state |
| FR-RES-08 | UC-RES-02, UC-RES-03, UC-RES-06, UC-RES-07, UC-RES-08 | Every reservation write is audited |
| FR-ORD-01 | UC-ORD-01, UC-ORD-02 | |
| FR-ORD-02 | UC-ORD-03, UC-ORD-06 | |
| FR-ORD-03 | UC-ORD-03, UC-ORD-07 | Price frozen on the order line |
| FR-ORD-04 | UC-ORD-04, UC-ORD-05 | Six-state order machine, Chapter 6 |
| FR-ORD-05 | UC-ORD-08, UC-ORD-09, UC-ORD-10 | Event, not a direct cross-module write |
| FR-MEM-01 | UC-MEM-01, UC-MEM-02, UC-MEM-07, UC-MEM-08 | Public registration creates customers; staff accounts are administrator-managed |
| FR-MEM-02 | cross-cutting | Enforced as a precondition of every protected use case; no single use case owns it |
| FR-MEM-03 | UC-MEM-03, UC-MEM-10, UC-ORD-09 | Append-only ledger; balance derived |
| FR-MEM-04 | UC-MEM-03, UC-MEM-05 | Tier thresholds configurable by a manager |
| FR-MEM-05 | UC-MEM-04, UC-MEM-09 | Evaluation order documented in the register §6.1 |
| FR-MEM-06 | UC-MEM-05, UC-MEM-06, UC-MEM-07, UC-MEM-10, UC-MEM-11 | |
| FR-REV-01 | UC-REV-01, UC-REV-05, UC-REV-09, UC-ORD-10 | Eligibility unlocked by the order-completed event |
| FR-REV-02 | UC-REV-01 | Uniqueness of dish, customer and order |
| FR-REV-03 | UC-REV-02, UC-REV-07 | Confidence parameter still open |
| FR-REV-04 | UC-REV-01, UC-REV-06 | Five per minute per user by default |
| FR-REV-05 | UC-REV-03, UC-REV-04 | Held in `PENDING` until staff act |
| FR-ANA-01 | UC-ANA-01, UC-ANA-06 | |
| FR-ANA-02 | UC-ANA-02, UC-ANA-07 | |
| FR-ANA-03 | UC-ANA-03, UC-ANA-07 | |
| FR-ANA-04 | UC-ANA-04, UC-ANA-07 | Depends on §3.5.2 |
| FR-ANA-05 | UC-ANA-05, UC-ANA-08 | Weighting still open |
| FR-XX-01 | cross-cutting | The envelope is a property of every response, not of one use case |
| FR-XX-02 | cross-cutting | Request identifier correlates response, log and audit row |
| FR-XX-03 | UC-RES-06, UC-ORD-05, UC-REV-04, UC-MEM-06, UC-MEM-11 | Audit at each back-office state change |
| FR-XX-04 | — (build artefact) | OpenAPI is generated from the running application, not modelled as a use case |

**Cross-cutting requirements are not gaps.** FR-MEM-02, FR-XX-01 and FR-XX-02 are
realised by every protected use case rather than by one of them, which is why they
appear as preconditions and failure branches throughout §3.4 instead of as rows in
Table 3.8. FR-XX-04 is a build and archiving obligation rather than user-visible
behaviour, and is deliberately absent from the diagrams.

**One modelling gap to flag.** FR-RES-01 requires availability to show the table
label, seat count and zone alongside free slots, and `UC-RES-01` models that
requirement faithfully. The running system cannot yet satisfy it in full: no table
catalogue exists in the schema, so availability is reported per numeric table
identifier over a fixed range and those three descriptive fields have nothing to
read. This is an implementation gap rather than a modelling gap — the use case is
correct and the requirement stands — and Chapter 6 records it as a remaining
catalogue dependency. It is noted here so that the report's modelling chapter and
implementation chapters do not appear to contradict each other.

**Open business rules are not gaps either.** The Bayesian confidence parameter
(FR-REV-03), the recommender weighting (FR-ANA-05), the maximum table occupation
and the operational definition of a no-show are recorded as open in the
requirements register (§6). The use cases that depend on them are modelled with
the mechanism named and the parameter left open, which is the honest position for
a requirements chapter: the group has not yet ratified a value, and inventing one
here would misrepresent a proposal as a decision.

---

## Author's notes — to resolve before merging

- [x] **Diagrams are reproduced, not redrawn.** All five use-case diagrams are the
      reviewed Mermaid sources from `REQUIREMENTS.md` §3.1–3.5, unchanged. Figure
      3.6 is the only new diagram in this chapter.
- [x] **§3.4 is written.** Five use cases carry full description tables
      (Tables 3.3–3.7) and the remaining forty-five are summarised in Table 3.8
      with actor, trigger, principal failure behaviour and FR coverage.
- [x] **§3.5 matches the code.** The seven-state machine, the explicit
      allowed-transition table and the `20003` rejection are implemented on the
      main branch. The note that previously recorded an implementation gap is
      resolved and now describes the convergence.
- [x] **Use-case numbering is consistent.** `UC-<MOD>-<nn>` throughout, with the
      mapping to the specification's local identifiers in Table 3.1. Chapters 6–10
      can cite these identifiers unambiguously.
- [ ] **Export the Mermaid to images.** M7 handles export at merge time. The
      diagrams this chapter adds or reproduces are: Figures 3.1–3.5 (five use-case
      diagrams) and Figure 3.6 (reservation state machine).
- [ ] **Confirm the gap note on FR-RES-01 with M1 and M8.** The table catalogue
      dependency is recorded in §3.6 and in Chapter 6; if the catalogue lands
      before the final PDF, both references need revisiting.
- [ ] **Cross-check FR coverage against the final register.** If any requirement
      is added or renumbered after this draft, Table 3.10 must be updated in the
      same PR, because it is the chapter's traceability artefact.
