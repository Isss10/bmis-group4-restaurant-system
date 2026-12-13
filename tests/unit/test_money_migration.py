"""DB-03 must recover cents without guessing, and fail before changing any column."""

import struct
from decimal import Decimal

import pytest
from alembic import command
from sqlalchemy import Float, create_engine, inspect, text
from tests.unit.test_migration_completeness import _alembic_config

from src.data.money_migration import inspect_money, recover_cents


def float32(value: str) -> Decimal:
    return Decimal.from_float(struct.unpack("!f", struct.pack("!f", float(value)))[0])


@pytest.mark.parametrize("value", ["0.00", "0.10", "12.35", "37.05", "131071.99"])
def test_float32_recovers_only_the_unique_original_cent_amount(value):
    assert recover_cents(float32(value), 32) == Decimal(value)


@pytest.mark.parametrize("value", ["12.345", "0.00000000000001", "131072.01", "99999999.99"])
def test_float32_rejects_subcent_or_ambiguous_values(value):
    with pytest.raises(ValueError):
        recover_cents(float32(value), 32)


@pytest.mark.parametrize("value", ["NaN", "Infinity", "-0.01", "100000000"])
def test_invalid_money_is_rejected(value):
    with pytest.raises(ValueError):
        recover_cents(Decimal(value), None)


def test_sqlite_upgrade_and_downgrade_preserve_nonempty_order_history(tmp_path):
    url = f"sqlite:///{tmp_path / 'money.db'}"
    config = _alembic_config(url)
    command.upgrade(config, "m8_dining_tables")
    engine = create_engine(url)
    with engine.begin() as c:
        c.execute(
            text("INSERT INTO dishes (id,name,category,price) VALUES (1,'Meal','main',12.35)")
        )
        c.execute(
            text(
                "INSERT INTO orders (id,customer_name,total_price,status,created_at) "
                "VALUES (1,'Guest',37.05,'pending','2026-01-01')"
            )
        )
        c.execute(
            text(
                "INSERT INTO order_items (id,order_id,dish_id,quantity,price) "
                "VALUES (1,1,1,3,12.35)"
            )
        )
    command.upgrade(config, "head")
    with engine.connect() as c:
        report = inspect_money(c)
        assert report["issues"] == []
        assert [p["rows"][0]["target"] for p in report["columns"]] == ["12.35", "37.05", "12.35"]
        assert all(not plan["needs_conversion"] for plan in report["columns"])
    command.downgrade(config, "m8_dining_tables")
    with engine.connect() as c:
        assert c.scalar(text("SELECT price FROM dishes WHERE id=1")) == 12.35
        assert c.scalar(text("SELECT quantity FROM order_items WHERE id=1")) == 3
    engine.dispose()


def test_bad_last_column_blocks_all_money_ddl(tmp_path):
    url = f"sqlite:///{tmp_path / 'bad-money.db'}"
    config = _alembic_config(url)
    command.upgrade(config, "m8_dining_tables")
    engine = create_engine(url)
    with engine.begin() as c:
        c.execute(
            text("INSERT INTO dishes (id,name,category,price) VALUES (1,'Meal','main',12.35)")
        )
        c.execute(
            text(
                "INSERT INTO orders (id,customer_name,total_price,status,created_at) "
                "VALUES (1,'Guest',37.05,'pending','2026-01-01')"
            )
        )
        c.execute(
            text(
                "INSERT INTO order_items (id,order_id,dish_id,quantity,price) "
                "VALUES (1,1,1,3,12.345)"
            )
        )
    with pytest.raises(ValueError, match="before DDL"):
        command.upgrade(config, "head")
    for table, column in (("dishes", "price"), ("orders", "total_price"), ("order_items", "price")):
        actual = next(c["type"] for c in inspect(engine).get_columns(table) if c["name"] == column)
        assert isinstance(actual, Float)
    engine.dispose()
