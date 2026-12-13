"""DB-03 conversion and local-file import against the deployed MySQL schema."""

import json
import secrets
import struct
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Float, Numeric, inspect, text
from tests.member4_mysql import isolated_schema

from src.application.membership.service import MembershipService
from src.application.reservation.models import Reservation
from src.common.config import get_settings
from src.data.database import get_engine, get_session_factory
from src.data.legacy_import import import_legacy_file
from src.data.models.order import Order
from src.data.money_migration import inspect_money
from src.data.repository.membership import MembershipRepository

pytestmark = pytest.mark.integration
FIXTURE = Path(__file__).resolve().parents[1] / "fixtures/member8/legacy-history.json"


def test_mysql_money_roundtrip_preserves_ids_items_and_original_float_bits():
    with isolated_schema():
        config = Config("alembic.ini")
        command.downgrade(config, "m8_dining_tables")
        engine = get_engine()
        with engine.begin() as c:
            c.execute(
                text("INSERT INTO dishes (id,name,category,price) VALUES (5,'Meal','main',12.35)")
            )
            c.execute(
                text(
                    "INSERT INTO orders (id,customer_name,total_price,status,created_at) "
                    "VALUES (6,'Guest',37.05,'COMPLETED','2026-01-01')"
                )
            )
            c.execute(
                text(
                    "INSERT INTO order_items (id,order_id,dish_id,quantity,price) "
                    "VALUES (7,6,5,3,12.35)"
                )
            )
            before = c.scalar(text("SELECT price+0e0 FROM dishes WHERE id=5"))
            report = inspect_money(c)
            assert not report["issues"]
            assert report["columns"][0]["rows"][0]["source"] != "12.35"
        command.upgrade(config, "head")
        with engine.connect() as c:
            assert c.scalar(text("SELECT price FROM dishes WHERE id=5")) == Decimal("12.35")
            assert c.scalar(text("SELECT total_price FROM orders WHERE id=6")) == Decimal("37.05")
            assert c.scalar(
                text("SELECT SUM(quantity*price) FROM order_items WHERE order_id=6")
            ) == Decimal("37.05")
            assert not inspect_money(c)["issues"]
        command.downgrade(config, "m8_dining_tables")
        with engine.connect() as c:
            after = c.scalar(text("SELECT price+0e0 FROM dishes WHERE id=5"))
            assert struct.pack("!f", before) == struct.pack("!f", after)
            assert c.scalar(text("SELECT quantity FROM order_items WHERE id=7")) == 3
        command.upgrade(config, "head")


def test_mysql_ambiguous_money_blocks_before_any_column_is_altered():
    with isolated_schema():
        config = Config("alembic.ini")
        command.downgrade(config, "m8_dining_tables")
        engine = get_engine()
        with engine.begin() as c:
            c.execute(
                text(
                    "INSERT INTO dishes (id,name,category,price) VALUES (5,'Meal','main',131072.01)"
                )
            )
        with pytest.raises(ValueError, match="adjacent cent amounts"):
            command.upgrade(config, "head")
        for table, name in (
            ("dishes", "price"),
            ("orders", "total_price"),
            ("order_items", "price"),
        ):
            storage = next(
                c["type"] for c in inspect(engine).get_columns(table) if c["name"] == name
            )
            assert isinstance(storage, Float)


def test_mysql_local_file_import_preserves_history_and_repeats_without_duplicates(tmp_path):
    with isolated_schema():
        factory = get_session_factory()
        with factory() as db:
            user = MembershipService(MembershipRepository(db), get_settings()).bootstrap_admin(
                "m8-import@example.com", secrets.token_urlsafe(24), "M8 import acceptance"
            )
        data = json.loads(FIXTURE.read_text())
        data["reservations"] = [
            {
                "id": 81,
                "user_id": str(user["id"]),
                "table_id": 42,
                "slot_date": "2026-01-01",
                "slot_start": "12:00:00",
                "party_size": 2,
                "status": "COMPLETED",
                "created_at": "2025-12-31T12:00:00Z",
                "updated_at": "2026-01-01T13:00:00Z",
            }
        ]
        data["orders"][0].update(user_id=str(user["id"]), reservation_id=81)
        source = tmp_path / "history.json"
        source.write_text(json.dumps(data))
        with factory() as db:
            first = import_legacy_file(db, source)
            assert sum(first["inserted"].values()) == 5
            db.rollback()
        with factory() as db:
            assert db.get(Order, 61) is None
            result = import_legacy_file(db, source)
            db.commit()
        with factory() as db:
            row = db.get(Order, 61)
            booking = db.get(Reservation, 81)
            assert (row.user_id, row.reservation_id, row.total_price) == (
                str(user["id"]),
                81,
                Decimal("37.05"),
            )
            assert booking.slot_date == date(2026, 1, 1)
            assert booking.version == 1
            assert [(i.id, i.dish_id, i.quantity, i.price) for i in row.items] == [
                (71, 51, 3, Decimal("12.35"))
            ]
            repeated = import_legacy_file(db, source)
            db.commit()
            assert repeated["sha256"] == result["sha256"]
            assert sum(repeated["inserted"].values()) == 0
            assert sum(repeated["skipped"].values()) == 5
        with get_engine().connect() as c:
            amount = c.scalar(text("SELECT total_price FROM orders WHERE id=61"))
            assert amount == Decimal("37.05")
            assert (
                c.scalar(
                    text("SELECT COUNT(*) FROM audit_logs WHERE action='database.legacy_import'")
                )
                == 1
            )
        for table, name in (
            ("dishes", "price"),
            ("orders", "total_price"),
            ("order_items", "price"),
        ):
            storage = next(
                c["type"] for c in inspect(get_engine()).get_columns(table) if c["name"] == name
            )
            assert isinstance(storage, Numeric) and not isinstance(storage, Float)
