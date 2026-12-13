from datetime import date, datetime, time
from decimal import Decimal

import pytest

from src.application.analytics.service import (
    aggregate_demand_heatmap,
    aggregate_no_show_rate,
    aggregate_reservations_by_zone,
    aggregate_revenue_orders,
    aggregate_table_turnover,
    resolve_date_range,
)
from src.application.reservation.models import ReservationStatus


def test_revenue_aggregates_only_completed_orders_and_includes_boundaries() -> None:
    orders = [
        {
            "status": "COMPLETED",
            "total_price": Decimal("12.30"),
            "created_at": datetime(2026, 12, 1, 10, 0),
        },
        {
            "status": "completed",
            "total_price": "7.70",
            "created_at": datetime(2026, 12, 1, 18, 30),
        },
        {
            "status": "CANCELLED",
            "total_price": "100.00",
            "created_at": datetime(2026, 12, 1, 12, 0),
        },
        {
            "status": "COMPLETED",
            "total_price": "50.00",
            "created_at": datetime(2026, 11, 30, 23, 59),
        },
        {
            "status": "COMPLETED",
            "total_price": "9.99",
            "created_at": datetime(2026, 12, 3, 0, 0),
        },
    ]

    result = aggregate_revenue_orders(orders, date(2026, 12, 1), date(2026, 12, 2))

    assert result == [
        {"date": date(2026, 12, 1), "revenue": 20.0, "order_count": 2},
        {"date": date(2026, 12, 2), "revenue": 0.0, "order_count": 0},
    ]


def test_get_revenue_uses_order_service_and_selected_date_range(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from src.application.analytics import service

    orders = [
        {
            "status": "COMPLETED",
            "total_price": "18.50",
            "created_at": datetime(2026, 12, 1, 10, 0),
        },
        {
            "status": "PENDING",
            "total_price": "99.00",
            "created_at": datetime(2026, 12, 1, 11, 0),
        },
    ]
    calls = []

    def fake_list_orders(db):
        calls.append(db)
        return orders

    monkeypatch.setattr(service, "_list_orders_read_only", fake_list_orders)

    result = service.get_revenue(None, date(2026, 12, 1), date(2026, 12, 2))

    assert result == [
        {"date": date(2026, 12, 1), "revenue": 18.5, "order_count": 1},
        {"date": date(2026, 12, 2), "revenue": 0.0, "order_count": 0},
    ]
    assert calls == [None]


def test_revenue_fills_every_date_with_zero_when_no_orders() -> None:
    result = aggregate_revenue_orders([], date(2026, 12, 1), date(2026, 12, 3))

    assert result == [
        {"date": date(2026, 12, 1), "revenue": 0.0, "order_count": 0},
        {"date": date(2026, 12, 2), "revenue": 0.0, "order_count": 0},
        {"date": date(2026, 12, 3), "revenue": 0.0, "order_count": 0},
    ]


def test_revenue_ignores_invalid_amounts_and_missing_timestamps() -> None:
    orders = [
        {
            "status": "COMPLETED",
            "total_price": "not-a-number",
            "created_at": datetime(2026, 12, 1),
        },
        {
            "status": "COMPLETED",
            "total_price": "-1.00",
            "created_at": datetime(2026, 12, 1),
        },
        {"status": "COMPLETED", "total_price": "5.00", "created_at": None},
    ]

    result = aggregate_revenue_orders(orders, date(2026, 12, 1), date(2026, 12, 1))

    assert result == [{"date": date(2026, 12, 1), "revenue": 0.0, "order_count": 0}]


def test_summary_combines_daily_metrics_and_availability(monkeypatch: pytest.MonkeyPatch) -> None:
    from src.application.analytics import service

    start = date(2026, 12, 1)
    end = date(2026, 12, 2)
    calls = []

    def fake_revenue(db, start_date, end_date):
        calls.append(("revenue", start_date, end_date))
        return [
            {"date": start, "revenue": 10.25, "order_count": 2},
            {"date": end, "revenue": 4.0, "order_count": 1},
        ]

    def fake_turnover(db, start_date, end_date):
        calls.append(("turnover", start_date, end_date))
        return [
            {"date": start, "turnover": 0.5, "seatings": 10},
            {"date": end, "turnover": 0.75, "seatings": 15},
        ]

    def fake_no_show(db, start_date, end_date):
        calls.append(("no_show", start_date, end_date))
        return {
            "total_reservations": 4,
            "noshow_count": 1,
            "noshow_rate": 0.25,
            "data_available": True,
        }

    monkeypatch.setattr(service, "get_revenue", fake_revenue)
    monkeypatch.setattr(service, "get_table_turnover", fake_turnover)
    monkeypatch.setattr(service, "get_noshow_rate", fake_no_show)
    monkeypatch.setattr(
        service,
        "_get_reservation_stats",
        lambda start_date, end_date: {"total": 12},
    )

    result = service.get_summary(None, start, end)

    assert result == {
        "total_revenue": 14.25,
        "total_orders": 3,
        "total_reservations": 12,
        "avg_turnover": 0.625,
        "noshow_rate": 0.25,
        "availability": {
            "revenue": True,
            "orders": True,
            "table_turnover": True,
            "demand_heatmap": True,
            "no_show_rate": True,
        },
    }
    assert calls == [
        ("revenue", start, end),
        ("turnover", start, end),
        ("no_show", start, end),
    ]


def test_table_turnover_counts_seated_and_completed_reservations_per_table() -> None:
    reservations = [
        {"status": "SEATED", "slot_date": date(2026, 12, 1), "slot_start": time(18, 0)},
        {"status": "COMPLETED", "slot_date": date(2026, 12, 1), "slot_start": time(19, 0)},
        {"status": "NO_SHOW", "slot_date": date(2026, 12, 1), "slot_start": time(20, 0)},
        {"status": "CANCELLED", "slot_date": date(2026, 12, 1), "slot_start": time(21, 0)},
    ]

    result = aggregate_table_turnover(
        reservations,
        date(2026, 12, 1),
        date(2026, 12, 2),
        table_count=20,
    )

    assert result == [
        {"date": date(2026, 12, 1), "turnover": 0.1, "seatings": 2},
        {"date": date(2026, 12, 2), "turnover": 0.0, "seatings": 0},
    ]


def test_table_turnover_rejects_non_positive_table_count() -> None:
    with pytest.raises(ValueError, match="confirmed positive table_count"):
        aggregate_table_turnover([], date(2026, 12, 1), date(2026, 12, 1), table_count=0)


def test_heatmap_uses_slot_time_and_excludes_cancelled_and_expired() -> None:
    reservations = [
        {"status": "CONFIRMED", "slot_date": date(2026, 12, 1), "slot_start": time(19, 30)},
        {"status": "NO_SHOW", "slot_date": date(2026, 12, 1), "slot_start": time(19, 0)},
        {"status": "CANCELLED", "slot_date": date(2026, 12, 1), "slot_start": time(19, 0)},
        {"status": "EXPIRED", "slot_date": date(2026, 12, 1), "slot_start": time(20, 0)},
        {"status": "HELD", "reservation_time": datetime(2026, 12, 2, 18, 15)},
    ]

    result = aggregate_demand_heatmap(
        reservations,
        date(2026, 12, 1),
        date(2026, 12, 2),
    )

    assert result == [
        {"weekday": 2, "hour": 19, "demand": 2},
        {"weekday": 3, "hour": 18, "demand": 1},
    ]


def test_no_show_rate_uses_no_show_plus_completed_only() -> None:
    reservations = [
        {"status": "NO_SHOW", "slot_date": date(2026, 12, 1), "slot_start": time(18, 0)},
        {"status": "COMPLETED", "slot_date": date(2026, 12, 1), "slot_start": time(19, 0)},
        {"status": "COMPLETED", "slot_date": date(2026, 12, 1), "slot_start": time(20, 0)},
        {"status": "CANCELLED", "slot_date": date(2026, 12, 1), "slot_start": time(21, 0)},
        {"status": "NO_SHOW", "slot_date": date(2026, 12, 3), "slot_start": time(18, 0)},
    ]

    result = aggregate_no_show_rate(
        reservations,
        date(2026, 12, 1),
        date(2026, 12, 2),
    )

    assert result["total_reservations"] == 3
    assert result["noshow_count"] == 1
    assert result["noshow_rate"] == pytest.approx(1 / 3)


def test_resolve_date_range_rejects_invalid_or_excessive_ranges() -> None:
    with pytest.raises(ValueError, match="on or before"):
        resolve_date_range(date(2026, 12, 2), date(2026, 12, 1))

    with pytest.raises(ValueError, match="366 days"):
        resolve_date_range(date(2025, 1, 1), date(2026, 1, 2))


def test_table_turnover_rejects_unconfirmed_table_count() -> None:
    with pytest.raises(ValueError, match="confirmed positive table_count"):
        aggregate_table_turnover([], date(2026, 12, 1), date(2026, 12, 1), table_count=None)


def test_heatmap_supports_legacy_reservation_datetime() -> None:
    reservations = [{"status": "PENDING", "reservation_time": datetime(2026, 12, 1, 18, 45)}]

    assert aggregate_demand_heatmap(reservations, date(2026, 12, 1), date(2026, 12, 1)) == [
        {"weekday": 2, "hour": 18, "demand": 1}
    ]


def test_no_show_rate_is_none_when_there_are_no_eligible_reservations() -> None:
    result = aggregate_no_show_rate(
        [{"status": "CANCELLED", "slot_date": date(2026, 12, 1), "slot_start": time(18)}],
        date(2026, 12, 1),
        date(2026, 12, 1),
    )

    assert result["total_reservations"] == 0
    assert result["noshow_count"] == 0
    assert result["noshow_rate"] is None


def test_reservation_metrics_use_m2_aggregate_service(monkeypatch: pytest.MonkeyPatch) -> None:
    from src.application.analytics import service

    payload = {
        "status_counts": {
            "HELD": 1,
            "CONFIRMED": 1,
            "SEATED": 2,
            "COMPLETED": 3,
            "NO_SHOW": 2,
            "CANCELLED": 1,
            "EXPIRED": 0,
        },
        "demand_by_slot": [
            {"weekday": 4, "hour": 19, "count": 5},
            {"weekday": 5, "hour": 12, "count": 2},
        ],
        "seatings_by_table": [
            {"table_id": 1, "date": "2026-12-01", "seatings": 2},
        ],
        "total": 10,
    }
    calls = []

    def fake_stats(self, *, date_from=None, date_to=None):
        calls.append((date_from, date_to))
        return payload

    monkeypatch.setattr(service.ReservationService, "stats", fake_stats)
    monkeypatch.setattr(service, "_get_effective_dining_tables", lambda _db: [])
    start = date(2026, 12, 1)
    end = date(2026, 12, 2)

    assert service.get_demand_heatmap(None, start, end) == [
        {"weekday": 4, "hour": 19, "demand": 5},
        {"weekday": 5, "hour": 12, "demand": 2},
    ]
    assert service.get_noshow_rate(None, start, end) == {
        "total_reservations": 5,
        "noshow_count": 2,
        "noshow_rate": 0.4,
        "data_available": True,
    }
    assert calls == [(start, end), (start, end)]
    assert service.get_table_turnover(None, start, end) == []


def test_no_show_rate_stays_unavailable_when_eligible_count_is_zero(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from src.application.analytics import service

    payload = {
        "status_counts": {
            "HELD": 0,
            "CONFIRMED": 0,
            "SEATED": 0,
            "COMPLETED": 0,
            "NO_SHOW": 0,
            "CANCELLED": 4,
            "EXPIRED": 0,
        },
        "demand_by_slot": [],
        "seatings_by_table": [],
        "total": 4,
    }
    monkeypatch.setattr(
        service.ReservationService,
        "stats",
        lambda self, **kwargs: payload,
    )

    result = service.get_noshow_rate(None, date(2026, 12, 1), date(2026, 12, 1))

    assert result == {
        "total_reservations": 0,
        "noshow_count": 0,
        "noshow_rate": None,
        "data_available": True,
    }


def test_reservations_are_aggregated_by_zone_and_unassigned_is_kept() -> None:
    reservations = [
        {
            "table_id": 1,
            "status": "CONFIRMED",
            "slot_date": date(2026, 12, 1),
            "slot_start": time(18),
        },
        {
            "table_id": 1,
            "status": "NO_SHOW",
            "slot_date": date(2026, 12, 1),
            "slot_start": time(19),
        },
        {
            "table_id": 2,
            "status": "COMPLETED",
            "slot_date": date(2026, 12, 2),
            "slot_start": time(12),
        },
        {"table_id": 3, "status": "HELD", "slot_date": date(2026, 12, 2), "slot_start": time(13)},
        {
            "table_id": 1,
            "status": "CANCELLED",
            "slot_date": date(2026, 12, 3),
            "slot_start": time(13),
        },
    ]

    result = aggregate_reservations_by_zone(
        reservations,
        {1: "Dining Area", 2: None},
        date(2026, 12, 1),
        date(2026, 12, 2),
    )

    assert result == [
        {
            "zone": "Dining Area",
            "reservation_count": 2,
            "status_counts": {"CONFIRMED": 1, "NO_SHOW": 1},
        },
        {
            "zone": "UNASSIGNED",
            "reservation_count": 2,
            "status_counts": {"COMPLETED": 1, "HELD": 1},
        },
    ]


def test_zone_aggregation_keeps_missing_table_and_blank_zone_unassigned() -> None:
    reservations = [
        {
            "table_id": 99,
            "status": "CONFIRMED",
            "slot_date": date(2026, 12, 1),
            "slot_start": time(18),
        },
        {
            "table_id": 2,
            "status": "CONFIRMED",
            "slot_date": date(2026, 12, 1),
            "slot_start": time(19),
        },
        {"status": "CONFIRMED", "slot_date": date(2026, 12, 1), "slot_start": time(20)},
    ]

    result = aggregate_reservations_by_zone(
        reservations,
        {2: "  "},
        date(2026, 12, 1),
        date(2026, 12, 1),
    )

    assert result == [
        {
            "zone": "UNASSIGNED",
            "reservation_count": 3,
            "status_counts": {"CONFIRMED": 3},
        }
    ]


def test_empty_analytics_data_returns_zero_series_or_unavailable_rate() -> None:
    start = date(2026, 12, 1)
    end = date(2026, 12, 2)

    assert aggregate_revenue_orders([], start, end) == [
        {"date": start, "revenue": 0.0, "order_count": 0},
        {"date": end, "revenue": 0.0, "order_count": 0},
    ]
    assert aggregate_table_turnover([], start, end, table_count=10) == [
        {"date": start, "turnover": 0.0, "seatings": 0},
        {"date": end, "turnover": 0.0, "seatings": 0},
    ]
    assert aggregate_demand_heatmap([], start, end) == []
    assert aggregate_no_show_rate([], start, end) == {
        "total_reservations": 0,
        "noshow_count": 0,
        "noshow_rate": None,
        "data_available": hasattr(ReservationStatus, "NO_SHOW")
        and hasattr(ReservationStatus, "COMPLETED"),
    }


def test_revenue_ignores_non_finite_decimal_amounts() -> None:
    orders = [
        {"status": "COMPLETED", "total_price": "NaN", "created_at": datetime(2026, 12, 1)},
        {"status": "COMPLETED", "total_price": "Infinity", "created_at": datetime(2026, 12, 1)},
        {"status": "COMPLETED", "total_price": "-Infinity", "created_at": datetime(2026, 12, 1)},
    ]

    assert aggregate_revenue_orders(orders, date(2026, 12, 1), date(2026, 12, 1)) == [
        {"date": date(2026, 12, 1), "revenue": 0.0, "order_count": 0}
    ]


def test_heatmap_skips_malformed_slot_values_without_failing() -> None:
    reservations = [
        {"status": "CONFIRMED", "slot_date": "not-a-date", "slot_start": "19:00"},
        {"status": "CONFIRMED", "slot_date": "2026-12-01", "slot_start": "not-a-time"},
        {"status": "CONFIRMED", "slot_date": "2026-12-01", "slot_start": "19:30"},
    ]

    assert aggregate_demand_heatmap(reservations, date(2026, 12, 1), date(2026, 12, 1)) == [
        {"weekday": 2, "hour": 19, "demand": 1}
    ]
