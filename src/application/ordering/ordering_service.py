from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.application.membership.loyalty import LoyaltyService, OrderCompletedIn
from src.application.ordering.models import (
    ALLOWED_TRANSITIONS,
    OrderStatus,
    normalize_order_status,
)
from src.application.reservation.service import ReservationService
from src.common.audit import ACTION_ORDER_STATUS_CHANGED, record_audit
from src.common.errors import (
    ApiError,
    ErrorCode,
    illegal_transition,
    validation_failed,
)
from src.data.models.dish import Dish
from src.data.models.order import Order
from src.data.models.order_item import OrderItem
from src.data.schema.order_schema import OrderCreateSchema


class OrderingService:
    def __init__(self, db: Session):
        self.db = db

    async def submit_order(self, payload: OrderCreateSchema, *, user_id: str | None = None):
        if payload.reservation_id:
            if not user_id:
                raise ApiError(ErrorCode.CREDENTIALS_MISSING)
            svc = ReservationService()
            try:
                res = svc.get_reservation(payload.reservation_id, user_id=user_id)
            except Exception as e:
                raise ApiError(ErrorCode.RESOURCE_NOT_FOUND) from e

            if not ReservationService.is_active(res["status"]):
                raise ApiError(ErrorCode.ILLEGAL_STATUS_TRANSITION)

        total_price = Decimal("0.00")
        order_items = []

        for item in payload.items:
            dish = self.db.scalar(select(Dish).where(Dish.id == item.dish_id))
            if not dish:
                raise ValueError(f"Dish with id {item.dish_id} not found")

            item_total = Decimal(str(dish.price)) * item.quantity
            total_price += item_total

            if total_price >= Decimal("100000000"):
                raise validation_failed(message="Order total exceeds DECIMAL(10,2) capacity")

            order_items.append(OrderItem(dish_id=dish.id, quantity=item.quantity, price=dish.price))

        if not order_items:
            raise ValueError("Order must contain at least one item")

        new_order = Order(
            reservation_id=payload.reservation_id,
            user_id=user_id,
            customer_name=payload.customer_name,
            total_price=total_price,
            status="pending",
            created_at=datetime.now(UTC).replace(tzinfo=None),
            items=order_items,
        )

        self.db.add(new_order)
        self.db.commit()
        self.db.refresh(new_order)

        return new_order

    async def get_order_by_id(self, order_id: int):
        return self.db.scalar(select(Order).where(Order.id == order_id))

    async def list_all_orders(self):
        return list(self.db.scalars(select(Order)).all())

    async def has_ordered_dish(self, customer_id: str, dish_id: int) -> bool:
        query = (
            select(Order)
            .join(OrderItem)
            .where(
                Order.user_id == customer_id,
                Order.status == "COMPLETED",
                OrderItem.dish_id == dish_id,
            )
        )
        return self.db.scalar(query) is not None

    async def get_menu(self, category: str | None):
        query = select(Dish)
        if category:
            query = query.where(Dish.category == category)
        return list(self.db.scalars(query).all())

    def _staff_db(self) -> Session:
        return self.db

    def list_orders(self) -> list[dict[str, Any]]:
        db = self._staff_db()
        rows = db.scalars(select(Order).order_by(Order.id)).all()
        return [
            {
                "id": int(row.id),
                "customer_name": str(row.customer_name),
                "total_price": float(row.total_price),
                "status": normalize_order_status(str(row.status)).value,
                "created_at": row.created_at,
            }
            for row in rows
        ]

    def set_order_status(
        self,
        order_id: int,
        status: OrderStatus,
        *,
        actor_id: str,
        actor_role: str,
        request_id: str | None,
    ) -> dict[str, Any] | None:
        db = self._staff_db()
        row = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
        if row is None:
            return None
        current = normalize_order_status(str(row.status))
        if status not in ALLOWED_TRANSITIONS[current]:
            raise illegal_transition(f"{current.value} -> {status.value}")
        row.status = status.value
        # A09: the actor triple is already threaded through this call chain, so
        # the audit row costs nothing extra. Without it, PATCH
        # /api/v1/staff/orders/{id} changed state with no trail while the
        # loyalty points it awards *were* audited — the side effect recorded,
        # the cause not. Appended inside the caller's transaction, so an audit
        # failure rolls the status change back rather than logging a change
        # that never happened.
        record_audit(
            db,
            action=ACTION_ORDER_STATUS_CHANGED,
            entity_type="Order",
            entity_id=row.id,
            actor_id=actor_id,
            actor_role=actor_role,
            before={"status": current.value},
            after={"status": status.value},
            request_id=request_id,
        )
        db.flush()
        if status == OrderStatus.COMPLETED and row.user_id is not None:
            LoyaltyService(db).award_completed_order(
                OrderCompletedIn(user_id=row.user_id, paid_amount=Decimal(str(row.total_price))),
                order_id=str(row.id),
                actor_id=actor_id,
                actor_role=actor_role,
                request_id=request_id,
            )
        return {
            "id": int(row.id),
            "customer_name": str(row.customer_name),
            "total_price": float(row.total_price),
            "status": status.value,
            "created_at": row.created_at,
        }
