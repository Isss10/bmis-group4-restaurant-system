"""NFR-01 booking contention check on a fresh, disposable CI MySQL database."""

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
    password_hash = hash_password(password)
    emails = [f"booking-{secrets.token_hex(5)}@example.com" for _ in range(50)]
    with factory.begin() as session:
        for email in emails:
            session.add(
                User(
                    email_normalized=email,
                    display_name="Audit",
                    role="customer",
                    auth_version=1,
                    is_active=True,
                    password_hash=password_hash,
                )
            )
    # The isolated fixture models distinct customers behind TestClient's one IP.
    app = create_app(get_settings().model_copy(update={"rate_limit_enabled": False}))
    rounds = []
    first_date = datetime.now(UTC).date() + timedelta(days=1)
    slot_start = time(19, 30)
    gate = Barrier(len(emails))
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

        def book(token, slot):
            gate.wait(timeout=30)
            response = client.post(
                "/api/v1/reservations", json=slot, headers={"Authorization": f"Bearer {token}"}
            )
            return [response.status_code, response.json()["code"]]

        with ThreadPoolExecutor(max_workers=len(tokens)) as pool:
            for index in range(10):
                slot_date = first_date + timedelta(days=index)
                slot = {
                    "table_id": 1,
                    "slot_date": slot_date.isoformat(),
                    "slot_start": slot_start.isoformat(),
                    "party_size": 2,
                }
                futures = [pool.submit(book, token, slot) for token in tokens]
                replies = [future.result() for future in futures]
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
                rounds.append(
                    {
                        "date": slot_date.isoformat(),
                        "wins": sum(status in (200, 201) and code == 0 for status, code in replies),
                        "conflicts": replies.count([409, 20001]),
                        "active": rows,
                        "unexpected": [
                            pair
                            for pair in replies
                            if pair not in ([200, 0], [201, 0], [409, 20001])
                        ],
                    }
                )
    print(json.dumps({"rounds": rounds}))


if __name__ == "__main__":
    main()
