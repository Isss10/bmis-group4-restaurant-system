"""Member7 HTTP contract test for reservation stale-version rejection."""

import secrets
from datetime import date, time

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.orm.exc import StaleDataError
from sqlalchemy.pool import StaticPool

import src.data.database as db
from src.application.reservation.models import Reservation, ReservationStatus
from src.common.security import hash_password
from src.data.model_discovery import import_all_models
from src.data.schema.membership import AuthPolicyLock, User
from src.presentation.api.main import create_app
from src.presentation.api.routers import reservation


def test_reservation_http_stale_version(settings, monkeypatch):
    import_all_models()

    engine = create_engine(
        "sqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )

    def reject_external_database(*args, **kwargs):
        raise AssertionError("External database connection prohibited")

    monkeypatch.setattr(db, "_build_engine", reject_external_database)
    monkeypatch.setattr(db, "_engine", engine)

    factory = sessionmaker(
        bind=engine,
        expire_on_commit=False,
        autoflush=False,
    )

    monkeypatch.setattr(db, "_session_factory", factory)

    try:
        db.Base.metadata.create_all(engine)

        password = secrets.token_urlsafe(24)
        hashed = hash_password(password)

        with factory.begin() as session:
            session.add(AuthPolicyLock(id=1))
            session.add_all(
                [
                    User(
                        id=1,
                        email_normalized="customer@example.com",
                        display_name="Test Customer",
                        password_hash=hashed,
                        role="customer",
                        is_active=True,
                        auth_version=1,
                    ),
                    User(
                        id=2,
                        email_normalized="waiter@example.com",
                        display_name="Test Waiter",
                        password_hash=hashed,
                        role="waiter",
                        is_active=True,
                        auth_version=1,
                    ),
                ]
            )

            row = Reservation(
                user_id="1",
                table_id=1,
                slot_date=date(2099, 1, 1),
                slot_start=time(19, 30),
                party_size=2,
                status=ReservationStatus.CONFIRMED,
            )

            session.add(row)
            session.flush()
            rid = row.id

        cfg = settings.model_copy(
            update={
                "environment": "testing",
                "jwt_secret_key": secrets.token_urlsafe(48),
                "rate_limit_enabled": False,
            }
        )

        app = create_app(cfg)
        app.state.membership_session_factory = factory

        with TestClient(
            app,
            base_url="https://testserver",
            raise_server_exceptions=False,
        ) as client:
            login = client.post(
                "/api/v1/auth/login",
                json={
                    "email": "waiter@example.com",
                    "password": password,
                },
                headers={"Origin": "http://localhost:5173"},
            )

            assert login.status_code == 200
            assert login.json()["code"] == 0

            token = login.json()["data"]["access_token"]
            headers = {"Authorization": f"Bearer {token}"}
            path = f"/api/v1/reservations/{rid}/status"

            first = client.patch(
                path,
                headers=headers,
                json={"status": "SEATED"},
            )

            assert first.status_code == 200, first.text
            assert first.json()["code"] == 0

            with factory() as session:
                current = session.get(Reservation, rid)
                assert current is not None
                assert current.status == ReservationStatus.SEATED
                assert current.version == 2

            def reject_stale(*args, **kwargs):
                raise StaleDataError("Controlled repository conflict")

            with monkeypatch.context() as patch:
                patch.setattr(
                    reservation.service.repository,
                    "update_status",
                    reject_stale,
                )

                response = client.patch(
                    path,
                    headers=headers,
                    json={"status": "COMPLETED"},
                )

            assert response.status_code == 409, response.text

            body = response.json()
            assert body["code"] == 20004
            assert body["data"] is None
            assert body["request_id"] == response.headers["X-Request-ID"]

            with factory() as session:
                final = session.get(Reservation, rid)
                assert final is not None
                assert final.status == ReservationStatus.SEATED
                assert final.version == 2

            print("Real waiter login: PASS")
            print("Normal reservation update: HTTP 200")
            print("Controlled stale update: HTTP 409 / 20004")
            print("Error envelope and request ID: PASS")
            print("Final database: SEATED, version=2")

    finally:
        engine.dispose()
