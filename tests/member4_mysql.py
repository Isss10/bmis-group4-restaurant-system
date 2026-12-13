"""A fresh migrated schema per acceptance suite on local MySQL 8."""

import os
import secrets
import subprocess
import sys
from contextlib import contextmanager

import pytest
from sqlalchemy import create_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from src.common.config import get_settings
from src.data.database import reset_engine


@contextmanager
def isolated_schema():
    cfg = get_settings()
    if not os.getenv("APP_DB_HOST"):
        pytest.skip("Requires disposable local MySQL")
    if (cfg.environment, cfg.db_host, cfg.db_name) != ("testing", "127.0.0.1", "restaurant_test"):
        pytest.skip("Requires local testing/restaurant_test")
    name = "member4_audit_" + secrets.token_hex(8)
    admin = create_engine(cfg.database_url)
    try:
        with admin.begin() as conn:
            conn.execute(CreateSchema(name))
        try:
            with pytest.MonkeyPatch.context() as patch:
                patch.setenv("APP_DB_NAME", name)
                reset_engine()
                get_settings.cache_clear()
                try:
                    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
                    assert get_settings().db_name == name
                    yield
                finally:
                    reset_engine()
                    get_settings.cache_clear()
        finally:
            with admin.begin() as conn:
                conn.execute(DropSchema(name))
    finally:
        admin.dispose()
