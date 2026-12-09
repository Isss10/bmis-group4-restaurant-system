"""Automated concurrent-booking test (Objective d, §5.4).

N workers book the SAME table + slot at the same instant.
Invariant: exactly one succeeds, the other N-1 receive conflict code 20001,
and the database holds exactly ONE reservation row afterwards.

Skips itself when no real MySQL is configured (APP_DB_HOST).

The ``concurrency`` marker is what makes the CI job's
``-m "integration or concurrency"`` selection actually collect this file.
Without it pytest deselects all of it, the integration job reports "no tests
collected", and Objective (d) is proven by nothing. Keep the marker.

Books through the real endpoint (``POST /api/v1/reservations/book``) with a
CUSTOMER token, so the assertion covers the whole stack: router → service →
repository → MySQL unique index on ``active_slot_key``.

Scale (NFR-01)
--------------
NFR-01 asks for **N ≥ 50** simultaneous requests for one table and slot, with
exactly one success and the rest receiving code ``20001``, **repeatable ten times**.
``N_WORKERS`` and ``REPEATS`` below are those numbers. They were previously
10 and 5, which demonstrated the behaviour but did not meet the stated scale;
a passing test at the wrong size is not evidence for the requirement.

Assertion grain (§4.2, manual §5.4)
-----------------------------------
The frozen contract expresses outcomes as envelope **codes**, not transport
statuses: ``code: 0`` for success and ``20001`` for a slot conflict. Asserting
on HTTP status alone cannot distinguish "lost the race" from "sent a malformed
request that happened to 4xx", so this test parses ``body["code"]`` and also
asserts that no request was rejected for any *other* reason. A 422 in the
failure list fails the test rather than being counted as a conflict.

Evidence (manual §8.2)
----------------------
§8.2 requires the test report to carry a timestamp, the successful request id
and the failure distribution. ``_summarise_run`` prints exactly that per repeat,
and the assertion messages carry it on failure, so the numbers quoted in the
technical report can be traced back to a CI log line.
"""

from __future__ import annotations

import threading
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from tests.member4_mysql import isolated_schema

from src.common.errors import CONCURRENCY_EVIDENCE_CODES, ErrorCode
from src.common.security import Role, create_access_token

pytestmark = pytest.mark.concurrency


@pytest.fixture(scope="module", autouse=True)
def enlarged_pool():
    """Size the connection pool for the race, not for a single request.

    The default pool is ``pool_size=10`` plus ``max_overflow=20`` — 30 slots for
    50 simultaneous requests — so a third of the workers would spend the race
    waiting on ``pool_timeout``. Waiting is not a failure, but it makes the run
    slower and, worse, could let a request reach the database *after* the winner
    has committed, which turns a genuine race into a serial replay and weakens
    what the test demonstrates. Raising the pool keeps all N requests in flight
    at once, which is what NFR-01 describes.

    Set before ``mysql_schema`` builds anything, and cleared afterwards so other
    suites in the same session see the configured values.
    """
    from src.common.config import get_settings

    patch = pytest.MonkeyPatch()
    patch.setenv("APP_DB_POOL_SIZE", str(N_WORKERS))
    patch.setenv("APP_DB_MAX_OVERFLOW", str(N_WORKERS))
    get_settings.cache_clear()
    try:
        yield
    finally:
        patch.undo()
        get_settings.cache_clear()


@pytest.fixture(scope="module", autouse=True)
def mysql_schema(enlarged_pool):
    with isolated_schema():
        yield


# ---- Tunables -------------------------------------------------------------
# NFR-01: N >= 50 simultaneous requests, repeated 10x with identical results.
N_WORKERS = 50  # how many customers race for the same slot
REPEATS = 10  # re-run the whole race R times: a flaky race still fails
TABLE_ID = 1
SLOT_START = "19:00:00"

#: Codes a losing request is allowed to carry. 20001 is the §5.3 unique index
#: firing; 20004 is the §5.2 optimistic-lock check. Both are correct outcomes of
#: a race and both are named in ``CONCURRENCY_EVIDENCE_CODES``. Anything else —
#: notably 10001 (validation) — means the test itself is broken, not that the
#: guarantee held, so it fails the run.
LOSER_CODES: frozenset[int] = frozenset(int(code) for code in CONCURRENCY_EVIDENCE_CODES)


def _one_booking(
    app,
    worker_id: int,
    slot_date: str,
    results: list[dict[str, Any]],
    lock: threading.Lock,
) -> None:
    """One worker POSTs a booking; record status, envelope code and id."""
    client = TestClient(app)
    payload = {
        "table_id": TABLE_ID,
        "slot_date": slot_date,
        "slot_start": SLOT_START,
        "party_size": 2,
    }
    token = create_access_token(user_id=f"concurrency-{worker_id}", role=Role.CUSTOMER)
    headers = {"Authorization": f"Bearer {token.access_token}"}
    started = datetime.now(UTC)
    resp = client.post("/api/v1/reservations/book", json=payload, headers=headers)
    try:
        body = resp.json()
    except ValueError:  # non-JSON body: keep it visible instead of crashing
        body = {"code": None, "message": resp.text[:200]}
    record = {
        "worker": worker_id,
        "http": resp.status_code,
        "code": body.get("code"),
        "message": body.get("message"),
        "reservation_id": (body.get("data") or {}).get("id"),
        "request_id": body.get("request_id"),
        "started": started.isoformat(),
    }
    with lock:
        results.append(record)


def _build_app():
    from src.presentation.api.main import create_app

    app = create_app()
    # Isolate booking concurrency from persisted-login/session-revocation checks.
    # JWT signature verification and CUSTOMER role authorization remain active.
    app.state.auth_validator = None
    return app


@pytest.fixture(scope="module")
def concurrency_app():
    """Build routes once before worker threads issue concurrent requests."""
    app = _build_app()
    app.openapi()  # Warm FastAPI/Pydantic route metadata outside the race.
    return app


def _summarise_run(run_index: int, slot_date: str, results: list[dict[str, Any]]) -> str:
    """One line of §8.2 evidence: timestamp, winning id, failure distribution."""
    wins = [r for r in results if r["code"] == int(ErrorCode.OK)]
    losers = [r for r in results if r["code"] != int(ErrorCode.OK)]
    distribution = Counter(r["code"] for r in losers)
    winner_ids = [str(r["reservation_id"]) for r in wins]
    return (
        f"[concurrency] run={run_index} slot_date={slot_date} "
        f"started={min((r['started'] for r in results), default='n/a')} "
        f"requests={len(results)} wins={len(wins)} "
        f"winner_reservation_ids={','.join(winner_ids) or 'none'} "
        f"loser_codes={dict(sorted(distribution.items(), key=lambda kv: str(kv[0])))}"
    )


def _record_evidence(summary: str) -> None:
    """Append one evidence line to ``reports/concurrency-evidence.txt``.

    CI already uploads ``reports/`` in the integration job, so the file lands as
    a downloadable artifact next to the JUnit XML. Outside CI the directory may
    not exist; that is not a test failure, so it is created on demand and any
    write problem is reported as a warning rather than masking the assertions
    that follow.
    """
    from pathlib import Path

    target = Path("reports") / "concurrency-evidence.txt"
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as handle:
            handle.write(summary + "\n")
    except OSError:  # pragma: no cover - disk/permission problems are not the point
        print(f"[concurrency] could not write {target}; the log line stands as evidence")


@pytest.mark.parametrize("run_index", range(REPEATS))
def test_exactly_one_booking_wins(run_index: int, concurrency_app) -> None:
    results: list[dict[str, Any]] = []
    lock = threading.Lock()

    slot_date = (datetime.now(UTC).date() + timedelta(days=2 + run_index)).isoformat()

    with ThreadPoolExecutor(max_workers=N_WORKERS) as pool:
        futures = [
            pool.submit(_one_booking, concurrency_app, i, slot_date, results, lock)
            for i in range(N_WORKERS)
        ]
        for fut in as_completed(futures):
            fut.result()

    summary = _summarise_run(run_index, slot_date, results)

    wins = [r for r in results if r["code"] == int(ErrorCode.OK)]
    losers = [r for r in results if r["code"] != int(ErrorCode.OK)]

    assert len(results) == N_WORKERS, f"{summary}: expected {N_WORKERS} responses"
    assert len(wins) == 1, f"{summary}: expected exactly 1 success (code 0), got {len(wins)}"

    # Every loser must carry one of the two concurrency codes. A 10001/422 here
    # means the request shape is wrong, which would make the run meaningless.
    unexpected = [r for r in losers if r["code"] not in LOSER_CODES]
    assert not unexpected, f"{summary}: losers outside {sorted(LOSER_CODES)}: {unexpected[:3]}"
    assert len(losers) == N_WORKERS - 1, f"{summary}: expected {N_WORKERS - 1} losers"

    # §5.4: the guarantee is the slot conflict code specifically.
    conflicts = [r for r in losers if r["code"] == int(ErrorCode.SLOT_ALREADY_BOOKED)]
    assert len(conflicts) == N_WORKERS - 1, (
        f"{summary}: expected all {N_WORKERS - 1} losers to carry "
        f"{int(ErrorCode.SLOT_ALREADY_BOOKED)}, got {len(conflicts)}"
    )

    # §8.2 evidence line — printed so the CI log itself is the report source,
    # and appended to a file the CI job uploads as an artifact. The log proves
    # the run happened; the file is what a reviewer can grep without scrolling.
    print(summary)
    _record_evidence(summary)

    # Prove the invariant on the DATABASE, not just on the responses.
    _assert_one_row_in_db(slot_date)


def _assert_one_row_in_db(slot_date: str) -> None:
    """Verify the database contains exactly one row for this table and slot."""
    from sqlalchemy import text

    from src.data.database import session_scope

    with session_scope() as session:
        count = session.execute(
            text(
                "SELECT COUNT(*) FROM reservations "
                "WHERE table_id = :t AND slot_date = :d AND slot_start = :s"
            ),
            {"t": TABLE_ID, "d": slot_date, "s": SLOT_START},
        ).scalar_one()
    assert count == 1, f"database rows for this slot = {count}, expected 1"
