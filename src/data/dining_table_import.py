"""Import a local UTF-8 CSV catalogue while preserving referenced table IDs."""

import argparse
import csv
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from src.data.database import get_session_factory
from src.data.models.dining_table import DiningTable


class TableRow(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: int = Field(gt=0)
    table_no: str = Field(min_length=1, max_length=20)
    zone: str | None = Field(default=None, max_length=50)
    seats: int = Field(gt=0)
    status: Literal["available", "occupied", "inactive"] = "available"


def import_dining_tables(db: Session, path: Path) -> int:
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if not {"id", "table_no", "seats"}.issubset(reader.fieldnames or []):
            raise ValueError("CSV requires id, table_no and seats columns")
        rows = [TableRow.model_validate(row) for row in reader]
    ids = [row.id for row in rows]
    numbers = [row.table_no for row in rows]
    if len(set(ids)) != len(ids) or len(set(numbers)) != len(numbers):
        raise ValueError("CSV contains duplicate id or table_no values")

    inserted = 0
    for row in rows:
        values = row.model_dump()
        values["zone"] = row.zone or None
        existing = db.scalars(
            select(DiningTable).where(
                or_(DiningTable.id == row.id, DiningTable.table_no == row.table_no)
            )
        ).all()
        if existing:
            if len(existing) != 1 or any(
                getattr(existing[0], key) != value for key, value in values.items()
            ):
                raise ValueError(f"Existing table conflicts with CSV row id={row.id}")
        else:
            db.add(DiningTable(**values))
            inserted += 1
    db.flush()
    return inserted


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_file", type=Path)
    parser.add_argument("--apply", action="store_true", help="Commit; default is dry-run")
    args = parser.parse_args()
    with get_session_factory()() as db:
        inserted = import_dining_tables(db, args.csv_file)
        if args.apply:
            db.commit()
        else:
            db.rollback()
    print(f"{'Imported' if args.apply else 'Dry-run rolled back'}: {inserted} table(s).")


if __name__ == "__main__":
    main()
