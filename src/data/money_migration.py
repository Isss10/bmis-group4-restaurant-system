"""DB-03 preflight: recover cents only when a stored float identifies them uniquely."""

from __future__ import annotations

import argparse
import hashlib
import json
import struct
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import Float, Numeric, column, inspect, literal_column, select
from sqlalchemy import table as sql_table
from sqlalchemy.engine import Connection

from src.data.database import get_engine

MONEY_COLUMNS = (("dishes", "price"), ("orders", "total_price"), ("order_items", "price"))
CENT = Decimal("0.01")
MAX_MONEY = Decimal("99999999.99")


def recover_cents(value: Decimal, bits: int | None) -> Decimal:
    """Reject sub-cent data and floats that could represent two different cent amounts."""
    if not value.is_finite() or value < 0 or value > MAX_MONEY:
        raise ValueError("amount is non-finite, negative or outside DECIMAL(10,2)")
    cents = value.quantize(CENT, rounding=ROUND_HALF_UP)
    if bits is None:
        if value != cents:
            raise ValueError("decimal amount has sub-cent precision")
        return cents

    def encoded(amount: Decimal) -> bytes:
        return struct.pack("!f" if bits == 32 else "!d", float(amount))

    stored = encoded(value)
    if encoded(cents) != stored:
        raise ValueError("stored value is not the representation of a cent amount")
    if any(encoded(cents + delta) == stored for delta in (-CENT, CENT)):
        raise ValueError("float cannot distinguish adjacent cent amounts; original source required")
    return cents


def inspect_money(connection: Connection) -> dict[str, Any]:
    """Read actual storage, never the ORM's rounding of an unmigrated FLOAT column."""
    inspector = inspect(connection)
    result: dict[str, Any] = {"columns": [], "issues": []}
    for table, name in MONEY_COLUMNS:
        columns = {column["name"]: column for column in inspector.get_columns(table)}
        storage = columns[name]["type"]
        is_float = isinstance(storage, Float)
        if is_float:
            bits = 32 if connection.dialect.name == "mysql" and str(storage) == "FLOAT" else 64
        elif isinstance(storage, Numeric):
            bits = None
        else:
            raise ValueError(f"Unsupported money storage: {table}.{name} {storage}")
        # MySQL's text protocol shortens a FLOAT's displayed value. Adding a
        # DOUBLE literal exposes its stored binary value rather than that display.
        source = sql_table(table, column("id"), column(name))
        amount = source.c[name] + literal_column("0e0") if is_float else source.c[name]
        rows = connection.execute(select(source.c.id, amount).order_by(source.c.id))
        plan: dict[str, Any] = {
            "table": table,
            "column": name,
            "storage": str(storage),
            "needs_conversion": is_float,
            "rows": [],
        }
        total = Decimal(0)
        converted_total = Decimal(0)
        for row_id, raw in rows:
            value = (
                Decimal.from_float(raw)
                if is_float and isinstance(raw, float)
                else Decimal(str(raw))
            )
            entry = {"id": row_id, "source": str(value), "target": None}
            try:
                converted = recover_cents(value, bits)
            except ValueError as exc:
                result["issues"].append(
                    {"table": table, "column": name, "id": row_id, "reason": str(exc)}
                )
            else:
                entry["target"] = str(converted)
                converted_total += converted
            total += value
            plan["rows"].append(entry)
        plan["source_total"] = str(total)
        plan["target_total"] = str(converted_total)
        result["columns"].append(plan)
    payload = json.dumps(result["columns"], sort_keys=True, ensure_ascii=True)
    result["sha256"] = hashlib.sha256(payload.encode()).hexdigest()
    return result


def require_recoverable(report: dict[str, Any]) -> None:
    if report["issues"]:
        details = "; ".join(
            f"{row['table']}.{row['column']} id={row['id']}: {row['reason']}"
            for row in report["issues"][:10]
        )
        raise ValueError(f"DB-03 preflight blocked before DDL: {details}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Save the read-only preflight report locally")
    args = parser.parse_args()
    with get_engine().connect() as connection:
        report = inspect_money(connection)
    rendered = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    else:
        print(rendered)
    return 1 if report["issues"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
