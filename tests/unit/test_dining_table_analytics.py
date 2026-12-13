from datetime import date

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from src.application.analytics import service


def test_effective_table_reader_excludes_inactive_and_keeps_zone_and_capacity() -> None:
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE dining_tables ("
                "id INTEGER PRIMARY KEY, table_no VARCHAR(20), zone VARCHAR(50), "
                "seats INTEGER, status VARCHAR(20))"
            )
        )
        connection.execute(
            text(
                "INSERT INTO dining_tables (id, table_no, zone, seats, status) VALUES "
                "(1, 'A01', 'main', 4, 'available'), "
                "(2, 'A02', 'main', 6, 'occupied'), "
                "(3, 'B01', 'terrace', 2, 'inactive'), "
                "(4, 'P01', NULL, 8, 'available')"
            )
        )

    with Session(engine) as db:
        tables = service._get_effective_dining_tables(db)

    assert tables is not None
    assert [row["table_no"] for row in tables] == ["A01", "A02", "P01"]
    assert service.aggregate_table_capacity_by_zone(tables) == [
        {"zone": "UNASSIGNED", "table_count": 1, "total_seats": 8},
        {"zone": "main", "table_count": 2, "total_seats": 10},
    ]


def test_table_turnover_uses_available_and_occupied_as_denominator(monkeypatch) -> None:
    start = date(2026, 12, 1)
    tables = [
        {"id": 1, "table_no": "A01", "zone": "main", "seats": 4, "status": "available"},
        {"id": 2, "table_no": "A02", "zone": "main", "seats": 6, "status": "occupied"},
    ]
    monkeypatch.setattr(service, "_get_effective_dining_tables", lambda _db: tables)
    monkeypatch.setattr(
        service,
        "_get_reservation_stats",
        lambda *_args: {
            "seatings_by_table": [
                {"table_id": 1, "date": "2026-12-01", "seatings": 3},
                {"table_id": 2, "date": "2026-12-01", "seatings": 2},
            ]
        },
    )

    assert service.get_table_turnover(None, start, start) == [
        {"date": start, "turnover": 2.5, "seatings": 5}
    ]


def test_table_turnover_stays_unavailable_when_catalogue_is_not_ready(monkeypatch) -> None:
    monkeypatch.setattr(service, "_get_effective_dining_tables", lambda _db: None)
    assert service.get_table_turnover(None, date(2026, 12, 1), date(2026, 12, 1)) == []
