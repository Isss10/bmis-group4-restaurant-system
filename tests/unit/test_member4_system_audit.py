"""Guard working handoff contracts without blocking fixes for documented open defects."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from scripts.member4_review_checks import pending_score_excluded, ranking_rows


def test_member4_contract_and_system_regressions():
    root = Path(__file__).resolve().parents[2]
    baseline = json.loads((root / "docs/testing/member4/api-results.json").read_text())["checks"]
    completed = subprocess.run(
        [sys.executable, "-m", "scripts.member4_system_audit"],
        cwd=root,
        capture_output=True,
        check=False,
        text=True,
        timeout=120,
    )
    diagnostic = f"Audit exited with {completed.returncode}:\n{completed.stderr[-4000:]}"
    assert completed.returncode == 0, diagnostic
    current = json.loads(completed.stdout)["checks"]
    assert set(baseline) <= set(current), "An existing contract or business probe was removed"
    regressions = [
        name for name, passed in current.items() if not passed and baseline.get(name, True)
    ]
    assert not regressions, regressions

    # Keep December improvements even when a feature branch supplies its own baseline.
    december = json.loads((root / "docs/testing/member4/2026-12-06-api.json").read_text())["checks"]
    lost = [key for key, passed in december.items() if passed and not current.get(key)]
    assert not lost, lost

    required = {
        "unmoderated rating excluded from public ranking",
        "analytics anonymous HTTP 401 code 30001",
        "analytics customer HTTP 403 code 30003",
        "analytics waiter HTTP 403 code 30003",
        "analytics manager HTTP 200 code 0",
        "analytics admin HTTP 200 code 0",
        "analytics reflects completed sale",
        "membership replay preserves sales totals",
    }
    failed = sorted(name for name in required if current.get(name) is not True)
    assert not failed, failed


@pytest.mark.parametrize("nested", [False, True])
def test_ranking_shapes_keep_dish_ids(nested):
    rows = [{"dish_id": 1}]
    data = {"rankings": rows, "timestamp": "2026-12-09T00:00:00Z"} if nested else rows
    assert ranking_rows({"code": 0, "data": data}) == rows


@pytest.mark.parametrize(
    "body",
    [
        {"code": 30003, "data": []},
        {"code": 0, "data": {}},
        {"code": 0, "data": {"rankings": "bad"}},
        {"code": 0, "data": [{"dish_id": "1"}]},
    ],
)
def test_invalid_ranking_cannot_pass_as_empty(body):
    with pytest.raises(ValueError):
        ranking_rows(body)


def test_pending_dish_can_only_have_neutral_statistics():
    neutral = {"dish_id": 1, "review_count": 0, "bayesian_score": 3.0, "global_mean": 3.0}
    assert pending_score_excluded([])
    assert pending_score_excluded([neutral])
    for key in ("review_count", "bayesian_score", "global_mean"):
        assert not pending_score_excluded([{**neutral, key: 5}])
    assert not pending_score_excluded([{"dish_id": 1}])
