"""Add synthetic restaurant history to a migrated, non-production demo database."""

from __future__ import annotations

import argparse
import secrets
import sys
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from random import Random

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.application.reservation.models import Reservation, ReservationStatus
from src.application.review.service import M_PARAMETER
from src.common.audit import AuditLog, record_audit
from src.common.config import get_settings
from src.common.security import hash_password
from src.data.database import session_scope
from src.data.models import Dish, Order, OrderItem
from src.data.models.dining_table import DiningTable
from src.data.schema.membership import User
from src.data.schema.review import DishRatingStats, Review, ReviewModeration

BATCH = "restaurant-demo-v1"
MENU = {
    "Starters": "Garlic Bread|Spring Rolls|Hummus|Bruschetta|Corn Fritters|"
    "Dumplings|Edamame|Samosas|Calamari|Tofu Bites",
    "Mains": "Roast Chicken|Grilled Salmon|Beef Stew|Lamb Curry|"
    "Mushroom Risotto|Prawn Pasta|Mapo Tofu|Pork Cutlet|Sea Bass|Duck Breast",
    "Rice & Noodles": "Egg Fried Rice|Beef Noodles|Pad Thai|Chicken Rice|"
    "Udon|Seafood Rice|Ramen|Soba|Laksa|Vegetable Pilaf",
    "Desserts": "Apple Pie|Brownie|Mango Pudding|Tiramisu|Lemon Tart|"
    "Cheesecake|Gelato|Fruit Salad|Rice Pudding|Carrot Cake",
    "Drinks": "Jasmine Tea|Lemonade|Cold Brew|Orange Juice|Iced Tea|"
    "Sparkling Water|Latte|Mint Tea|Mango Smoothie|Apple Juice",
}


def _catalogue(db: Session) -> tuple[list[DiningTable], list[Dish], list[User]]:
    tables = [
        DiningTable(
            table_no=f"D{i + 1:02d}",
            zone=("Main", "Terrace", "Garden", "Private")[i // 5],
            seats=(2, 4, 4, 6, 8)[i % 5],
            status="occupied" if i == 0 else "available",
        )
        for i in range(20)
    ]
    dishes = [
        Dish(name=name, category=category, price=Decimal(350 + group * 120 + i * 85) / 100)
        for group, (category, names) in enumerate(MENU.items())
        for i, name in enumerate(names.split("|"))
    ]
    # Disabled fixture owners have no distributed login credential.
    unused_hash = hash_password(secrets.token_urlsafe(32))
    customers = [
        User(
            display_name=f"Demo Guest {i:03d}",
            email_normalized=f"m8-guest-{i:03d}@example.com",
            password_hash=unused_hash,
            role="customer",
            is_active=False,
        )
        for i in range(1, 101)
    ]
    if (
        db.scalar(
            select(DiningTable.id).where(DiningTable.table_no.in_([t.table_no for t in tables]))
        )
        or db.scalar(select(Dish.id).where(Dish.name.in_([d.name for d in dishes])))
        or db.scalar(
            select(User.id).where(
                User.email_normalized.in_([u.email_normalized for u in customers])
            )
        )
    ):
        raise ValueError("Demo names already in use. Choose a separate demo database.")
    db.add_all([*tables, *dishes, *customers])
    db.flush()
    return tables, dishes, customers


def _reviews(db: Session, orders: list[Order]) -> None:
    reviews = []
    for i, order in enumerate(orders[:200]):
        posted = order.created_at + timedelta(hours=1)
        review = Review(
            customer_id=int(order.user_id),
            dish_id=order.items[0].dish_id,
            order_id=order.id,
            rating=(5, 4, 3, 4, 5, 2, 4)[i % 7],
            content="Synthetic dining feedback",
            created_at=posted,
            updated_at=posted,
            moderation=ReviewModeration(
                status="approved", moderated_at=posted, created_at=posted, updated_at=posted
            ),
        )
        reviews.append(review)
    db.add_all(reviews)
    db.flush()
    # The live moderation helper commits on each call. Stage the demo scores
    # in this transaction instead, using the same Bayesian prior.

    mean = float(
        db.scalar(
            select(func.avg(Review.rating))
            .join(Review.moderation)
            .where(ReviewModeration.status == "approved")
        )
    )
    totals: dict[int, int] = {}
    for review in reviews:
        totals[review.dish_id] = totals.get(review.dish_id, 0) + review.rating
    for dish_id, total in totals.items():
        count = sum(r.dish_id == dish_id for r in reviews)
        db.add(
            DishRatingStats(
                dish_id=dish_id,
                review_count=count,
                global_mean=round(mean, 4),
                bayesian_score=round((total + M_PARAMETER * mean) / (count + M_PARAMETER), 4),
            )
        )


def seed_demo(db: Session, today: date) -> dict[str, int]:
    """Insert one dated batch. The caller owns commit/rollback."""
    if get_settings().is_production:
        raise ValueError("Demo data is disabled in production.")
    if db.scalar(
        select(AuditLog.id).where(AuditLog.action == "demo.seed", AuditLog.entity_id == BATCH)
    ):
        return {}
    # The first-admin command refuses to run once any customer exists.
    if not db.scalar(select(User.id).where(User.role == "admin", User.is_active.is_(True))):
        raise ValueError(
            "Bootstrap an administrator first: "
            "python scripts/bootstrap_admin.py --email admin@example.com"
        )
    tables, dishes, customers = _catalogue(db)
    rng = Random(1213)  # noqa: S311 - repeatable synthetic menu choices
    visits = []
    used: dict[date, int] = {}
    for i in range(500):
        # A rotating lunch/dinner grid gives each day several distinct seatings.
        day = today - timedelta(days=89 - i % 90)
        start = time(rng.choice([11, 12, 12, 13, 14, 17, 18, 18, 19, 19, 20]), rng.choice([0, 30]))
        # Shift some Friday lunches to Saturday and some Mondays to Sunday.
        if 270 <= i < 450 and day < today and day.weekday() in (0, 4):
            day += timedelta(days=1 if day.weekday() == 4 else -1)
        state = ReservationStatus.COMPLETED
        if 480 <= i < 499:
            state = ReservationStatus.NO_SHOW
            day = today - timedelta(days=1 + (i - 480) * 4)
        elif i == 499:
            state = ReservationStatus.SEATED
            day, start = today, time(12)
        offset = used.get(day, 0)
        used[day] = offset + 1
        table = (
            tables[0]
            if state is ReservationStatus.SEATED
            else tables[1 + (day.toordinal() + offset) % 19]
        )
        slot = datetime.combine(day, start)
        visits.append(
            Reservation(
                table_id=table.id,
                user_id=str(customers[i % 100].id),
                slot_date=day,
                slot_start=start,
                party_size=min(table.seats, rng.randint(2, 6)),
                status=state,
                created_at=slot - timedelta(days=1),
                updated_at=slot,
            )
        )
    db.add_all(visits)
    db.flush()
    names = {str(user.id): user.display_name for user in customers}
    orders = []
    # Twenty parties place a second order. No-show and seated visits have no sales.
    for i, visit in enumerate(visits[:480] + visits[:20]):
        dish = dishes[(i + 7 * (i // 50)) % 50]
        quantity = rng.randint(1, visit.party_size)
        orders.append(
            Order(
                user_id=visit.user_id,
                reservation_id=visit.id,
                customer_name=names[visit.user_id],
                status="COMPLETED",
                total_price=dish.price * quantity,
                created_at=datetime.combine(visit.slot_date, visit.slot_start)
                + timedelta(minutes=10 if i < 480 else 35),
                items=[OrderItem(dish_id=dish.id, price=dish.price, quantity=quantity)],
            )
        )
    db.add_all(orders)
    db.flush()
    _reviews(db, orders)
    counts = {
        "tables": len(tables),
        "dishes": len(dishes),
        "customers": len(customers),
        "reservations": len(visits),
        "orders": len(orders),
        "reviews": 200,
    }
    record_audit(
        db,
        action="demo.seed",
        entity_type="demo",
        entity_id=BATCH,
        after={**counts, "through": today.isoformat()},
    )
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="commit the batch (default: dry run)")
    args = parser.parse_args()
    today = datetime.now(UTC).date()
    try:
        with session_scope() as db:
            counts = seed_demo(db, today)
            if not args.apply:
                db.rollback()
    except ValueError as exc:
        parser.error(str(exc))
    if not counts:
        print("Already seeded. No changes.")
    else:
        print(
            "Committed" if args.apply else "Dry run, rolled back",
            get_settings().db_name,
            today,
            counts,
        )


if __name__ == "__main__":
    main()
