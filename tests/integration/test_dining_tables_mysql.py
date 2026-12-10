"""Exercise M8 through real Alembic DDL on an isolated MySQL schema."""

import secrets
from datetime import date, time

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import MetaData, inspect, select, text
from tests.member4_mysql import isolated_schema

from src.application.analytics.service import _get_effective_dining_tables
from src.application.dining_table_service import count_available_dining_tables
from src.application.membership.service import MembershipService
from src.application.reservation.models import Reservation, ReservationStatus
from src.common.config import get_settings
from src.data.database import get_engine, get_session_factory
from src.data.dining_table_seed import seed_dining_tables
from src.data.models.dining_table import DiningTable
from src.data.repository.membership import MembershipRepository
from src.presentation.api.main import create_app

pytestmark = pytest.mark.integration


def test_dining_migration_seed_analytics_and_targeted_rollback():
    with isolated_schema():
        engine = get_engine()
        assert "dining_tables" in inspect(engine).get_table_names()
        with get_session_factory()() as db:
            assert seed_dining_tables(db) == 5
            db.commit()
            assert seed_dining_tables(db) == 0
            db.commit()
            assert count_available_dining_tables(db) == 3
            assert len(_get_effective_dining_tables(db)) == 4
            db.execute(text("INSERT INTO dining_tables (table_no, seats) VALUES ('N01', 3)"))
            db.commit()
            row = db.scalar(select(DiningTable).where(DiningTable.table_no == "N01"))
            assert row.status == "available" and row.zone is None
            for table_id in (1, 2):
                db.add(
                    Reservation(
                        user_id="m8",
                        table_id=table_id,
                        slot_date=date(2099, 12, 1),
                        slot_start=time(19, 0),
                        party_size=2,
                        status=ReservationStatus.COMPLETED,
                    )
                )
            db.commit()

        password = secrets.token_urlsafe(24)
        with get_session_factory()() as db:
            MembershipService(MembershipRepository(db), get_settings()).bootstrap_admin(
                "m8@example.com", password, "M8 acceptance"
            )
        with TestClient(create_app()) as client:
            login = client.post(
                "/api/v1/membership/login",
                json={"email": "m8@example.com", "password": password},
            )
            assert login.status_code == 200, login.json()
            headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}
            available = client.get("/api/v1/dining-tables/available-count", headers=headers)
            assert available.status_code == 200
            assert available.json()["data"] == {"available_count": 4}
            capacity = client.get("/api/v1/analytics/table-capacity-by-zone", headers=headers)
            assert capacity.status_code == 200
            assert capacity.json()["data"] == [
                {"zone": "UNASSIGNED", "table_count": 1, "total_seats": 3},
                {"zone": "main", "table_count": 2, "total_seats": 6},
                {"zone": "terrace", "table_count": 2, "total_seats": 14},
            ]
            turnover = client.get(
                "/api/v1/analytics/table-turnover",
                params={"start_date": "2099-12-01", "end_date": "2099-12-01"},
                headers=headers,
            )
            assert turnover.status_code == 200
            assert turnover.json()["data"] == [
                {"date": "2099-12-01", "turnover": 0.4, "seatings": 2}
            ]

        # TestClient shutdown disposes the process engine; acquire a fresh one.
        engine = get_engine()

        metadata = MetaData(naming_convention=DiningTable.metadata.naming_convention)
        DiningTable.__table__.to_metadata(metadata)
        with engine.connect() as connection:
            context = MigrationContext.configure(
                connection,
                opts={
                    "compare_type": True,
                    "compare_server_default": True,
                    "include_object": lambda obj, name, kind, reflected, compared: (
                        kind != "table" or name == "dining_tables"
                    ),
                },
            )
            assert compare_metadata(context, metadata) == []

        config = Config("alembic.ini")
        before = set(inspect(engine).get_table_names())
        command.downgrade(config, "e72085d06f5b")
        assert set(inspect(engine).get_table_names()) == before - {"dining_tables"}
        command.upgrade(config, "head")
        assert set(inspect(engine).get_table_names()) == before
        with get_session_factory()() as db:
            assert count_available_dining_tables(db) == 0
