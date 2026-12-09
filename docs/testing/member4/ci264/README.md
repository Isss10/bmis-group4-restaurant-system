# M4 to M7 · Chapter 12 verification · 9 December 2026
[PR 75](https://github.com/Isss10/bmis-group4-restaurant-system/pull/75) · [CI 264, full job logs](https://github.com/Isss10/bmis-group4-restaurant-system/actions/runs/48319979460)
- PR head 1e2e3373475e14b81931f9473f17d0ef4a80cfb1
- CI checkout 43b4286858b8ed22cf7ac71fdc6fc069a2be5c4a (both job checkout logs, temporary merge)
- Merged commit 831109031d906e830dbd8fdf8aeda203675f5219
- Subsequent main 805039a2f6a268208cfca21d6ab9455f10bb7a1f (review probes only)

CI 264 recorded 578 unit passes, two skips, zero failures and 90.31% unit coverage. All 19 integration/concurrency tests passed. Do not attribute these totals to the newer main. Both original GitHub artifact ZIPs were verified against their SHA-256 digests. reports-*.xml are the unmodified JUnit files, coverage-*.xml are the unmodified coverage reports. *.pytest.txt contain the job logs from pytest session start through summary. Full runner logs remain linked above. Check integrity with shasum -a 256 -c SHA256SUMS.

## FR-REV-01 · Open findings
On both snapshots, the authenticated owner could review a pending order. Customer 5 could review a completed order belonging to customer 1. Both should be rejected, but returned HTTP 201 and code 0. A separate completed order reviewed by its owner returned the expected 201. These manual probes are outside the CI counts. See reviews.jsonl (PR head) and main.jsonl (later main) for the database state, verified actor, requests, responses and request IDs.

Run python /path/to/reproduce.py from the clean PR head checkout or reproduce-main.py from the exact main checkout using project test dependencies. These use the audit's temporary SQLite fixtures and real FastAPI authentication. No production data. To retest another SHA, update the explicit revision guard in a copy. Require both negative cases to reject and the control to succeed. Keep #14 open until the team agrees a final SHA and completes regression.
