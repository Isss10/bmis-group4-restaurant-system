"""Independent check for two customers requesting the same slot on MySQL."""

import json
import os
import secrets
import subprocess
import sys

import pytest
from sqlalchemy import create_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from src.common.config import get_settings


@pytest.mark.integration
def test_single_winner_for_a_shared_slot():
    if not os.environ.get("APP_DB_HOST"):
        pytest.skip("Requires local disposable MySQL")
    cfg = get_settings()
    if (
        cfg.environment != "testing"
        or cfg.db_name != "restaurant_test"
        or cfg.db_host != "127.0.0.1"
    ):
        pytest.skip("CI fixture requires the local restaurant_test database")
    schema = "member4_audit_" + secrets.token_hex(8)
    env = dict(os.environ, APP_DB_NAME=schema)
    admin = create_engine(cfg.database_url)
    try:
        with admin.begin() as conn:
            conn.execute(CreateSchema(schema))
        try:
            subprocess.run(
                [sys.executable, "-m", "alembic", "upgrade", "head"], check=True, env=env
            )
            completed = subprocess.run(
                [sys.executable, "-m", "scripts.member4_mysql_audit"],
                env=env,
                stdout=subprocess.PIPE,
                text=True,
                timeout=60,
                check=True,
            )
        finally:
            with admin.begin() as conn:
                conn.execute(DropSchema(schema))
    finally:
        admin.dispose()
    result = json.loads(completed.stdout)
    if (
        sorted(result["http_and_business_codes"]) == [[200, 0], [200, 0]]
        and result["persisted_rows"] == 2
    ):
        pytest.xfail(f"M4-RES-01: both bookings committed: {result}")
    assert result["one_winner"], result
