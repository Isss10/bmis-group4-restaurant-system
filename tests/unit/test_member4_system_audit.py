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
    assert current["analytics reflects completed sale"], "Expected one more order and 50 in revenue"
    assert set(baseline) <= set(current), "An existing contract or business probe was removed"
    regressions = [
        name for name, passed in current.items() if not passed and baseline.get(name, True)
    ]
    assert not regressions, regressions
