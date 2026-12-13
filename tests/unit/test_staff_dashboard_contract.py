"""Static contract guard for the M3 staff back-office page (DDL #6).

Acceptance for task #6 is "staff reservation list / confirmation / order flow
with no mock data". These checks keep that property enforced in CI without a
browser: the page must mount in App.vue, call the four real staff endpoints
with a bearer token, carry no hard-coded rows, use the frozen uppercase
vocabulary, and offer exactly the transitions the backend state machines allow.
"""

from __future__ import annotations

import re
from pathlib import Path

from src.application.ordering.models import ALLOWED_TRANSITIONS as ORDER_ALLOWED
from src.application.reservation.service import ReservationService

FRONTEND_SRC = Path(__file__).resolve().parents[2] / "frontend" / "src"
COMPONENT = FRONTEND_SRC / "components" / "StaffDashboard.vue"
APP = FRONTEND_SRC / "App.vue"

RESERVATION_STATES = (
    "HELD",
    "CONFIRMED",
    "SEATED",
    "COMPLETED",
    "CANCELLED",
    "NO_SHOW",
    "EXPIRED",
)
ORDER_STATES = ("PENDING", "ACCEPTED", "PREPARING", "SERVED", "COMPLETED", "CANCELLED")


def _component_source() -> str:
    assert COMPONENT.is_file(), f"missing staff page: {COMPONENT}"
    return COMPONENT.read_text(encoding="utf-8")


def _js_transition_table(source: str, const_name: str) -> dict[str, set[str]]:
    """Extract one of the page's ``KEY: ['TARGET', ...]`` tables as plain data."""
    block = re.search(rf"const {const_name}[^=]*= \{{(.*?)\n\}}", source, re.S)
    assert block is not None, f"missing transition table {const_name}"
    table: dict[str, set[str]] = {}
    for line in block.group(1).splitlines():
        entry = re.match(r"\s*([A-Z_]+): \[(.*?)\],?\s*$", line)
        if entry is None:
            continue
        table[entry.group(1)] = set(re.findall(r"'([A-Z_]+)'", entry.group(2)))
    return table


def test_staff_page_is_mounted_in_app() -> None:
    app = APP.read_text(encoding="utf-8")
    assert "StaffDashboard" in app, "staff page is not imported in App.vue"
    assert "'staff'" in app, "staff tab is not registered in App.vue"


def test_staff_page_calls_all_four_real_endpoints() -> None:
    source = _component_source()
    assert "call('get', '/api/v1/staff/reservations')" in source
    assert "call('get', '/api/v1/staff/orders')" in source
    assert "call('patch', `/api/v1/staff/reservations/${id}`" in source
    assert "call('patch', `/api/v1/staff/orders/${id}`" in source
    assert "/api/v1/auth/login" in source, "staff sign-in endpoint missing"
    assert "Bearer" in source and "Authorization" in source, "bearer token missing"


def test_staff_page_contains_no_hardcoded_data() -> None:
    source = _component_source().lower()
    for forbidden in ("mock", "dummy", "fake", "placeholder", "sample data"):
        assert forbidden not in source, f"staff page contains hard-coded data: {forbidden!r}"


def test_staff_page_uses_only_uppercase_status_values() -> None:
    source = _component_source()
    for state in (*RESERVATION_STATES, *ORDER_STATES):
        assert state in source, f"uppercase status {state} missing from staff page"
    lowercase = re.findall(
        r"['\"](held|confirmed|seated|completed|cancelled|no_show|expired"
        r"|pending|accepted|preparing|served)['\"]",
        source,
    )
    assert lowercase == [], f"lowercase status literals found: {lowercase}"


def test_staff_page_transitions_match_backend_state_machines() -> None:
    source = _component_source()
    backend_reservations = {
        key.value: {value.value for value in values}
        for key, values in ReservationService.ALLOWED_TRANSITIONS.items()
    }
    backend_orders = {
        key.value: {value.value for value in values} for key, values in ORDER_ALLOWED.items()
    }
    assert _js_transition_table(source, "RESERVATION_TRANSITIONS") == backend_reservations
    assert _js_transition_table(source, "ORDER_TRANSITIONS") == backend_orders
