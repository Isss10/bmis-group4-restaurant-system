"""Regression guards for the two A09 audit gaps closed in this revision.

Before this file existed, two back-office mutations wrote no audit row:

* ``OrderingService.set_order_status`` — reachable at
  ``PATCH /api/v1/staff/orders/{id}`` by any staff token, and the loyalty points
  it awarded *were* audited while the status change that triggered them was not.
* review moderation — not mounted at all, and its actor was a hardcoded
  ``staff_id = 1``.

Asserting "the row exists" is not enough on its own: such a test would pass just
as happily against an implementation that writes the audit row but never commits
it with the change. So the assertions below pin the specific fields — action
name, actor, and the before/after status pair — because those are what an
auditor actually reads.

SQLite in memory, the same approach as ``test_audit.py``. ``orders`` is created
with explicit DDL because its ``reservation_id`` column carries no type (it is a
forward reference resolved by the real migration), and SQLAlchemy refuses to
emit DDL for an untyped column.
"""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session, sessionmaker

from src.common.audit import (
    ACTION_ORDER_STATUS_CHANGED,
    ACTION_REVIEW_MODERATED,
    AuditLog,
)

_ORDERS_DDL = text(
    """
    CREATE TABLE orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        reservation_id INTEGER,
        user_id VARCHAR(64),
        customer_name VARCHAR(100),
        total_price NUMERIC(10, 2),
        status VARCHAR(20),
        created_at DATETIME
    )
    """
)


@pytest.fixture
def memory_session() -> Generator[Session, None, None]:
    engine = create_engine("sqlite:///:memory:")
    AuditLog.__table__.create(engine)
    with engine.begin() as connection:
        connection.execute(_ORDERS_DDL)
    factory = sessionmaker(bind=engine, class_=Session, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _audit_rows(session: Session, action: str) -> list[AuditLog]:
    session.flush()
    return list(session.scalars(select(AuditLog).where(AuditLog.action == action)).all())


def _make_order(session: Session) -> Any:
    """A PENDING order, built with the real model so the service sees real rows.

    ``created_at`` is supplied explicitly: the column's server-side default calls
    ``datetime.utcnow()``, which Python 3.14 raises as a ``DeprecationWarning``
    and this project's pytest config turns warnings into errors.
    """
    from datetime import UTC, datetime
    from decimal import Decimal

    from src.data.models.order import Order

    order = Order(
        customer_name="probe",
        total_price=Decimal("10.00"),
        status="PENDING",
        created_at=datetime.now(UTC).replace(tzinfo=None),
    )
    session.add(order)
    session.commit()
    return order


class TestOrderStatusAudit:
    """Gap 1: order status changes must leave a trail."""

    def test_status_change_writes_one_audit_row_with_actor_and_transition(
        self, memory_session: Session
    ) -> None:
        from src.application.ordering.models import OrderStatus
        from src.application.ordering.ordering_service import OrderingService

        order = _make_order(memory_session)
        service = OrderingService(memory_session)  # type: ignore[arg-type]

        result = service.set_order_status(
            int(order.id),
            OrderStatus.ACCEPTED,
            actor_id="42",
            actor_role="waiter",
            request_id="req-abc",
        )

        assert result is not None
        assert result["status"] == OrderStatus.ACCEPTED.value

        rows = _audit_rows(memory_session, ACTION_ORDER_STATUS_CHANGED)
        assert len(rows) == 1, "exactly one audit row per transition"
        row = rows[0]
        assert row.entity_type == "Order"
        assert row.entity_id == str(order.id)
        assert row.actor_id == "42"
        assert row.actor_role == "waiter"
        assert row.request_id == "req-abc"
        # The before/after pair is the whole point of the row: without it an
        # auditor knows *that* something changed, not what.
        assert row.before == {"status": "PENDING"}
        assert row.after == {"status": OrderStatus.ACCEPTED.value}

    def test_illegal_transition_writes_no_audit_row(self, memory_session: Session) -> None:
        """A rejected mutation must not appear in the trail.

        The audit call sits after the state-machine check on purpose: recording
        a change that was refused would be worse than recording nothing.
        """
        from src.application.ordering.models import OrderStatus
        from src.application.ordering.ordering_service import OrderingService
        from src.common.errors import ApiError

        order = _make_order(memory_session)
        service = OrderingService(memory_session)  # type: ignore[arg-type]

        with pytest.raises(ApiError):
            service.set_order_status(
                int(order.id),
                OrderStatus.COMPLETED,  # PENDING -> COMPLETED is not allowed
                actor_id="42",
                actor_role="waiter",
                request_id=None,
            )

        assert _audit_rows(memory_session, ACTION_ORDER_STATUS_CHANGED) == []


class TestReviewModerationAudit:
    """Gap 2: moderation must be authenticated *and* audited."""

    def test_moderation_writes_an_audit_row_with_the_moderator_as_actor(self) -> None:
        from src.application.review.service import update_moderation_status
        from src.data.schema.review import Review, ReviewModeration

        engine = create_engine("sqlite:///:memory:")
        AuditLog.__table__.create(engine)
        ReviewModeration.__table__.create(engine)
        # Since the M4 regression merge, approving a review also refreshes the
        # dish's Bayesian rating, and that path reads ``reviews``. The table is
        # created empty: no matching row means the refresh is skipped, which is
        # fine here — the rating maths has its own tests, and this one is about
        # the audit row.
        Review.__table__.create(engine)
        factory = sessionmaker(bind=engine, class_=Session, expire_on_commit=False)
        session = factory()
        try:
            session.add(ReviewModeration(review_id=7, status="pending"))
            session.commit()

            updated = update_moderation_status(
                session,
                7,
                "approved",
                99,
                "looks fine",
                actor_role="manager",
                request_id="req-mod",
            )

            assert updated is not None
            rows = list(
                session.scalars(select(AuditLog).where(AuditLog.action == ACTION_REVIEW_MODERATED))
            )
            assert len(rows) == 1
            row = rows[0]
            assert row.entity_type == "ReviewModeration"
            assert row.entity_id == "7"
            assert row.actor_id == "99"
            assert row.actor_role == "manager"
            assert row.request_id == "req-mod"
            assert row.before == {"status": "pending", "reason": None}
            assert row.after == {"status": "approved", "reason": "looks fine"}
        finally:
            session.close()
            engine.dispose()

    def test_missing_review_writes_no_audit_row(self) -> None:
        from src.application.review.service import update_moderation_status
        from src.data.schema.review import ReviewModeration

        engine = create_engine("sqlite:///:memory:")
        AuditLog.__table__.create(engine)
        ReviewModeration.__table__.create(engine)
        factory = sessionmaker(bind=engine, class_=Session, expire_on_commit=False)
        session = factory()
        try:
            assert update_moderation_status(session, 404, "approved", 99) is None
            assert _audit_rows(session, ACTION_REVIEW_MODERATED) == []
        finally:
            session.close()
            engine.dispose()


class TestModerationIsGuarded:
    """The queue used to be unauthenticated *and* unreachable; now neither."""

    def test_moderation_paths_are_in_the_openapi_document(self, settings: Any) -> None:
        from src.presentation.api.main import create_app

        paths = create_app(settings).openapi()["paths"]
        assert "/api/v1/reviews/moderation" in paths
        assert "/api/v1/reviews/moderation/{review_id}" in paths

    def test_moderation_is_not_a_seventh_top_level_module(self) -> None:
        """The module router table is a frozen contract; moderation nests instead."""
        from src.presentation.api.main import _MODULE_ROUTERS

        assert "admin_review" not in _MODULE_ROUTERS
        assert len(_MODULE_ROUTERS) == 6

    @pytest.mark.parametrize(
        ("method", "path"),
        [
            ("get", "/api/v1/reviews/moderation"),
            ("patch", "/api/v1/reviews/moderation/{review_id}"),
        ],
    )
    def test_moderation_operations_require_authentication(
        self, settings: Any, method: str, path: str
    ) -> None:
        """A moderation queue reachable without a token is the A01 defect again."""
        from src.presentation.api.main import create_app

        operation = create_app(settings).openapi()["paths"][path][method]
        assert "security" in operation

    def test_no_admin_review_router_file_remains(self) -> None:
        """The unauthenticated module was removed, not merely left unmounted."""
        from pathlib import Path

        routers = Path("src/presentation/api/routers")
        assert not (routers / "admin_review.py").exists()
