"""Local files migrate atomically, preserving IDs, relationships and cent values."""

import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from src.common.audit import AuditLog
from src.data.database import Base
from src.data.legacy_import import import_legacy_file
from src.data.model_discovery import import_all_models
from src.data.models.dining_table import DiningTable
from src.data.models.dish import Dish
from src.data.models.order import Order
from src.data.models.order_item import OrderItem

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/member8/legacy-history.json"


@pytest.fixture
def db():
    import_all_models()
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def test_dry_run_commit_repeat_and_money_snapshots(db):
    first = import_legacy_file(db, FIXTURE)
    assert sum(first["inserted"].values()) == 4
    db.rollback()
    assert db.get(Order, 61) is None
    committed = import_legacy_file(db, FIXTURE)
    db.commit()
    assert committed["sha256"] == first["sha256"]
    assert db.get(DiningTable, 42).table_no == "LEGACY-42"
    assert db.get(Order, 61).total_price == Decimal("37.05")
    item = db.get(OrderItem, 71)
    assert (item.order_id, item.dish_id, item.quantity, item.price) == (61, 51, 3, Decimal("12.35"))
    assert db.scalar(select(func.count()).select_from(AuditLog)) == 1
    repeated = import_legacy_file(db, FIXTURE)
    db.commit()
    assert sum(repeated["inserted"].values()) == 0
    assert sum(repeated["skipped"].values()) == 4
    assert db.scalar(select(func.count()).select_from(AuditLog)) == 1


@pytest.mark.parametrize(
    "defect",
    ["duplicate", "subcent", "missing_dish", "wrong_total", "missing_user", "invalid_status"],
)
def test_invalid_files_leave_no_partial_rows(db, tmp_path, defect):
    data = json.loads(FIXTURE.read_text())
    if defect == "duplicate":
        data["dishes"].append(dict(data["dishes"][0]))
    elif defect == "subcent":
        data["dishes"][0]["price"] = "12.345"
    elif defect == "missing_dish":
        data["order_items"][0]["dish_id"] = 999
    elif defect == "wrong_total":
        data["orders"][0]["total_amount"] = "37.06"
    elif defect == "missing_user":
        data["orders"][0]["user_id"] = "999"
    else:
        data["orders"][0]["status"] = "UNKNOWN"
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        import_legacy_file(db, path)
    db.rollback()
    assert db.scalar(select(func.count()).select_from(Dish)) == 0
    assert db.scalar(select(func.count()).select_from(Order)) == 0


def test_conflict_rolls_back_new_parents(db):
    db.add(
        Order(
            id=61,
            customer_name="Existing",
            total_price=Decimal("99.00"),
            status="pending",
            created_at=datetime(2026, 1, 1),
        )
    )
    db.commit()
    with pytest.raises(ValueError, match="conflicts"):
        import_legacy_file(db, FIXTURE)
    db.rollback()
    assert db.get(Dish, 51) is None and db.get(DiningTable, 42) is None
    assert db.get(Order, 61).total_price == Decimal("99.00")


@pytest.mark.asyncio
async def test_ordering_rejects_decimal_storage_overflow_before_writing(db):
    from src.application.ordering.ordering_service import OrderingService
    from src.common.errors import ApiError
    from src.data.schema.order_schema import OrderCreateSchema, OrderItemCreateSchema

    db.add(Dish(id=1, name="Large amount", category="test", price=Decimal("99999999.99")))
    db.commit()
    payload = OrderCreateSchema(
        customer_name="Test", items=[OrderItemCreateSchema(dish_id=1, quantity=2)]
    )
    with pytest.raises(ApiError, match="DECIMAL"):
        await OrderingService(db).submit_order(payload)
    assert db.scalar(select(func.count()).select_from(Order)) == 0
