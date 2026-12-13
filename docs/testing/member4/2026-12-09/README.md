# M4 • Formal regression snapshot • 9 December 2026

Main 656fa6caeb542e2350d2f31d4d2672e64326dda1 (includes #64 and #66). The test-only branches #69 and #70 are separate. Use the main figures for Chapter 12 until the release SHA changes.

- Independent Python 3.12 run on main: 559 passed, 2 skipped (test_review_submission.py requires MySQL), 0 failed. Combined unit coverage 90.15% against the 80% gate, 2907/3150 lines and 416/536 branch exits. Same totals as [main CI](https://github.com/Isss10/bmis-group4-restaurant-system/actions/runs/47960892111).
- Chrome production UI saved the booked order. A failed menu request exposed zero sample dishes and retry recovered. Separate HTTP coupon and points calls returned 22.50 and 7 after retry. Standalone membership UI: 12 passed, build passed.
- System audit: 14/16 business checks. Anonymous 401, customer and waiter 403, manager and admin 200. One 50-unit sale gave 5 points. Replaying the membership event preserved one order, 50 revenue and 5 points. Historical contract: 37/43 paths matched. See the JSON for individual differences. These are not six confirmed defects.
- Open review findings: ranking lacks timestamp and pending ratings influence ranking. Additional negative case: a completed order containing dish 1 accepted a review of unpurchased dish 2 (201, code 0). Run review_probe.py from the project root. A nonzero exit reproduces the acceptance defect. This probe is separate from the 16 checks.
- [M7 CI #226](https://github.com/Isss10/bmis-group4-restaurant-system/actions/runs/48059247003), 4832b85: 562 passed, 2 skipped, 90.31%. Integration 12 passed, 6 deselected including five races and an ordering placeholder. M4 reran all three M7 locking tests independently and they passed.
- #70 selects those five races in isolated migrated schemas, replaces the placeholder with a three-item order readback and adds a real MySQL stale-write test. Use the latest integration job on [#70](https://github.com/Isss10/bmis-group4-restaurant-system/pull/70/checks) for its results. The three smoke markers remain in #69. Never add counts across runs.
- [First candidate run](https://github.com/Isss10/bmis-group4-restaurant-system/actions/runs/48241937489) detected a Python float vs Decimal comparison. The revised test checks the exact decimal text value without tolerance. M5/M8 should reconcile the original Float migration with Numeric(10,2) models.
- Non-blocking Alembic 255 on #226 and #227: M8 should compare the reservations.user_id index and SHOW CREATE TABLE user_coupons. The model uses now() and migration 0005 uses CURRENT_TIMESTAMP. Default spelling alone does not prove behavioral drift.

Reproduce with python -m pytest tests/unit --cov=src --cov-report=xml --junitxml=tests.xml, python -m scripts.member4_system_audit and python -m scripts.member4_browser_audit after building frontend/dist. Use only disposable local MySQL 8 under the CI configuration. A successful CI job does not close the open review findings.

