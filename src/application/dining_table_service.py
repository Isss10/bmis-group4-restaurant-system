"""Read available tables without confusing catalogue status with slot availability."""

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.data.models.dining_table import DiningTable


def list_available_dining_tables(db: Session) -> Sequence[DiningTable]:
    return db.scalars(
        select(DiningTable).where(DiningTable.status == "available").order_by(DiningTable.id)
    ).all()


def count_available_dining_tables(db: Session) -> int:
    return int(
        db.scalar(
            select(func.count()).select_from(DiningTable).where(DiningTable.status == "available")
        )
        or 0
    )
