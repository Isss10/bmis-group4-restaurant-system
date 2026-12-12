"""Exercise the installation command against a migrated disposable database."""

from __future__ import annotations

import secrets
import subprocess
import sys
from argparse import Namespace
from collections.abc import Iterator
from pathlib import Path

import pytest
import scripts.bootstrap_admin as bootstrap
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from src.common.audit import AuditLog
from src.common.config import Settings
from src.common.security import verify_password
from src.data.schema.membership import User
from src.presentation.api.main import create_app

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def accounts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, settings: Settings
) -> Iterator[sessionmaker[Session]]:
    url = f"sqlite:///{(tmp_path / 'bootstrap.sqlite3').as_posix()}"
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "src/data/migration"))
    config.cmd_opts = Namespace(x=[f"url={url}"])  # type: ignore[assignment]
    command.upgrade(config, "head")
    engine = create_engine(url)
    factory = sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(bootstrap, "get_session_factory", lambda _settings: factory)
    monkeypatch.setattr(bootstrap, "get_settings", lambda: settings)
    monkeypatch.setattr(sys, "argv", ["bootstrap_admin.py", "--email", "Admin@Example.com"])
    try:
        yield factory
    finally:
        engine.dispose()


def supply_password(monkeypatch: pytest.MonkeyPatch, *values: str) -> None:
    inputs = iter(values)
    monkeypatch.setattr(bootstrap.getpass, "getpass", lambda _prompt: next(inputs))


def test_command_creates_one_admin_that_can_log_in(
    accounts: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    capsys: pytest.CaptureFixture[str],
) -> None:
    password = secrets.token_urlsafe(24)
    supply_password(monkeypatch, password, password)
    assert bootstrap.main() == 0
    output = capsys.readouterr()
    assert "Administrator created" in output.out
    assert password not in output.out + output.err
    with accounts() as session:
        user = session.scalars(select(User)).one()
        assert (user.email_normalized, user.role, user.is_active) == (
            "admin@example.com",
            "admin",
            True,
        )
        assert verify_password(password, user.password_hash)
        assert session.scalars(select(AuditLog).where(AuditLog.action == "user.bootstrap")).one()
    app = create_app(settings.model_copy(update={"rate_limit_enabled": False}))
    app.state.membership_session_factory = accounts
    with TestClient(app, base_url="https://testserver") as client:
        response = client.post(
            "/api/v1/auth/login", json={"email": "admin@example.com", "password": password}
        )
        assert response.status_code == 200, response.text
        data = response.json()["data"]
        assert data["user"]["role"] == "admin"
        users = client.get(
            "/api/v1/users", headers={"Authorization": f"Bearer {data['access_token']}"}
        )
        assert users.status_code == 200, users.text
    supply_password(monkeypatch, password, password)
    assert bootstrap.main() == 1
    assert "empty user table" in capsys.readouterr().err
    with accounts() as session:
        assert len(session.scalars(select(User)).all()) == 1
        assert len(session.scalars(select(AuditLog)).all()) == 1


@pytest.mark.parametrize("password,confirmation", [("too-short", "too-short"), ("first", "second")])
def test_invalid_password_does_not_create_an_account(
    accounts: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
    password: str,
    confirmation: str,
) -> None:
    supply_password(monkeypatch, password, confirmation)
    assert bootstrap.main() == 1
    with accounts() as session:
        assert session.scalars(select(User)).all() == []
        assert session.scalars(select(AuditLog)).all() == []


def test_cancelled_password_prompt_fails(
    accounts: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    def cancelled(_prompt: str) -> str:
        raise EOFError

    monkeypatch.setattr(bootstrap.getpass, "getpass", cancelled)
    assert bootstrap.main() == 1
    with accounts() as session:
        assert session.scalars(select(User)).all() == []


def test_cli_entrypoint_requires_email_and_explains_usage() -> None:
    # Both invocations use this environment's interpreter and a fixed repository script.
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(ROOT / "scripts/bootstrap_admin.py"), "--help"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "--email" in result.stdout
    missing = subprocess.run(  # noqa: S603
        [sys.executable, str(ROOT / "scripts/bootstrap_admin.py")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert missing.returncode == 2
    assert "--email" in missing.stderr
