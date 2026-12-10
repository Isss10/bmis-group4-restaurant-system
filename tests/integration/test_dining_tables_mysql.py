"""Exercise M8 through real Alembic DDL on an isolated MySQL schema."""

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import MetaData, inspect, select, text
from tests.member4_mysql import isolated_schema

from src.application.analytics.service import _get_effective_dining_tables
from src.application.dining_table_service import count_available_dining_tables
from src.data.database import get_engine, get_session_factory
from src.data.dining_table_seed import seed_dining_tables
from src.data.models.dining_table import DiningTable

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
