"""Member10 checks the order-to-points handoff through authenticated HTTP routes."""

from __future__ import annotations

import secrets
from argparse import Namespace
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

import src.data.database as database
from src.common.audit import ACTION_POINTS_EARNED, AuditLog
from src.common.config import Settings
from src.common.security import Role, hash_password
from src.data.models import Dish
from src.data.schema.loyalty import LoyaltyOrderEvent
from src.data.schema.membership import User
from src.presentation.api.main import create_app

_ROOT = Path(__file__).resolve().parents[2]
_WAITER_EMAIL = "loyalty-waiter@example.com"


@pytest.fixture
def loyalty_checkout(
    settings: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[TestClient, sessionmaker[Session], str, int]]:
    url = f"sqlite:///{(tmp_path / 'loyalty.sqlite3').as_posix()}"
    config = Config(str(_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(_ROOT / "src/data/migration"))
    config.cmd_opts = Namespace(x=[f"url={url}"])  # type: ignore[assignment]
    command.upgrade(config, "head")
    engine = create_engine(url)
    factory = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
    monkeypatch.setattr(database, "_engine", engine)
    monkeypatch.setattr(database, "_session_factory", factory)
    password = secrets.token_urlsafe(24)

    try:
        with factory.begin() as session:
            dish = Dish(name="Soup", category="starter", price=12.99)
            session.add(dish)
            session.add(
                User(
                    email_normalized=_WAITER_EMAIL,
                    display_name="Waiter",
                    password_hash=hash_password(password),
                    role=Role.WAITER,
                )
            )
            session.flush()
            dish_id = dish.id

        cfg = settings.model_copy(update={"rate_limit_enabled": False})
        with TestClient(create_app(cfg), base_url="https://testserver") as client:
            yield client, factory, password, dish_id
    finally:
        engine.dispose()


def _data(response: Response, status: int = 200) -> dict[str, Any]:
    assert response.status_code == status, response.text
    body = response.json()
    assert body["code"] == 0
    return body["data"]


def _login(
    client: TestClient, email: str, password: str, *, register_as: str | None = None
) -> tuple[int, dict[str, str]]:
    credentials = {"email": email, "password": password}
    if register_as is not None:
        _data(
            client.post("/api/v1/auth/register", json={**credentials, "display_name": register_as}),
            201,
        )
    login = _data(client.post("/api/v1/auth/login", json=credentials))
    return login["user"]["id"], {"Authorization": f"Bearer {login['access_token']}"}


def test_staff_completion_awards_points_once_to_signed_in_booked_order_owner(
    loyalty_checkout: tuple[TestClient, sessionmaker[Session], str, int],
) -> None:
    client, factory, password, dish_id = loyalty_checkout
    owner_id, owner = _login(client, "loyalty-owner@example.com", password, register_as="Owner")
    other_id, other = _login(client, "loyalty-other@example.com", password, register_as="Recipient")
    waiter_id, waiter = _login(client, _WAITER_EMAIL, password)

    reservation = _data(
        client.post(
            "/api/v1/reservations",
            headers=owner,
            json={
                "table_id": 1,
                "slot_date": (datetime.now(UTC).date() + timedelta(days=2)).isoformat(),
                "slot_start": "16:30:00",
                "party_size": 2,
            },
        )
    )
    assert reservation["status"] == "HELD"
    reservation_id = reservation["id"]
    confirmed = _data(client.post(f"/api/v1/reservations/{reservation_id}/confirm", headers=owner))
    assert confirmed["status"] == "CONFIRMED"

    order = _data(
        client.post(
            "/api/v1/orders/",
            headers=owner,
            json={
                "reservation_id": reservation_id,
                "customer_name": "Recipient",
                "items": [{"dish_id": dish_id, "quantity": 2}],
            },
        )
    )
    order_id = str(order["id"])
    assert order["reservation_id"] == reservation_id
    assert Decimal(str(order["total_price"])) == Decimal("25.98")
    staff_order_url = f"/api/v1/staff/orders/{order_id}"
    for state in ("ACCEPTED", "PREPARING", "SERVED"):
        response = client.patch(staff_order_url, headers=waiter, json={"status": state})
        assert _data(response)["status"] == state

    refused = client.patch(staff_order_url, headers=owner, json={"status": "COMPLETED"})
    assert refused.status_code == 403, refused.text
    assert refused.json()["code"] == 30003
    assert _data(client.get("/api/v1/membership/me", headers=owner))["points_balance"] == 0

    completed = client.patch(staff_order_url, headers=waiter, json={"status": "COMPLETED"})
    assert _data(completed)["status"] == "COMPLETED"
    replay = client.patch(staff_order_url, headers=waiter, json={"status": "COMPLETED"})
    assert replay.status_code == 422, replay.text
    assert replay.json()["code"] == 20003

    owner_summary = _data(client.get("/api/v1/membership/me", headers=owner))
    assert (owner_summary["user_id"], owner_summary["points_balance"]) == (str(owner_id), 2)
    assert Decimal(owner_summary["qualifying_spend"]) == Decimal("25.98")
    other_summary = _data(client.get("/api/v1/membership/me", headers=other))
    assert (other_summary["user_id"], other_summary["points_balance"]) == (str(other_id), 0)
    ledger = _data(client.get("/api/v1/membership/points", headers=owner))
    assert ledger["total"] == 1
    entry = ledger["items"][0]
    assert (entry["txn_type"], entry["points"], entry["source_id"]) == ("EARN", 2, order_id)
    assert _data(client.get("/api/v1/membership/points", headers=other))["items"] == []

    with factory() as session:
        event = session.scalars(select(LoyaltyOrderEvent)).one()
        assert (event.order_id, event.user_id, event.points_awarded) == (order_id, str(owner_id), 2)
        earned_audit = select(AuditLog).where(AuditLog.action == ACTION_POINTS_EARNED)
        audit = session.scalars(earned_audit).one()
        assert audit.actor_id == str(waiter_id)
        assert audit.actor_role == "waiter"
        assert audit.entity_id == order_id
        assert audit.request_id == completed.headers["X-Request-ID"]


def test_migrated_tier_thresholds_are_inclusive(
    loyalty_checkout: tuple[TestClient, sessionmaker[Session], str, int],
) -> None:
    client, factory, password, _ = loyalty_checkout
    member_id, member = _login(client, "loyalty-tier@example.com", password, register_as="Member")
    # Commit separate completed-order events so each GET sees cumulative spend.
    checkpoints = (
        ("499.99", "BRONZE", "0.00"),
        ("500.00", "SILVER", "0.02"),
        ("1999.99", "SILVER", "0.02"),
        ("2000.00", "GOLD", "0.05"),
        ("4999.99", "GOLD", "0.05"),
        ("5000.00", "PLATINUM", "0.08"),
    )
    previous_spend = Decimal(0)
    now = datetime.now(UTC)
    for number, (amount, name, discount) in enumerate(checkpoints, start=1):
        spend = Decimal(amount)
        with factory.begin() as session:
            session.add(
                LoyaltyOrderEvent(
                    order_id=f"tier-order-{number}",
                    user_id=str(member_id),
                    paid_amount=spend - previous_spend,
                    occurred_at=now,
                    created_at=now,
                )
            )
        summary = _data(client.get("/api/v1/membership/me", headers=member))
        assert Decimal(summary["qualifying_spend"]) == spend
        assert summary["tier"]["name"] == name
        assert Decimal(summary["tier"]["discount_rate"]) == Decimal(discount)
        previous_spend = spend
