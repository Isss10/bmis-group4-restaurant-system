"""Member7 acceptance: optimistic locking and stale-version errors."""

from datetime import date, time

import pytest
from sqlalchemy import URL, create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.orm.exc import StaleDataError

from src.application.reservation.models import Reservation, ReservationStatus
from src.application.reservation.service import ReservationService
from src.common.errors import ApiError, ErrorCode


def test_two_sessions_reject_lost_update(tmp_path):
    engine = create_engine(URL.create("sqlite", database=str(tmp_path / "member7.sqlite")))
    try:
        Reservation.__table__.create(engine)
        factory = sessionmaker(bind=engine, expire_on_commit=False)

        with factory.begin() as seed:
            row = Reservation(
                user_id="member7-test",
                table_id=1,
                slot_date=date(2099, 1, 1),
                slot_start=time(19, 30),
                party_size=2,
                status=ReservationStatus.CONFIRMED,
            )
            seed.add(row)
            seed.flush()
            reservation_id = row.id

        with factory() as a, factory() as b:
            first = a.get(Reservation, reservation_id)
            stale = b.get(Reservation, reservation_id)

            assert first is not None
            assert stale is not None
            assert first.version == stale.version == 1

            a.commit()
            b.commit()

            first.status = ReservationStatus.SEATED
            a.commit()

            assert first.version == 2

            stale.status = ReservationStatus.CANCELLED
            with pytest.raises(StaleDataError):
                b.commit()
            b.rollback()

        with factory() as check:
            final = check.get(Reservation, reservation_id)
            assert final is not None
            assert final.status == ReservationStatus.SEATED
            assert final.version == 2

        print("Two stale snapshots: version=1")
        print("Winner: SEATED, version=2")
        print("Loser: StaleDataError")
        print("Final database: SEATED, version=2")

    finally:
        engine.dispose()


def test_service_maps_stale_version_to_20004(monkeypatch):
    service = ReservationService()

    def reject_stale(*args, **kwargs):
        raise StaleDataError("Controlled stale-version test")

    monkeypatch.setattr(service.repository, "update_status", reject_stale)

    with pytest.raises(ApiError) as caught:
        service.set_reservation_status(1, ReservationStatus.SEATED)

    assert caught.value.code == ErrorCode.STALE_VERSION
    assert int(caught.value.code) == 20004
    assert caught.value.http_status == 409

    print("Service stale-version mapping: HTTP 409 / 20004")
