"""Transactional local-file import for table, reservation and ordering history."""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import Float, Numeric, inspect, select
from sqlalchemy.orm import Session

from src.application.ordering.models import OrderStatus, normalize_order_status
from src.application.reservation.models import Reservation, ReservationStatus
from src.common.audit import record_audit
from src.common.errors import ApiError
from src.data.database import get_session_factory
from src.data.dining_table_import import TableRow
from src.data.models.dining_table import DiningTable
from src.data.models.dish import Dish
from src.data.models.order import Order
from src.data.models.order_item import OrderItem
from src.data.money_migration import MONEY_COLUMNS
from src.data.schema.membership import User

Money = Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2, allow_inf_nan=False)]
PositiveID = Annotated[int, Field(gt=0)]


class ImportRow(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: PositiveID

    @field_validator("*", mode="after")
    @classmethod
    def normalize_datetime(cls, value: Any) -> Any:
        if isinstance(value, datetime) and value.tzinfo is not None:
            return value.astimezone(UTC).replace(tzinfo=None)
        return value


class DishRow(ImportRow):
    name: str = Field(min_length=1, max_length=100)
    category: str = Field(min_length=1, max_length=50)
    price: Money
    description: str | None = Field(default=None, max_length=255)
    image_url: str | None = Field(default=None, max_length=255)


class ReservationRow(ImportRow):
    user_id: str = Field(min_length=1, max_length=50)
    table_id: PositiveID
    slot_date: date
    slot_start: time
    party_size: int = Field(gt=0)
    status: ReservationStatus
    version: Literal[1] = 1
    expires_at: datetime | None = None
    created_at: datetime
    updated_at: datetime

    @field_validator("slot_start")
    @classmethod
    def slot_grid(cls, value: time) -> time:
        if value.tzinfo is not None or value.minute % 30 or value.second or value.microsecond:
            raise ValueError("slot_start must be a naive 30-minute grid time")
        return value


class OrderRow(ImportRow):
    customer_name: str = Field(min_length=1, max_length=100)
    reservation_id: PositiveID | None = None
    user_id: str | None = Field(default=None, min_length=1, max_length=64)
    total_price: Money = Field(validation_alias=AliasChoices("total_price", "total_amount"))
    status: OrderStatus
    created_at: datetime

    @field_validator("status", mode="before")
    @classmethod
    def order_status(cls, value: str) -> OrderStatus:
        try:
            return normalize_order_status(value)
        except ApiError as exc:
            raise ValueError("Invalid historical order status") from exc


class ItemRow(ImportRow):
    order_id: PositiveID
    dish_id: PositiveID
    quantity: int = Field(gt=0)
    price: Money = Field(validation_alias=AliasChoices("price", "unit_price"))


class LegacyFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format_version: Literal[1]
    dining_tables: list[TableRow] = Field(default_factory=list)
    dishes: list[DishRow] = Field(default_factory=list)
    reservations: list[ReservationRow] = Field(default_factory=list)
    orders: list[OrderRow] = Field(default_factory=list)
    order_items: list[ItemRow] = Field(default_factory=list)


def _require_ids(db: Session, model: Any, requested: set[Any], supplied: set[Any]) -> None:
    remaining = requested - supplied
    existing = (
        set(db.scalars(select(model.id).where(model.id.in_(remaining)))) if remaining else set()
    )
    missing = remaining - existing
    if missing:
        raise ValueError(f"Missing {model.__tablename__} reference(s): {sorted(missing)}")


def _validate_links(db: Session, data: LegacyFile) -> None:
    _require_ids(
        db, DiningTable, {r.table_id for r in data.reservations}, {r.id for r in data.dining_tables}
    )
    _require_ids(db, Dish, {r.dish_id for r in data.order_items}, {r.id for r in data.dishes})
    _require_ids(
        db,
        Reservation,
        {r.reservation_id for r in data.orders if r.reservation_id},
        {r.id for r in data.reservations},
    )
    users = {r.user_id for r in data.reservations} | {r.user_id for r in data.orders if r.user_id}
    if any(not user.isdecimal() or int(user) <= 0 or str(int(user)) != user for user in users):
        raise ValueError("Historical user IDs must explicitly map to existing membership users")
    _require_ids(db, User, {int(user) for user in users}, set())
    orders = {row.id: row for row in data.orders}
    if {r.order_id for r in data.order_items} - orders.keys():
        raise ValueError("Every imported order item requires its order header in the file")
    reservations = {row.id: row for row in data.reservations}
    tables = {row.id: row for row in data.dining_tables}
    for row in data.reservations:
        table = tables.get(row.table_id) or db.get(DiningTable, row.table_id)
        if row.party_size > table.seats:
            raise ValueError(f"Reservation {row.id} exceeds table capacity")
        if row.status == ReservationStatus.HELD and row.expires_at is None:
            raise ValueError(f"Reservation {row.id} is HELD without an expiry")
    for order in data.orders:
        if order.reservation_id:
            booking = reservations.get(order.reservation_id) or db.get(
                Reservation, order.reservation_id
            )
            if order.user_id != booking.user_id:
                raise ValueError(f"Order {order.id} and reservation have different owners")
        items = {
            item.id: item
            for item in db.scalars(select(OrderItem).where(OrderItem.order_id == order.id))
        }
        items.update({item.id: item for item in data.order_items if item.order_id == order.id})
        if (
            not items
            or sum((item.price * item.quantity for item in items.values()), Decimal(0))
            != order.total_price
        ):
            raise ValueError(f"Order {order.id} total does not equal its line-item snapshots")


def import_legacy_file(db: Session, path: Path) -> dict[str, Any]:
    payload = path.read_bytes()
    data = LegacyFile.model_validate(json.loads(payload.decode("utf-8-sig"), parse_float=Decimal))
    groups = (
        (DiningTable, data.dining_tables),
        (Dish, data.dishes),
        (Reservation, data.reservations),
        (Order, data.orders),
        (OrderItem, data.order_items),
    )
    for model, rows in groups:
        ids = [row.id for row in rows]
        if len(ids) != len(set(ids)):
            raise ValueError(f"Duplicate IDs in {model.__tablename__}")
    numbers = [row.table_no for row in data.dining_tables]
    if len(numbers) != len(set(numbers)):
        raise ValueError("Duplicate table numbers in the file")
    connection = db.connection()
    for table, name in MONEY_COLUMNS:
        storage = next(
            c["type"] for c in inspect(connection).get_columns(table) if c["name"] == name
        )
        if (
            isinstance(storage, Float)
            or not isinstance(storage, Numeric)
            or (storage.precision, storage.scale) != (10, 2)
        ):
            raise ValueError("Apply m8_money_numeric before importing financial history")
    _validate_links(db, data)
    result: dict[str, Any] = {
        "sha256": hashlib.sha256(payload).hexdigest(),
        "inserted": {},
        "skipped": {},
    }
    for model, rows in groups:
        inserted = skipped = 0
        for row in rows:
            values = row.model_dump()
            existing = db.get(model, row.id)
            if existing is not None:
                if any(getattr(existing, key) != value for key, value in values.items()):
                    raise ValueError(
                        f"Existing {model.__tablename__} id={row.id} conflicts with source"
                    )
                skipped += 1
            else:
                db.add(model(**values))
                inserted += 1
        db.flush()
        result["inserted"][model.__tablename__] = inserted
        result["skipped"][model.__tablename__] = skipped
    if sum(result["inserted"].values()):
        record_audit(
            db,
            action="database.legacy_import",
            entity_type="LegacyImport",
            entity_id=result["sha256"],
            after=result,
            actor_role="system",
        )
        db.flush()
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("json_file", type=Path)
    parser.add_argument("--apply", action="store_true", help="Commit; default is dry-run rollback")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    with get_session_factory()() as db:
        result = import_legacy_file(db, args.json_file)
        if args.apply:
            db.commit()
        else:
            db.rollback()
    result["applied"] = args.apply
    rendered = json.dumps(result, indent=2)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)


if __name__ == "__main__":
    main()
