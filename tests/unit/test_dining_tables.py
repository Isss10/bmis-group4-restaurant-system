"""M8 catalogue, API and idempotent seed regression tests."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from src.application.analytics import service as analytics
from src.application.dining_table_service import count_available_dining_tables
from src.data.database import get_db
from src.data.dining_table_import import import_dining_tables
from src.data.dining_table_seed import seed_dining_tables
from src.data.models.dining_table import DiningTable


@pytest.fixture
def catalogue(app) -> Iterator[tuple[TestClient, Session]]:
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    DiningTable.__table__.create(engine)
    with Session(engine) as db:
        app.dependency_overrides[get_db] = lambda: db
        # Keep JWT signature checking; session persistence is exercised on MySQL.
        app.state.auth_validator = None
        with TestClient(app) as client:
            yield client, db
        app.dependency_overrides.clear()
    engine.dispose()


@pytest.mark.parametrize("endpoint", ["available", "available-count"])
def test_catalogue_requires_authentication(catalogue, endpoint):
    client, _db = catalogue
    response = client.get(f"/api/v1/dining-tables/{endpoint}")
    assert response.status_code == 401
    assert response.json()["code"] == 30001


def test_available_api_returns_only_available_tables_and_an_integer_count(
    catalogue, customer_token
):
    client, db = catalogue
    assert count_available_dining_tables(db) == 0
    headers = {"Authorization": f"Bearer {customer_token}"}
    base = "/api/v1/dining-tables"
    assert client.get(f"{base}/available", headers=headers).json()["data"] == []
    assert client.get(f"{base}/available-count", headers=headers).json()["data"] == {
        "available_count": 0
    }
    assert seed_dining_tables(db) == 5
    db.commit()
    response = client.get(f"{base}/available", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 0 and body["request_id"] and body["timestamp"]
    assert [row["table_no"] for row in body["data"]] == ["A01", "A02", "B01"]
    assert {row["zone"] for row in body["data"]} == {"main", "terrace"}
    count = client.get(f"{base}/available-count", headers=headers).json()
    assert count["data"] == {"available_count": 3}


def test_seed_preserves_existing_state_and_analytics_counts_occupied(catalogue):
    _client, db = catalogue
    assert seed_dining_tables(db) == 5
    db.commit()
    row = db.scalar(select(DiningTable).where(DiningTable.table_no == "A01"))
    row.status = "occupied"
    db.commit()
    assert seed_dining_tables(db) == 0
    db.commit()
    assert db.scalar(select(func.count()).select_from(DiningTable)) == 5
    assert count_available_dining_tables(db) == 2
    effective = analytics._get_effective_dining_tables(db)
    assert effective is not None and len(effective) == 4
    assert analytics.aggregate_table_capacity_by_zone(effective) == [
        {"zone": "main", "table_count": 2, "total_seats": 6},
        {"zone": "terrace", "table_count": 2, "total_seats": 14},
    ]


@pytest.mark.parametrize(
    ("table_no", "seats", "status"),
    [("A01", 4, "available"), ("X01", 0, "available"), ("X01", 2, "unknown")],
)
def test_database_constraints_reject_invalid_raw_writes(catalogue, table_no, seats, status):
    _client, db = catalogue
    seed_dining_tables(db)
    db.commit()
    with pytest.raises(IntegrityError):
        db.execute(
            text("INSERT INTO dining_tables (table_no, seats, status) VALUES (:n, :s, :t)"),
            {"n": table_no, "s": seats, "t": status},
        )
        db.commit()
    db.rollback()


def test_raw_insert_uses_available_server_default_and_nullable_zone(catalogue):
    _client, db = catalogue
    db.execute(text("INSERT INTO dining_tables (table_no, seats) VALUES ('N01', 4)"))
    db.commit()
    table = db.scalar(select(DiningTable))
    assert table.status == "available" and table.zone is None


def test_csv_import_preserves_ids_is_repeatable_and_can_be_rolled_back(catalogue, tmp_path):
    _client, db = catalogue
    source = tmp_path / "tables.csv"
    source.write_text("id,table_no,seats,zone\n42,旧桌,4,\n", encoding="utf-8-sig")
    assert import_dining_tables(db, source) == 1
    db.rollback()
    assert db.get(DiningTable, 42) is None
    assert import_dining_tables(db, source) == 1
    db.commit()
    assert import_dining_tables(db, source) == 0
    row = db.get(DiningTable, 42)
    assert (row.table_no, row.zone, row.status) == ("旧桌", None, "available")


@pytest.mark.parametrize(
    "rows",
    ["1,A01,4\n1,A02,4\n", "1,A01,4\n2,A01,4\n", "1,A01,0\n"],
)
def test_csv_validation_leaves_no_partial_data(catalogue, tmp_path, rows):
    _client, db = catalogue
    source = tmp_path / "tables.csv"
    source.write_text("id,table_no,seats\n" + rows, encoding="utf-8")
    with pytest.raises(ValueError):
        import_dining_tables(db, source)
    db.rollback()
    assert count_available_dining_tables(db) == 0


def test_csv_conflict_rolls_back_earlier_rows(catalogue, tmp_path):
    _client, db = catalogue
    seed_dining_tables(db)
    db.commit()
    source = tmp_path / "tables.csv"
    source.write_text("id,table_no,seats\n42,NEW,4\n99,A01,10\n", encoding="utf-8")
    with pytest.raises(ValueError, match="conflicts"):
        import_dining_tables(db, source)
    db.rollback()
    assert db.get(DiningTable, 42) is None
    assert count_available_dining_tables(db) == 3
