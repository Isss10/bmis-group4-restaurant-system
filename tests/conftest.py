# ruff: noqa: E402
from __future__ import annotations

import os
import secrets
from collections.abc import Generator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql.functions import now


@compiles(now, "sqlite")
def compile_now_sqlite(element, compiler, **kw):
    return "CURRENT_TIMESTAMP"


import sqlite3

from sqlalchemy import event
from sqlalchemy.engine import Engine


def _sqlite_concat(*args):
    return "".join(str(arg) for arg in args)


@event.listens_for(Engine, "connect")
def sqlite_concat_hack(dbapi_connection, connection_record):
    if isinstance(dbapi_connection, sqlite3.Connection):
        dbapi_connection.create_function("CONCAT", -1, _sqlite_concat, deterministic=True)


os.environ.setdefault("APP_ENVIRONMENT", "testing")
os.environ.setdefault("APP_JWT_SECRET_KEY", secrets.token_urlsafe(48))
os.environ.setdefault("APP_DB_NAME", "restaurant_test")
os.environ.setdefault("APP_CORS_ORIGINS", "http://localhost:5173")

from src.common.config import Settings, get_settings
from src.presentation.api.main import create_app


@pytest.fixture(autouse=True)
def _reset_settings_cache() -> Generator[None, None, None]:
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def settings() -> Settings:
    return get_settings()


@pytest.fixture
def app(settings: Settings) -> Any:
    return create_app(settings)


@pytest.fixture
def client(app: Any) -> Generator[TestClient, None, None]:
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
