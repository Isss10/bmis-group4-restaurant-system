<!--
  AUTHOR: M3 (RANXI HE)   SUPPORT: M4
  TARGET: 3 pages         DUE: 5 Dec 2026 (DDL #6 / #18)
  STATUS: draft — implementation and testing sections complete
  SOURCES: src/application/staff_service.py, src/presentation/api/routers/staff.py,
           frontend/src/components/StaffDashboard.vue, frontend/src/App.vue,
           tests/unit/test_staff_api.py, tests/unit/test_staff_dashboard_contract.py,
           tests/unit/test_membership_authorization.py,
           docs/requirements/REQUIREMENTS.md §4.1 FR-RES-06, §4.2 FR-ORD-04,
           manual §4.4 (role matrix)
  RULE: no source code. Screenshots, flowcharts and prose.
-->

# 7. Implementation — Staff Backend

## 7.1 Purpose and audience

The back office is used by waiters, managers and admins. It differs from the
customer app (M5) in both scope and permission: it lists **every** reservation
and order in the system rather than one customer's rows, and it is the only
place where staff advance a booking or an order through its state machine. All
three staff roles share these screens; the analytics dashboard remains
manager/admin only (ch.10). Objective (b) of the proposal assigns the module to
M3, with M4 as supporting tester.

## 7.2 Interface design

The staff desk is a fourth tab of the Vue 3 single-page application. It has two
states: a sign-in panel, and a workspace containing a toolbar plus two tables.

Sign-in -> access token -> two parallel list requests -> staff clicks a state
button -> PATCH -> both lists refresh. The reservation table shows ID, table,
date, slot start, party size, current status and the permitted next states as
buttons. The order table shows ID, customer name, total, creation time, status
and the same style of controls. Terminal rows show a muted "terminal" label
instead of buttons. Empty results are rendered as an explicit empty state; the
page contains no sample rows, and every value comes from the four staff
endpoints. Only legal next states are offered, so a waiter cannot accidentally
trigger an illegal-transition response.

Screenshots to be captured from the frozen UI before the final report (DDL #15).

## 7.3 Reservation management (FR-RES-06)

The staff router exposes a list and a status-change endpoint. Both go through
the `StaffService` facade into M2's `ReservationService` and its repository;
staff never reads another module's table directly (ARCHITECTURE.md §7). The
seven-state vocabulary is HELD, CONFIRMED, SEATED, COMPLETED, CANCELLED,
NO_SHOW and EXPIRED, always uppercase following M1's contract ruling. HELD may
move to CONFIRMED / CANCELLED / EXPIRED; CONFIRMED to SEATED / CANCELLED /
NO_SHOW; SEATED to COMPLETED; the four terminal states have no outgoing edge.
An illegal transition returns the frozen 20003, an unknown id returns 40001,
and an optimistic-lock race returns 20004. Cancelling or expiring a hold
releases the slot through the generated active-slot key (ch.5).

## 7.4 Order management (FR-ORD-04)

Orders are read and advanced through M5's `OrderingService` via the same
facade. The frozen flow is PENDING -> ACCEPTED -> PREPARING -> SERVED ->
COMPLETED, with CANCELLED available from every non-terminal state; COMPLETED
and CANCELLED are terminal. Legacy lowercase rows are normalised to the
uppercase vocabulary on read. Reaching COMPLETED posts a loyalty event consumed
by ch.8 and ch.9, so the back-office action is the entry point of the
customer→staff→points chain demonstrated in the E2E test (ch.12).

## 7.5 Authorisation in the back office

`require_staff()` expands to `require_roles(WAITER, MANAGER, ADMIN)` and is
attached to all four endpoints. The frozen role matrix is enforced
**server-side**: no bearer header gives 401/30001, a malformed, expired or
forged token gives 401/30002, and a valid customer token gives 403/30003. The
shared `auth_validator` additionally checks the token's session id and auth
version against the membership store, so a signed but revoked or disabled
session is rejected. Hiding a control in the page is a convenience, not a
security control — the API rejects the call even if the UI is bypassed. The
staff token is stored under its own local-storage key so signing in here does
not disturb the customer session. Cross-reference ch.8 and ch.11.

## 7.6 Audit trail from the back office

Every reservation status change runs inside one repository transaction: the row
is locked, the transition is validated, and an audit row with the before/after
snapshot, actor id, actor role and request id is written before commit. A
worked example: waiter 101 moves reservation 7 from HELD to CONFIRMED in
request `req_...`; the audit row records the old and new status and the same
request id that the response envelope returns, so the action can be traced from
the UI back to the log. Cross-reference ch.11 for the subsystem.

## 7.7 Verification (DDL #6 / #18)

| Check | Result |
| --- | --- |
| Frontend build (`vue-tsc -b && vite build`) | pass, 2242 modules transformed |
| `pytest tests/unit` | 494 passed / 2 skipped / 0 failed |
| `test_membership_authorization.py` + `test_staff_api.py` | 47 passed (four-role matrix, real SQLite rows, 20003 / 40001) |
| `test_staff_dashboard_contract.py` | 5 guards: no hard-coded data, four endpoints wired, uppercase vocabulary, transition tables identical to the backend state machines |
| `ruff check` / `ruff format --check` / `black --check` / `mypy` (59 files) | clean |
| `alembic heads` | single head `e72085d06f5b` |

---

## Author's notes — resolved / remaining

- [x] **Resolved (PR #20, PR #37):** the original draft warned that
      `StaffService` returned literal fake reservations and orders. Both list
      and update paths are now wired to the real reservation and ordering
      services, with unit tests asserting database-backed behaviour.
- [x] **Resolved (DDL #6):** the employee-side page did not exist on `main`.
      `StaffDashboard.vue` now calls all four real staff endpoints with a bearer
      token and renders no hard-coded data; a CI guard prevents regression.
- [ ] Screenshots for §7.2 must be taken from the frozen UI (DDL #15) and are
      intentionally not fabricated here.
- [ ] The Vite dev server has no `/api` proxy (unchanged from M5's pages), so
      the desk must be served same-origin with the FastAPI app for the relative
      API paths to resolve. Document the exact startup command in INSTALL.md
      during the final consistency check (DDL #17).
