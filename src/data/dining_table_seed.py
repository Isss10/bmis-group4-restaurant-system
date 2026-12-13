"""Load the five M8 demonstration tables; existing rows are preserved."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.data.database import session_scope
from src.data.models.dining_table import DiningTable

DEMO_TABLES = (
    ("A01", "main", 2, "available"),
    ("A02", "main", 4, "available"),
    ("B01", "terrace", 6, "available"),
    ("B02", "terrace", 8, "occupied"),
    ("C01", "private", 10, "inactive"),
)


def seed_dining_tables(db: Session) -> int:
    existing = set(db.scalars(select(DiningTable.table_no)).all())
    inserted = 0
    for table_no, zone, seats, status in DEMO_TABLES:
        if table_no not in existing:
            db.add(DiningTable(table_no=table_no, zone=zone, seats=seats, status=status))
            inserted += 1
    db.flush()
    return inserted


def main() -> None:
    with session_scope() as db:
        inserted = seed_dining_tables(db)
    print(f"Inserted {inserted} dining table(s).")


if __name__ == "__main__":
    main()
