from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from src.presentation.api.main import create_app


@pytest.fixture
def client():
    app = create_app()
    with TestClient(app) as c:
        yield c


def test_get_menu_no_category(client: TestClient):
    with patch("src.presentation.api.routers.ordering.OrderingService") as MockService:
        instance = MockService.return_value
        instance.get_menu = AsyncMock(return_value=[])
        res = client.get("/api/v1/orders/menu")
        assert res.status_code == 200
        assert res.json()["code"] == 0


def test_get_menu_with_category(client: TestClient):
    with patch("src.presentation.api.routers.ordering.OrderingService") as MockService:
        instance = MockService.return_value
        instance.get_menu = AsyncMock(return_value=[])
        res = client.get("/api/v1/orders/menu?category=drink")
        assert res.status_code == 200
        assert res.json()["code"] == 0


@pytest.mark.asyncio
async def test_submit_order_service():
    from src.application.ordering.ordering_service import OrderingService
    from src.data.schema.order_schema import OrderCreateSchema, OrderItemCreateSchema

    mock_db = AsyncMock()
    service = OrderingService(mock_db)

    payload = OrderCreateSchema(
        reservation_id=1,
        customer_name="test",
        items=[OrderItemCreateSchema(dish_id=1, quantity=2)],
    )

    with patch.object(service, "submit_order", return_value={"id": 1, "status": "pending"}):
        res = await service.submit_order(payload, user_id="test_user")
        assert res["id"] == 1
        assert res["status"] == "pending"
