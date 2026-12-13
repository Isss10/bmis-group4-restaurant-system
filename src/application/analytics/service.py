"""Analytics service for the Manager Dashboard.

Cross-module reads go through the owning module's service interface. Analytics
never queries ordering or reservation tables directly.
"""

from collections import Counter
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from src.application.analytics.schemas import RecommendationResponse
from src.application.ordering.ordering_service import OrderingService
from src.application.reservation.models import ReservationStatus
from src.application.reservation.service import ReservationService
from src.data.schema.review import DishRatingStats

# M8's frozen dining_tables contract is the source of truth. Only available and
# occupied tables are operational; inactive tables are excluded from turnover.
EFFECTIVE_TABLE_STATUSES = frozenset({"AVAILABLE", "OCCUPIED"})
SEATING_STATUSES = frozenset({"SEATED", "COMPLETED"})
NO_SHOW_DENOMINATOR_STATUSES = frozenset({"NO_SHOW", "COMPLETED"})
EXCLUDED_DEMAND_STATUSES = frozenset({"CANCELLED", "EXPIRED"})


def resolve_date_range(
    start_date: date | None = None,
    end_date: date | None = None,
) -> tuple[date, date]:
    """Resolve an inclusive date range, defaulting to the most recent 30 days."""
    today = datetime.now(UTC).date()
    resolved_end = end_date or today
    resolved_start = start_date or (resolved_end - timedelta(days=29))
    if resolved_start > resolved_end:
        raise ValueError("start_date must be on or before end_date")
    if (resolved_end - resolved_start).days > 365:
        raise ValueError("date range must not exceed 366 days")
    return resolved_start, resolved_end


def _status_value(raw: Any) -> str:
    """Normalise a status enum or string to its uppercase contract value."""
    value = getattr(raw, "value", raw)
    return str(value).strip().upper()


def _reservation_slot(row: dict[str, Any]) -> datetime | None:
    """Read either M2's slot_date/slot_start contract or the legacy datetime."""
    legacy_time = row.get("reservation_time")
    if isinstance(legacy_time, datetime):
        return legacy_time
    if isinstance(legacy_time, date):
        return datetime.combine(legacy_time, time.min)

    slot_date = row.get("slot_date")
    slot_start = row.get("slot_start")
    try:
        if isinstance(slot_date, str):
            slot_date = date.fromisoformat(slot_date)
        if isinstance(slot_start, str):
            slot_start = time.fromisoformat(slot_start)
        if isinstance(slot_date, date) and isinstance(slot_start, time):
            return datetime.combine(slot_date, slot_start)
    except ValueError:
        return None
    return None


def aggregate_reservations_by_zone(
    reservations: list[dict[str, Any]],
    table_zones: dict[int, str | None],
    start_date: date,
    end_date: date,
) -> list[dict[str, Any]]:
    """Count reservations by dining-table zone for an inclusive date range.

    ``table_zones`` is supplied by the dining-table adapter. Reservations
    whose table has no known zone (including a blank zone) are grouped under
    ``UNASSIGNED`` so they are not silently dropped.
    """
    grouped: dict[str, dict[str, Any]] = {}

    for row in reservations:
        slot = _reservation_slot(row)
        if slot is None or not start_date <= slot.date() <= end_date:
            continue

        table_id = row.get("table_id")
        zone = table_zones.get(table_id) if isinstance(table_id, int) else None
        zone_name = str(zone).strip() if zone is not None else ""
        zone_key = zone_name or "UNASSIGNED"

        if zone_key not in grouped:
            grouped[zone_key] = {
                "zone": zone_key,
                "reservation_count": 0,
                "status_counts": {},
            }

        group = grouped[zone_key]
        group["reservation_count"] += 1
        status = _status_value(row.get("status", "UNKNOWN"))
        status_counts = group["status_counts"]
        status_counts[status] = status_counts.get(status, 0) + 1

    return [grouped[key] for key in sorted(grouped)]


def _list_orders_read_only(db: Session) -> list[dict[str, Any]]:
    """Read order data through M5's service; do not access M5 tables here."""
    ordering = OrderingService(db)
    return ordering.list_orders()


def aggregate_revenue_orders(
    orders: list[dict[str, Any]],
    start_date: date,
    end_date: date,
) -> list[dict[str, Any]]:
    """Aggregate completed orders by creation date, filling days with zeroes.

    M5 currently exposes created_at but not a completion timestamp, so the
    completed-order amount is attributed to its order creation date.
    """
    totals: dict[date, Decimal] = {}
    counts: Counter[date] = Counter()

    for order in orders:
        if _status_value(order.get("status", "")) != "COMPLETED":
            continue

        created_at = order.get("created_at")
        if isinstance(created_at, datetime):
            order_date = created_at.date()
        elif isinstance(created_at, date):
            order_date = created_at
        else:
            continue

        if not start_date <= order_date <= end_date:
            continue

        try:
            amount = Decimal(str(order.get("total_price", "0")))
        except (InvalidOperation, TypeError, ValueError):
            continue
        if not amount.is_finite() or amount < 0:
            continue

        totals[order_date] = totals.get(order_date, Decimal("0.00")) + amount
        counts[order_date] += 1

    result: list[dict[str, Any]] = []
    current = start_date
    while current <= end_date:
        result.append(
            {
                "date": current,
                "revenue": float(totals.get(current, Decimal("0.00"))),
                "order_count": counts[current],
            }
        )
        current += timedelta(days=1)
    return result


def aggregate_table_turnover(
    reservations: list[dict[str, Any]],
    start_date: date,
    end_date: date,
    table_count: int | None = None,
) -> list[dict[str, Any]]:
    """Calculate daily seatings per available table.

    A reservation in SEATED or COMPLETED represents one seating. The table
    denominator must be supplied from an authoritative restaurant table
    catalogue; M2's provisional default count is not treated as confirmed.
    """
    if table_count is None or table_count <= 0:
        raise ValueError("a confirmed positive table_count is required")

    seatings: Counter[date] = Counter()
    for row in reservations:
        if _status_value(row.get("status", "")) not in SEATING_STATUSES:
            continue
        slot = _reservation_slot(row)
        if slot is None or not start_date <= slot.date() <= end_date:
            continue
        seatings[slot.date()] += 1

    result: list[dict[str, Any]] = []
    current = start_date
    while current <= end_date:
        result.append(
            {
                "date": current,
                "turnover": round(seatings[current] / table_count, 4),
                "seatings": seatings[current],
            }
        )
        current += timedelta(days=1)
    return result


def aggregate_demand_heatmap(
    reservations: list[dict[str, Any]],
    start_date: date,
    end_date: date,
) -> list[dict[str, int]]:
    """Aggregate reservation demand by ISO weekday and requested slot hour.

    Cancelled and expired reservations are excluded. The slot time is used,
    never the record creation timestamp.
    """
    counts: Counter[tuple[int, int]] = Counter()
    for row in reservations:
        if _status_value(row.get("status", "")) in EXCLUDED_DEMAND_STATUSES:
            continue
        slot = _reservation_slot(row)
        if slot is None or not start_date <= slot.date() <= end_date:
            continue
        counts[(slot.isoweekday(), slot.hour)] += 1

    return [
        {"weekday": weekday, "hour": hour, "demand": demand}
        for (weekday, hour), demand in sorted(counts.items())
    ]


def aggregate_no_show_rate(
    reservations: list[dict[str, Any]],
    start_date: date,
    end_date: date,
) -> dict[str, Any]:
    """Calculate NO_SHOW / (NO_SHOW + COMPLETED) for the selected slot dates."""
    no_show_count = 0
    completed_count = 0
    for row in reservations:
        slot = _reservation_slot(row)
        if slot is None or not start_date <= slot.date() <= end_date:
            continue
        status = _status_value(row.get("status", ""))
        if status == "NO_SHOW":
            no_show_count += 1
        elif status == "COMPLETED":
            completed_count += 1

    eligible_count = no_show_count + completed_count
    return {
        "total_reservations": eligible_count,
        "noshow_count": no_show_count,
        "noshow_rate": no_show_count / eligible_count if eligible_count else None,
        "data_available": hasattr(ReservationStatus, "NO_SHOW")
        and hasattr(ReservationStatus, "COMPLETED"),
    }


def get_revenue(
    db: Session,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[dict[str, Any]]:
    """Return daily completed-order revenue for an inclusive date range."""
    resolved_start, resolved_end = resolve_date_range(start_date, end_date)
    orders = _list_orders_read_only(db)
    return aggregate_revenue_orders(orders, resolved_start, resolved_end)


def _get_reservation_stats(start_date: date, end_date: date) -> dict[str, Any]:
    """Read reservation aggregates through M2's application service boundary."""
    return ReservationService().stats(date_from=start_date, date_to=end_date)


def _get_effective_dining_tables(db: Session) -> list[dict[str, Any]] | None:
    """Read M8's frozen table contract without importing its not-yet-merged ORM model.

    Returning None means the dining_tables table is not available in this
    environment yet; an empty list means it exists but has no effective tables.
    """
    try:
        result = db.execute(
            text(
                "SELECT id, table_no, zone, seats, status "
                "FROM dining_tables "
                "WHERE LOWER(status) IN ('available', 'occupied')"
            )
        )
    except SQLAlchemyError:
        db.rollback()
        return None
    return [dict(row) for row in result.mappings().all()]


def aggregate_table_capacity_by_zone(
    tables: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Summarise effective table count and seat capacity by zone."""
    grouped: dict[str, dict[str, Any]] = {}
    for table in tables:
        zone = str(table.get("zone") or "").strip() or "UNASSIGNED"
        item = grouped.setdefault(zone, {"zone": zone, "table_count": 0, "total_seats": 0})
        item["table_count"] += 1
        item["total_seats"] += max(0, int(table.get("seats") or 0))
    return [grouped[key] for key in sorted(grouped)]


def get_table_capacity_by_zone(db: Session) -> list[dict[str, Any]]:
    """Return effective table count and seat capacity grouped by zone."""
    tables = _get_effective_dining_tables(db)
    if not tables:
        return []
    return aggregate_table_capacity_by_zone(tables)


def get_table_turnover(
    db: Session,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[dict[str, Any]]:
    """Calculate daily seatings per effective M8 dining table.

    Both available and occupied tables are operational and belong in the
    denominator. Inactive tables are excluded. If M8's table has not been
    created in the current database, keep the metric explicitly unavailable.
    """
    resolved_start, resolved_end = resolve_date_range(start_date, end_date)
    tables = _get_effective_dining_tables(db)
    if not tables:
        return []

    table_count = len(tables)
    stats = _get_reservation_stats(resolved_start, resolved_end)
    daily_seatings: Counter[date] = Counter()
    for row in stats.get("seatings_by_table", []):
        try:
            seating_date = date.fromisoformat(str(row["date"]))
            count = int(row["seatings"])
        except (KeyError, TypeError, ValueError):
            continue
        if resolved_start <= seating_date <= resolved_end and count > 0:
            daily_seatings[seating_date] += count

    result: list[dict[str, Any]] = []
    current = resolved_start
    while current <= resolved_end:
        seatings = daily_seatings[current]
        result.append(
            {
                "date": current,
                "turnover": round(seatings / table_count, 4),
                "seatings": seatings,
            }
        )
        current += timedelta(days=1)
    return result


def get_demand_heatmap(
    db: Session,
    start_date: date | None = None,
    end_date: date | None = None,
) -> list[dict[str, int]]:
    """Return hourly demand cells from M2's reservation aggregate service."""
    resolved_start, resolved_end = resolve_date_range(start_date, end_date)
    stats = _get_reservation_stats(resolved_start, resolved_end)
    return [
        {
            "weekday": int(row["weekday"]),
            "hour": int(row["hour"]),
            "demand": int(row["count"]),
        }
        for row in stats["demand_by_slot"]
    ]


def get_noshow_rate(
    db: Session,
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict[str, Any]:
    """Calculate the M6 no-show rate from M2's raw status counts."""
    resolved_start, resolved_end = resolve_date_range(start_date, end_date)
    stats = _get_reservation_stats(resolved_start, resolved_end)
    status_counts = stats["status_counts"]
    no_show_count = int(status_counts["NO_SHOW"])
    completed_count = int(status_counts["COMPLETED"])
    eligible_count = no_show_count + completed_count

    return {
        "total_reservations": eligible_count,
        "noshow_count": no_show_count,
        "noshow_rate": no_show_count / eligible_count if eligible_count else None,
        "data_available": True,
    }


def get_summary(
    db: Session,
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict[str, Any]:
    """Return dashboard KPIs and availability flags for the selected period."""
    resolved_start, resolved_end = resolve_date_range(start_date, end_date)
    revenue_rows = get_revenue(db, resolved_start, resolved_end)
    turnover_rows = get_table_turnover(db, resolved_start, resolved_end)
    no_show = get_noshow_rate(db, resolved_start, resolved_end)
    reservation_stats = _get_reservation_stats(resolved_start, resolved_end)

    return {
        "total_revenue": round(sum(row["revenue"] for row in revenue_rows), 2),
        "total_orders": sum(row["order_count"] for row in revenue_rows),
        "total_reservations": int(reservation_stats["total"]),
        "avg_turnover": (
            round(
                sum(row["turnover"] for row in turnover_rows) / len(turnover_rows),
                4,
            )
            if turnover_rows
            else None
        ),
        "noshow_rate": no_show["noshow_rate"],
        "availability": {
            "revenue": True,
            "orders": True,
            "table_turnover": bool(turnover_rows),
            "demand_heatmap": True,
            "no_show_rate": no_show["data_available"],
        },
    }


def get_hybrid_recommendations(
    db: Session, customer_id: int, limit: int = 5
) -> list[RecommendationResponse]:
    # Existing M9-owned recommendation path; retained without changing its behavior.
    top_dishes = (
        db.query(DishRatingStats).order_by(DishRatingStats.bayesian_score.desc()).limit(limit).all()
    )

    return [
        RecommendationResponse(
            dish_id=dish.dish_id,
            dish_name=f"Dish {dish.dish_id}",
            score=float(dish.bayesian_score),
            reason="Highly rated by similar customers",
        )
        for dish in top_dishes
    ]
