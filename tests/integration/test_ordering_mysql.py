"""Verify real service writes on a database created through Alembic."""

from datetime import date, time
from decimal import Decimal

import pytest
from sqlalchemy.orm.exc import StaleDataError
from tests.member4_mysql import isolated_schema

from src.application.ordering.ordering_service import OrderingService
from src.application.reservation.models import Reservation, ReservationStatus
from src.data.database import get_session_factory
from src.data.model_discovery import import_all_models
from src.data.models import Dish, Order
from src.data.schema.order_schema import OrderCreateSchema, OrderItemCreateSchema

pytestmark = pytest.mark.integration


@pytest.fixture
def factory():
    with isolated_schema():
        import_all_models()
        yield get_session_factory()


@pytest.mark.asyncio
async def test_order_persists_server_price_and_items(factory):
    with factory() as session:
        dish = Dish(name="M4 meal", category="test", price=Decimal("12.35"))
        session.add(dish)
        session.commit()
        dish_id = dish.id
        payload = OrderCreateSchema(
            customer_name="M4",
            items=[OrderItemCreateSchema(dish_id=dish_id, quantity=3)],
        )
        order = await OrderingService(session).submit_order(payload, user_id="101")
        key = order.id
    with factory() as check:
        saved = check.get(Order, key)
        assert saved is not None and saved.user_id == "101"
        assert Decimal(str(saved.total_price)) == Decimal("37.05")
        assert [(i.dish_id, i.quantity, Decimal(str(i.price))) for i in saved.items] == [
            (dish_id, 3, Decimal("12.35"))
        ]


def test_mysql_rejects_stale_reservation_write(factory):
    with factory.begin() as seed:
        row = Reservation(
            user_id="101",
            table_id=1,
            slot_date=date(2099, 1, 1),
            slot_start=time(19, 30),
            party_size=2,
            status=ReservationStatus.CONFIRMED,
        )
        seed.add(row)
        seed.flush()
        key = row.id
    with factory() as a, factory() as b:
        winner = a.get(Reservation, key)
        stale = b.get(Reservation, key)
        assert winner.version == stale.version == 1
        a.commit()
        b.commit()
        winner.status = ReservationStatus.SEATED
        a.commit()
        assert winner.version == 2
        stale.status = ReservationStatus.CANCELLED
        with pytest.raises(StaleDataError):
            b.commit()
        b.rollback()
    with factory() as check:
        final = check.get(Reservation, key)
        assert final.status == ReservationStatus.SEATED and final.version == 2
