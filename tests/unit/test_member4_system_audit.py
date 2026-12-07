"""Guard working handoff contracts without blocking fixes for documented open defects."""

import json
import subprocess
import sys
from pathlib import Path


def test_member4_contract_and_system_regressions():
    root = Path(__file__).resolve().parents[2]
    baseline = json.loads((root / "docs/testing/member4/api-results.json").read_text())["checks"]
    completed = subprocess.run(
        [sys.executable, "-m", "scripts.member4_system_audit"],
        cwd=root,
        stdout=subprocess.PIPE,
        check=True,
        text=True,
        timeout=120,
    )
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
