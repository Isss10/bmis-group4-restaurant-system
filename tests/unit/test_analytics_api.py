"""API-level tests for Manager Dashboard authorization and date validation."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.common.security import Role, create_access_token
from src.data.database import get_db
from src.presentation.api.routers import analytics as analytics_router

ANALYTICS_PATHS = (
    "/api/v1/analytics/summary",
    "/api/v1/analytics/revenue",
    "/api/v1/analytics/table-capacity-by-zone",
    "/api/v1/analytics/table-turnover",
    "/api/v1/analytics/demand-heatmap",
    "/api/v1/analytics/no-show-rate",
)


@pytest.fixture
def analytics_client(client: TestClient):
    """Keep analytics API tests independent of a live database."""
    client.app.dependency_overrides[get_db] = lambda: None
    previous_validator = getattr(client.app.state, "auth_validator", None)
    client.app.state.auth_validator = None
    yield client
    client.app.dependency_overrides.pop(get_db, None)
    client.app.state.auth_validator = previous_validator


@pytest.fixture
def analytics_auth_headers(analytics_client: TestClient):
    """Create tokens with the same test settings as the application."""

    def build(role: Role) -> dict[str, str]:
        token = create_access_token(
            user_id="801",
            role=role,
            settings=analytics_client.app.state.settings,
        ).access_token
        return {"Authorization": f"Bearer {token}"}

    return build


@pytest.fixture
def mock_analytics_services(monkeypatch: pytest.MonkeyPatch) -> None:
    """Replace database-backed analytics functions with predictable results."""
    monkeypatch.setattr(
        analytics_router,
        "get_summary",
        lambda *_args: {
            "total_revenue": 0.0,
            "total_orders": 0,
            "avg_turnover": None,
            "noshow_rate": None,
            "availability": {
                "revenue": True,
                "orders": True,
                "table_turnover": False,
                "demand_heatmap": True,
                "no_show_rate": True,
            },
        },
    )
    monkeypatch.setattr(analytics_router, "get_revenue", lambda *_args: [])
    monkeypatch.setattr(analytics_router, "get_table_capacity_by_zone", lambda *_args: [])
    monkeypatch.setattr(analytics_router, "get_table_turnover", lambda *_args: [])
    monkeypatch.setattr(analytics_router, "get_demand_heatmap", lambda *_args: [])
    monkeypatch.setattr(
        analytics_router,
        "get_noshow_rate",
        lambda *_args: {
            "total_reservations": 0,
            "noshow_count": 0,
            "noshow_rate": None,
            "data_available": True,
        },
    )


@pytest.mark.parametrize("path", ANALYTICS_PATHS)
def test_analytics_endpoints_reject_anonymous_requests(
    analytics_client: TestClient, path: str
) -> None:
    response = analytics_client.get(path)

    assert response.status_code == 401
    assert response.headers.get("WWW-Authenticate") == "Bearer"


@pytest.mark.parametrize("role", [Role.CUSTOMER, Role.WAITER])
@pytest.mark.parametrize("path", ANALYTICS_PATHS)
def test_analytics_endpoints_reject_non_manager_roles(
    analytics_client: TestClient,
    analytics_auth_headers,
    role: Role,
    path: str,
) -> None:
    response = analytics_client.get(path, headers=analytics_auth_headers(role))

    assert response.status_code == 403


@pytest.mark.parametrize("role", [Role.MANAGER, Role.ADMIN])
@pytest.mark.parametrize("path", ANALYTICS_PATHS)
def test_analytics_endpoints_allow_manager_and_admin(
    analytics_client: TestClient,
    analytics_auth_headers,
    mock_analytics_services: None,
    role: Role,
    path: str,
) -> None:
    response = analytics_client.get(
        path,
        headers=analytics_auth_headers(role),
        params={"start_date": "2026-12-01", "end_date": "2026-12-02"},
    )

    body = response.json()
    assert response.status_code == 200
    assert body["code"] == 0
    assert body["message"]
    assert set(body) == {"code", "message", "data", "request_id", "timestamp"}

    expected_data = {
        "/api/v1/analytics/summary": {
            "total_revenue": 0.0,
            "total_orders": 0,
            "avg_turnover": None,
            "noshow_rate": None,
            "availability": {
                "revenue": True,
                "orders": True,
                "table_turnover": False,
                "demand_heatmap": True,
                "no_show_rate": True,
            },
        },
        "/api/v1/analytics/revenue": [],
        "/api/v1/analytics/table-capacity-by-zone": [],
        "/api/v1/analytics/table-turnover": [],
        "/api/v1/analytics/demand-heatmap": [],
        "/api/v1/analytics/no-show-rate": {
            "total_reservations": 0,
            "noshow_count": 0,
            "noshow_rate": None,
            "data_available": True,
        },
    }
    assert body["data"] == expected_data[path]


@pytest.mark.parametrize("path", ANALYTICS_PATHS)
def test_analytics_endpoints_reject_reversed_date_ranges(
    analytics_client: TestClient,
    analytics_auth_headers,
    path: str,
) -> None:
    response = analytics_client.get(
        path,
        headers=analytics_auth_headers(Role.MANAGER),
        params={"start_date": "2026-12-03", "end_date": "2026-12-01"},
    )

    assert response.status_code == 422


@pytest.mark.parametrize("path", ANALYTICS_PATHS)
def test_analytics_endpoints_reject_date_ranges_over_366_days(
    analytics_client: TestClient,
    analytics_auth_headers,
    path: str,
) -> None:
    response = analytics_client.get(
        path,
        headers=analytics_auth_headers(Role.MANAGER),
        params={"start_date": "2025-01-01", "end_date": "2026-01-02"},
    )

    assert response.status_code == 422
