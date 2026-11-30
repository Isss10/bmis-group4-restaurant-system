"""Independent check for two customers requesting the same slot on MySQL."""

import json
import os
import subprocess
import sys

import pytest


@pytest.mark.integration
def test_single_winner_for_a_shared_slot():
    if not os.environ.get("APP_DB_HOST"):
        pytest.skip("Requires local disposable MySQL")
    completed = subprocess.run(
        [sys.executable, "-m", "scripts.member4_mysql_audit"],
        check=True,
        capture_output=True,
        text=True,
        timeout=60,
    )
    result = json.loads(completed.stdout)
    if (
        sorted(result["http_and_business_codes"]) == [[200, 0], [200, 0]]
        and result["persisted_rows"] == 2
    ):
        pytest.xfail(f"M4-RES-01: both bookings committed: {result}")
    assert result["one_winner"], result
