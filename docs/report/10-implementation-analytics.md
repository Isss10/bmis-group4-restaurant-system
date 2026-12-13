# 10. Implementation — Manager Analytics Dashboard

## 10.1 Dashboard purpose and data sources

The Manager Dashboard provides managers with a consolidated view of restaurant performance over a selectable reporting period. Its required operational indicators are completed-order revenue trends, table turnover, reservation demand by weekday and hour, and the no-show rate. The dashboard is implemented as a read-only analytics layer: it obtains order information through the M5 ordering service and reservation information through the M2 reservation service. It does not query those modules' tables directly, preserving the project's module boundaries.

The backend exposes analytics endpoints under `/api/v1/analytics`. The Vue dashboard requests the summary, revenue, table-turnover, and demand-heatmap resources and renders the results with ECharts. The selected date range is passed to each endpoint so that the KPI cards and charts describe the same reporting period.

## 10.2 Metric definitions

### 10.2.1 Revenue trend (FR-ANA-01)

Revenue for a reporting date is the sum of `total_price` for orders whose status is `COMPLETED` and whose `created_at` date falls on that date:

`Daily revenue = SUM(total_price) for COMPLETED orders grouped by DATE(created_at)`

This rule was confirmed for the M6 implementation. Orders in other states, including cancelled orders, are excluded. M5 currently exposes `created_at` but not a completion timestamp; consequently, completed-order revenue is attributed to the order creation date. The selected start and end dates are inclusive, and dates without completed orders are returned with zero revenue so that the trend chart has a continuous date axis.

### 10.2.2 Table turnover (FR-ANA-02)

The required measure is seatings per table per day:

`Daily table turnover = Number of seatings during the day / Total number of restaurant tables`

The current aggregation treats reservations in `SEATED` or `COMPLETED` states as seatings. The denominator must be the authoritative number of restaurant tables, not the number of tables that happened to receive a reservation during the selected day. M2's integration note describes its default table IDs 1–20 as a provisional assumption that still requires team confirmation. Therefore, M6 does not publish a numerical turnover result until the table count is confirmed. The API and dashboard expose this metric as unavailable rather than presenting an unverified value.

### 10.2.3 Hourly demand heat map (FR-ANA-03)

Demand is grouped by day of week and hour of the requested reservation slot. The slot start time determines the hour, rather than the time when the reservation record was created. The aggregation excludes cancelled and expired reservations. Weekdays use ISO numbering internally (Monday = 1 through Sunday = 7), and the frontend maps these values to weekday labels for the heat map.

### 10.2.4 No-show rate (FR-ANA-04)

The required formula is:

`No-show rate = NO_SHOW / (NO_SHOW + COMPLETED)`

Only reservations in the `NO_SHOW` and `COMPLETED` states are included in the denominator. Cancelled reservations are excluded. The selected date range is applied to the reservation slot date. The seven-state M2 reservation model, including `NO_SHOW` and `COMPLETED`, is present in the M6 branch. M6 consumes the agreed `status_counts` payload through M2's `ReservationService.stats(date_from, date_to)` application-service boundary; it does not query M2 tables directly or make an HTTP self-call. The reporting date is the reservation `slot_date`, as agreed with M2. A zero denominator returns `None` rather than a misleading 0% rate. The endpoint is manager/admin-only, consistent with the M6 dashboard access boundary.

## 10.3 Visualisation and API integration

The frontend is implemented in Vue and uses ECharts for the revenue line chart, table-turnover chart, and weekday-by-hour heat map. KPI cards show total revenue, completed orders, average table turnover, and no-show rate. A date-range selector updates the requests so the dashboard can be inspected over a common reporting period. When a metric's source data or business denominator is not yet available, the interface displays `--` and an explanatory note rather than a misleading zero.

The backend validates the date range, applies manager/administrator authorization to dashboard endpoints, and returns results through the project's shared success-response envelope. The frontend uses the same relative `/api/v1/...` request path convention as the existing application rather than hardcoding a localhost backend address. The analytics router is mounted at `/api/v1/analytics`; the router itself does not add a second analytics prefix.

A populated screenshot and seeded-data figures remain outstanding until a suitable team seed dataset is available. Revenue, demand, and no-show metrics can now be populated through the M5/M2 service boundaries; table turnover remains unavailable pending M8's authoritative table catalogue.

## 10.4 Integration status and limitations

The revenue aggregation reads orders through the M5 ordering service boundary. It counts only `COMPLETED` orders, sums `total_price`, and attributes each amount to the `created_at` date because M5 does not currently expose a completion timestamp. This rule was confirmed for M6. A service-level test now verifies the adapter and date filtering.

The seven-state M2 reservation model and migrations are present in the M6 branch. M6 accepted the four details of M2's aggregate contract: `date_from` / `date_to` parameters, filtering by `slot_date`, the complete payload (`total`, seven-key `status_counts`, `seatings_by_table`, and `demand_by_slot`), and manager/admin-only access. M2's aggregate service commit `f1c8ce9` was cherry-picked onto the M6 feature branch as `1d1c08b`. M6 now consumes hourly demand and status counts through `ReservationService.stats`; it does not query M2 tables directly or use HTTP self-calls. M1's OpenAPI archive update `158f190` was cherry-picked into M6 as `3341d7e`. The M5 customer-booking/order-security update `3de1a77` was then reviewed and cherry-picked as `541086f`; its `reservation_id` migration was applied locally through Alembic head `e72085d06f5b`. M5 ordering tests pass (**3 passed**) and the M6-focused analytics suite remains green (**50 passed**) after integration. The authoritative table count remains unconfirmed, so M6 continues to mark table turnover unavailable and does not use M2's provisional 20-table seed.

M8's latest coordination update confirms that the DiningTable schema is frozen and no field changes are planned. The agreed business rule is to count only effective, operable tables, excluding disabled, deleted, and temporary backup tables. `zone` uses the agreed business-area enum; records without a zone must be grouped separately as unassigned. M8 recommends that M6 consume real-time table data through an M8 business API, with periodic full synchronization for reconciliation. Repository inspection has not yet located a delivered dining-table migration, query repository, or business API on the checked remote branches. M6 has therefore implemented and unit-tested a source-independent zone aggregation function: it groups reservation rows by the zone mapped from their dining-table ID, preserves per-zone status counts, and places blank or missing zone mappings in a separate `UNASSIGNED` group. The function does not assume an endpoint path, a final zone enum list, or undocumented deletion/backup flags. It is ready to be connected once M8 provides the actual table-data contract. Table turnover remains unavailable until the authoritative table catalogue and operable-table filtering fields can be read.

The dashboard implementation in this chapter covers the four M6 manager analytics indicators. The hybrid dish recommender and its offline Precision@K/MAE evaluation are tracked separately with the teammate responsible for that work; no recommender algorithm or evaluation result is attributed to this dashboard implementation.

## 10.5 Verification status

The isolated Python 3.11.13 environment contains the runtime and development dependencies; `pip check` reports no broken requirements. The focused M6 analytics suite passes (**52 tests**), covering revenue aggregation and its M5 service adapter, M2 reservation aggregate integration, all five endpoint response envelopes and payload shapes, summary KPI orchestration, role authorization, reversed date ranges, and ranges exceeding 366 days. After M5 integration, the latest full unit suite reports **540 passed, 1 failed, and 2 skipped**. The sole failure remains the M4 system-audit test: its script authenticates as a waiter and expects the manager-only analytics summary endpoint to return 200, while the implemented manager/admin guard correctly returns 403. M4 confirmed that its audit fixture can be updated to authenticate as a manager while retaining a waiter-denied (403) assertion, and requested the latest M6 branch/commit before adapting its tests. The latest M6 branch/commit has been pushed for M4 to use; no M4-owned test code has been modified by M6. The M6 authorization guard has not been weakened. Ruff lint and format checks passed in the previous verification pass; the frontend production build was rerun after M5 integration and passes, with the existing Vite large-chunk advisory. Mypy on the analytics/ordering dependency set reports 29 errors across six files. This includes a confirmed M5 session-type mismatch: `get_db()` yields synchronous SQLAlchemy `Session`, while the ordering router/service originally annotated it as `AsyncSession`. M6 corrected only these type annotations to `Session` and removed the now-redundant cast; no order business logic, API contract, or transaction behavior was changed. The combined M5 ordering and M6 analytics tests pass (**53 passed**), Ruff and compile checks pass. The latest full unit suite is **540 passed, 1 failed, 2 skipped**; the sole failure is still M4's waiter-token call to the manager-only analytics summary endpoint (403). The ordering route/service methods remain `async def` while using synchronous ORM calls, so event-loop blocking remains a potential architecture concern for M5 to assess separately. A local `.env` file is Git-ignored and the configured application account successfully connects to MySQL 8.0.46 at `localhost:3306/restaurant`. Alembic migrations were applied successfully through new head `e72085d06f5b`, adding nullable `orders.reservation_id` with an index and foreign key. The database currently has no seed rows in the checked `orders`, `order_items`, `reservations`, `users`, and `dishes` tables, so live-data dashboard verification and a populated screenshot remain outstanding. Table turnover remains intentionally unavailable until M8 supplies an authoritative dining-table catalogue and confirmed active-table counting rule.


## 10.6 M6 final verification addendum (2026-12-06)

This addendum supersedes the earlier verification snapshot in §10.5 where test counts or ownership status differ.

M6 scope is the manager analytics dashboard and its four indicators: revenue trends, table turnover, hourly demand heat map, and no-show rate. The hybrid recommender and its Precision@K/MAE evaluation are owned by M9 and are not counted as unfinished M6 work.

The summary endpoint now exposes `total_reservations` from M2's aggregate `ReservationService.stats(...)["total"]`, which counts all reservation statuses in the selected dining-date range. The no-show rate remains a separate M6 calculation using `NO_SHOW / (NO_SHOW + COMPLETED)`. Revenue remains sourced from M5's ordering service and includes only `COMPLETED` orders, attributed to `created_at` because a completion timestamp is not exposed by that service. The heat map consumes M2's `demand_by_slot` aggregate and uses the reservation slot date/time.

Table turnover is intentionally unavailable until M8 provides the authoritative DiningTable data contract. M6 does not use M2's provisional 20-table assumption. The accepted filtering rule is to count only active, operable tables and exclude disabled, deleted, and temporary backup tables. Once M8 supplies the interface and exact fields, M6 must connect that denominator to the existing seating aggregate and calculate daily seatings per effective table. Until then, the dashboard shows an explicit unavailable state rather than a fabricated value.

The current local verification includes:
- Manager and administrator access to analytics endpoints; customer and waiter access is denied.
- Date-range validation, empty-data handling, revenue aggregation, no-show calculation, reservation totals, and hourly heat-map aggregation.
- MySQL-backed tests against the dedicated `restaurant_m6_test` database.
- Frontend production build and a browser rendering check using a Manager session.
- A 10-worker reservation concurrency test repeated five times; each round must produce exactly one successful booking, nine conflicts, and exactly one matching database row. The test now initializes FastAPI route metadata before worker threads start, avoiding a race in lazy Pydantic route construction.

The final combined regression run is recorded in the PR validation summary. No hybrid-recommender implementation or offline evaluation result is claimed by M6.


## 10.7 Dining-table integration (M8 schema freeze)

M8 confirmed the `dining_tables` schema: `id`, `table_no`, nullable `zone`, `seats`, and `status`. Zone values are `main`, `terrace`, and `private`, with null retained as unassigned. The status values are `available`, `occupied`, and `inactive`.

M6 now reads the frozen table contract from `dining_tables` through a read-only adapter. Both `available` and `occupied` tables are counted as operational tables for the turnover denominator; `inactive` tables are excluded. Daily seatings continue to come from M2's `ReservationService.stats(...)["seatings_by_table"]` aggregate, preserving module ownership of reservation data. Daily turnover is calculated as the sum of actual seatings divided by the number of operational dining tables. The date series includes zero-seating days.

The adapter deliberately does not import M8's ORM model or depend on its Alembic migration, because M8's current environment cannot run the global migration chain. If the table is not yet present in a database, the metric remains unavailable instead of returning a fabricated denominator. Once the table is created, the same read-only query uses the frozen schema without requiring a code change.

The capacity aggregation groups effective tables by `zone`, sums `seats`, and places null or blank zones in `UNASSIGNED`. Inactive tables are excluded from both the turnover denominator and effective capacity totals. The aggregation is covered by SQLite-backed unit tests; production MySQL integration remains dependent on M8's table being created in the shared environment.
