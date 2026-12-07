# M6 Manager Dashboard 鈥?Development Progress Report

**Date:** 3 December 2026
**Branch:** `feature/analytics-dashboard`
**Current HEAD:** `1d1c08b` (M2 reservation aggregate commit `f1c8ce9` cherry-picked onto M6 branch)
**Status:** M2-backed heatmap and no-show metrics are integrated locally. M8 has started the dining-table model/repository work on separate patch branches, but its schema/migration and integration code are not yet ready for M6 to consume.

## 1. Work completed

- Accepted all four M2 aggregate endpoint contract choices:
  - Query parameters: `date_from` / `date_to`.
  - Reservation date filter: `slot_date` (service/meal date).
  - Payload: `total`, seven-key `status_counts`, `seatings_by_table`, and `demand_by_slot`.
  - Access: manager/admin only.
- Fetched and merged the latest `origin/main` (`6ed0d15`) into the M6 feature branch. Merge completed without conflicts; seven-state reservation model and related migrations/tests are now present.
- Created recovery branch `backup/m6-before-main-sync-20261202`; stashed and restored the current M6 WIP successfully. Earlier M6 stashes were retained.
- Created the isolated `.venv-py311` using Python 3.11.13 and installed both `requirements.txt` and `requirements-dev.txt`. The original `.venv` was not overwritten or deleted. The new environment is excluded locally through `.git/info/exclude`.
- Implemented completed-order revenue aggregation: only `COMPLETED` orders are counted, attributed to `created_at` date, as explicitly confirmed by the M6 owner.
- Implemented pure aggregation functions and unit tests for revenue, table turnover, demand heatmap, no-show rate, and date-range validation. After M2 pushed its agreed aggregate contract, M6 now reads reservation statistics through `ReservationService().stats(date_from, date_to)`; no cross-module SQL or HTTP self-calls are used.
- Integrated M2's `demand_by_slot` into the hourly heatmap (mapping `count` to the dashboard's `demand` field) and calculates no-show rate from the seven status counts using `NO_SHOW / (NO_SHOW + COMPLETED)`. A zero denominator returns `None`, not 0%.
- Table turnover remains unavailable until M8 provides the authoritative `dining_tables` count; M2's provisional 20-table seed is not used.
- Added date-range support and manager/admin authorization to analytics endpoints.
- Updated the Vue dashboard to use relative API paths, date selection, unavailable-metric placeholders, and reusable/resizable/disposable ECharts instances.
- Improved dashboard request UX: visible loading indicator, load-failure alert with retry action, and request sequencing so stale date-range responses cannot overwrite the latest selection. Pending requests are invalidated when the component unmounts.
- Updated the no-show KPI's empty-period message: it no longer says the M2 endpoint is pending; it distinguishes unavailable reservation data from a period with zero eligible COMPLETED/NO_SHOW reservations.
- Expanded Analytics API tests across all five endpoints: anonymous requests return 401, customer/waiter requests return 403, manager/admin requests succeed, and reversed or over-366-day date ranges return 422. Tests also verify the shared response-envelope keys and each endpoint's expected payload shape.
- Added a service-level test for the M5 ordering adapter, confirming the selected date range is applied and only completed orders contribute to revenue.
- Added a summary orchestration test verifying revenue, completed-order count, average turnover, no-show rate, availability flags, and consistent propagation of the selected date range.

## 2. M2 integration contract and dependency

The M2 handoff document describes the real endpoint as:

`GET /api/v1/reservations/stats?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD`

The sample response contract contains:
- `status_counts`: all seven uppercase reservation states, always present (including zero counts).
- `seatings_by_table`: `table_id`, `date`, `seatings`.
- `demand_by_slot`: ISO weekday (1鈥?), hour, and `count`.
- `total`: must reconcile to the sum of all seven status counts.

M6 accepted all four choices. The date parameters will be mapped internally from the dashboard's `start_date` / `end_date` parameters to M2's `date_from` / `date_to`. The no-show formula remains M6-owned: `NO_SHOW / (NO_SHOW + COMPLETED)`.

**M2 integration:** M2 pushed `feature/reservation-stats-aggregate` at `f1c8ce9`. M6 fetched it and cherry-picked the self-contained commit onto `feature/analytics-dashboard` as `1d1c08b` without conflicts. The M2 route and application service are now available locally.

**Table denominator:** the authoritative table count remains unconfirmed. M2's 20-table default is provisional, and the `dining_tables` catalogue is an M8 dependency. Turnover must remain unavailable until the denominator is confirmed.

**OpenAPI:** M1's commit `158f190` is now on `origin/main` and adds the reservation stats route to `docs/api/openapi.json`. The M6 branch has not cherry-picked this documentation-only M1 commit; it can arrive through the normal main integration.

## 3. Verification results

| Check | Result |
|---|---|
| Focused M6 analytics tests (aggregation + API contract + authentication) | **50 passed** |
| M2 reservation repository tests | **120 passed** |
| Full `pytest tests/unit -q` | **538 passed, 1 failed, 2 skipped** |
| Ruff lint | Passed |
| Ruff format check | Passed (6 files already formatted) |
| Python compileall | Passed |
| Frontend production build (`vue-tsc -b && vite build`) | Passed; Vite emitted the existing large-chunk advisory |
| `pip check` | No broken requirements |
| Python environment | Python 3.11.13; pytest 9.2.0; mypy 1.20.2 |

### Full-suite failure requiring M4 test-owner coordination

The sole failure is `tests/unit/test_member4_system_audit.py::test_member4_contract_and_system_regressions`. The audit script logs in as a **waiter** and calls `GET /api/v1/analytics/summary`, expecting HTTP 200. M6's manager/admin-only guard correctly returns HTTP 403. M4 should update its audit fixture to use a manager/admin token or coordinate an explicit policy change; M6 has not weakened the dashboard access boundary.

### Static typing

The mypy run is not clean: it reports 21 errors across imported project modules (including ordering and reservation/data-model code). These include legacy AsyncSession/Session annotation mismatches and model/repository typing issues. No claim of a clean mypy pass is made; the errors need to be triaged with the owning module maintainers rather than silently changed by M6.

## 4. GitHub updates and M8 handoff status

- `origin/main` advanced to `158f190` on 2026-12-02. Its two commits not yet in M6 HEAD are the M2 merge PR (#52, `d08af44`) and M1 OpenAPI archive PR (#53, `158f190`). M6 already has M2's underlying implementation commit `f1c8ce9` cherry-picked locally; the OpenAPI documentation commit remains owned by M1.
- M8 has published separate patch branches dated 2026-12-03: `xueyuanyuan-hit-patch-3` (`bb41862`, DiningTable model), `patch-4` (`5b82fb9`, config compatibility), `patch-5` (`50072f7`, reservation repository methods), and `patch-6` (`f959e11`, config compatibility).
- These patches are not yet a consolidated M8 delivery branch. `origin/feature/dining-table-schema` currently points to `158f190` (same as main), and no dining-table Alembic migration is present in the inspected patch-6 tree.
- M8 patch review found integration blockers to return to M8 before consuming the code: the model is at `src/data/models/dining_table.py`, while patch-5 imports `src.data.reservation.models.DiningTable`; the current `src/data/models/__init__.py` does not register DiningTable; and the two repository functions in patch-5 are indented at module scope and appear syntactically invalid. The model also adds `is_active`, which should be included in the confirmed table-count rule. M6 has not cherry-picked these unmerged patches.

## 5. Remaining M6 work

1. Independent M6 verification has been extended: focused tests now cover the M5 revenue service adapter, all five response payloads/envelopes, authentication and role boundaries, reversed date ranges, and ranges exceeding 366 days.
2. Convert `seatings_by_table` into daily turnover only after M8 supplies a consolidated, importable model plus migration and confirms active-table / historical-count rules.
3. After M8 delivery, join M2 `table_id` to M8 `DiningTable.id`, then complete turnover and zone analytics within M6.
4. Coordinate the existing M4 system-audit failure with M4: its waiter identity receives the expected 403 from the manager-only analytics route.
5. Verify with seeded data, capture a populated dashboard screenshot, and finalize the PR report before committing/pushing. A local `.env` file has now been created from `.env.example` and is correctly Git-ignored. The configured connection targets `localhost:3306/restaurant`, but no MySQL Windows service, `mysqld` executable, or listener on port 3306 was detected on this PC. Live-data verification therefore requires MySQL installation/startup, database creation, and the project seed dataset.

## 6. Git and delivery state

- Current branch: `feature/analytics-dashboard`; local HEAD is `1d1c08b`, ahead of `origin/feature/analytics-dashboard` by 19 commits.
- M2 aggregate endpoint commit `f1c8ce9` was cherry-picked as `1d1c08b`; no branch switch or main merge was performed.
- M6 working-tree changes remain uncommitted.
- Recovery branch: `backup/m6-before-main-sync-20261202`.
- The M6 WIP stash and earlier safety stashes remain available.
- No commit or push has been made.
