"""Verify the demonstration history and its actual analytics readers on MySQL."""

import secrets
from datetime import date, timedelta

import pytest
from scripts.seed import seed_demo
from sqlalchemy import text
from tests.member4_mysql import isolated_schema

from src.application.analytics.service import (
    get_demand_heatmap,
    get_revenue,
    get_summary,
    get_table_turnover,
)
from src.application.membership.service import MembershipService
from src.common.config import get_settings
from src.data.database import get_session_factory
from src.data.repository.membership import MembershipRepository

pytestmark = pytest.mark.integration


def test_demo_history_is_atomic_repeatable_and_populates_all_charts():
    end = date(2026, 1, 7)
    start = end - timedelta(days=29)
    with isolated_schema(), get_session_factory()() as db:
        with pytest.raises(ValueError, match="Bootstrap"):
            seed_demo(db, end)
        MembershipService(MembershipRepository(db), get_settings()).bootstrap_admin(
            "demo@example.com", secrets.token_urlsafe(24), "Demo Admin"
        )
        db.execute(
            text("INSERT INTO dining_tables (table_no,seats,status) VALUES ('D01',2,'inactive')")
        )
        with pytest.raises(ValueError, match="already in use"):
            seed_demo(db, end)
        db.rollback()
        seed_demo(db, end)
        db.rollback()
        assert db.scalar(text("SELECT COUNT(*) FROM users")) == 1
        assert db.scalar(text("SELECT COUNT(*) FROM orders")) == 0
        assert db.scalar(text("SELECT COUNT(*) FROM reviews")) == 0
        assert db.scalar(text("SELECT COUNT(*) FROM audit_logs WHERE action='demo.seed'")) == 0

        assert seed_demo(db, end) == {
            "tables": 20,
            "dishes": 50,
            "customers": 100,
            "reservations": 500,
            "orders": 500,
            "reviews": 200,
        }
        db.commit()
        assert not seed_demo(db, end + timedelta(days=1))
        assert db.scalar(text("SELECT COUNT(*) FROM audit_logs WHERE action='demo.seed'")) == 1
        assert db.scalar(text("SELECT COUNT(*) FROM users WHERE role='customer'")) == 100
        assert db.scalar(text("SELECT COUNT(*) FROM dishes")) == 50
        assert (
            db.scalar(
                text("SELECT COUNT(*) FROM dining_tables WHERE status IN ('available','occupied')")
            )
            == 20
        )
        assert db.scalar(text("SELECT COUNT(*) FROM reservations WHERE status='SEATED'")) == 1
        assert db.scalar(text("SELECT COUNT(DISTINCT slot_date) FROM reservations")) == 90
        valid_sales = text(
            "SELECT COUNT(*) FROM orders o "
            "JOIN reservations r ON r.id=o.reservation_id AND r.user_id=o.user_id "
            "JOIN dining_tables t ON t.id=r.table_id AND t.seats>=r.party_size "
            "JOIN order_items i ON i.order_id=o.id "
            "WHERE o.total_price=i.price*i.quantity AND o.status='COMPLETED' "
            "AND r.status='COMPLETED'"
        )
        assert db.scalar(valid_sales) == 500
        verified_reviews = text(
            "SELECT COUNT(*) FROM reviews v JOIN orders o ON v.order_id=o.id "
            "JOIN order_items i ON i.order_id=o.id AND i.dish_id=v.dish_id "
            "JOIN review_moderation m ON m.review_id=v.id AND m.status='approved' "
            "WHERE v.customer_id=o.user_id"
        )
        assert db.scalar(verified_reviews) == 200
        assert db.scalar(text("SELECT SUM(review_count) FROM dish_rating_stats")) == 200

        summary = get_summary(db, start, end)
        revenue = get_revenue(db, start, end)
        turnover = get_table_turnover(db, start, end)
        cells = get_demand_heatmap(db, start, end)
        assert len(revenue) == len(turnover) == 30
        assert all(row["revenue"] > 0 for row in revenue)
        assert all(row["turnover"] == row["seatings"] / 20 > 0 for row in turnover)
        assert summary["total_orders"] == sum(row["order_count"] for row in revenue)
        assert sum(cell["demand"] for cell in cells) == summary["total_reservations"] > 0
        assert 0 < summary["noshow_rate"] < 1
