"""Independent two-client booking check on a fresh, disposable CI MySQL database."""

import json
import os
import re
import secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, time, timedelta
from threading import Barrier

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from src.application.reservation.models import Reservation
from src.common.config import get_settings
from src.common.security import hash_password
from src.data.database import get_session_factory
from src.data.schema.membership import User
from src.presentation.api.main import create_app


def main():
    safe_database = re.fullmatch(
        r"member4_audit(?:_[0-9a-f]{16})?", os.environ.get("APP_DB_NAME", "")
    )
    if (
        not safe_database
        or os.environ.get("APP_DB_HOST") != "127.0.0.1"
        or os.environ.get("APP_ENVIRONMENT") != "testing"
    ):
        raise SystemExit("Requires a dedicated local audit or CI test database")
    factory = get_session_factory()
    password = secrets.token_urlsafe(24)
    emails = [f"booking-{secrets.token_hex(5)}@example.com" for _ in range(2)]
    with factory.begin() as session:
        for email in emails:
            session.add(
                User(
                    email_normalized=email,
                    display_name="Audit",
                    role="customer",
                    auth_version=1,
                    is_active=True,
                    password_hash=hash_password(password),
                )
            )
    app = create_app(get_settings())
    slot_date = (datetime.now(UTC) + timedelta(days=1)).date()
    slot_start = time(16, 30)
    slot = {
        "table_id": 1,
        "slot_date": slot_date.isoformat(),
        "slot_start": slot_start.isoformat(),
        "party_size": 2,
    }
    gate = Barrier(2)
    with TestClient(app) as client:
        tokens = []
        for email in emails:
            res = client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": password},
                headers={"Origin": "http://localhost:5173"},
            )
            res.raise_for_status()
            tokens.append(res.json()["data"]["access_token"])

        def book(token):
            gate.wait(timeout=10)
            response = client.post(
                "/api/v1/reservations", json=slot, headers={"Authorization": f"Bearer {token}"}
            )
            return [response.status_code, response.json()["code"]]

        with ThreadPoolExecutor(max_workers=2) as pool:
            replies = list(pool.map(book, tokens))
        with factory() as session:
            rows = session.scalar(
                select(func.count())
                .select_from(Reservation)
                .where(
                    Reservation.table_id == slot["table_id"],
                    Reservation.slot_date == slot_date,
                    Reservation.slot_start == slot_start,
                    Reservation.active_slot_key.is_not(None),
                )
            )
    wins = sum(status in (200, 201) and code == 0 for status, code in replies)
    print(
        json.dumps(
            {
                "http_and_business_codes": replies,
                "persisted_rows": rows,
                "one_winner": wins == 1 and [409, 20001] in replies and rows == 1,
            }
        )
    )


if __name__ == "__main__":
    main()
