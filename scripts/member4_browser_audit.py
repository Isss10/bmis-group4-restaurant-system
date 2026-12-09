# ruff: noqa: S101
"""Exercise the production Vue bundle and FastAPI on loopback using headless Chrome."""

import json
import os
import secrets
import socket
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Thread

import uvicorn
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright
from scripts.member4_system_audit import (
    AuthPolicyLock,
    Dish,
    MembershipTier,
    StaticPool,
    User,
    create_app,
    create_engine,
    db,
    get_settings,
    hash_password,
    import_all_models,
    sessionmaker,
)
from sqlalchemy import select

from src.data.models.order import Order


def post(context, origin, path, data, token=None):
    headers = {"Origin": "http://localhost:5173"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    response = context.post(origin + "/api/v1/" + path, headers=headers, data=data)
    if not (response.ok):
        raise AssertionError((path, response.status))
    body = response.json()
    if not (body["code"] == 0):
        raise AssertionError((path, body["code"]))
    return body["data"]


def verify_loyalty(context, origin, manager, customer, order_id):
    now = datetime.now(UTC)
    created = post(
        context,
        origin,
        "membership/coupons",
        {
            "code": "AUDIT10",
            "name": "Audit discount",
            "discount_type": "PERCENT",
            "discount_value": "10",
            "min_spend": "0.00",
            "stacking": "STACKABLE",
            "valid_from": (now - timedelta(days=1)).isoformat(),
            "valid_until": (now + timedelta(days=2)).isoformat(),
        },
        manager,
    )
    issued = post(
        context,
        origin,
        "membership/coupons/issue",
        {"coupon_id": created["id"], "user_id": "1"},
        manager,
    )
    quote = {"order_subtotal": "25.00", "user_coupon_ids": [issued["user_coupon_id"]]}
    price = post(context, origin, "membership/coupons/quote", quote, customer)
    if not (price["payable_total"] == "22.50"):
        raise AssertionError('price["payable_total"] == "22.50"')
    payload = dict(quote, order_id=str(order_id))
    for replay in (False, True):
        result = post(context, origin, "membership/coupons/redeem", payload, customer)
        if not (result["duplicate"] is replay and result["payable_total"] == "22.50"):
            raise AssertionError(
                'result["duplicate"] is replay and result["payable_total"] == "22.50"'
            )
    post(
        context,
        origin,
        "membership/admin/points/adjust",
        {"user_id": "1", "points": 10, "reason": "Audit credit", "idempotency_key": "audit-credit"},
        manager,
    )
    for replay in (False, True):
        result = post(
            context,
            origin,
            "membership/points/redeem",
            {"order_id": str(order_id), "points": 3},
            customer,
        )
        if not (result["duplicate"] is replay and result["points_balance"] == 7):
            raise AssertionError('result["duplicate"] is replay and result["points_balance"] == 7')
    return {"coupon_quote": price["payable_total"], "points_balance": result["points_balance"]}


def main():
    dist = Path("frontend/dist")
    if not (dist / "index.html").exists():
        raise SystemExit("Build frontend/dist with npm ci and npm run build first")
    import_all_models()
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    db.Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db._engine, db._session_factory = engine, factory
    password = secrets.token_urlsafe(24)
    with factory.begin() as session:
        session.add(AuthPolicyLock(id=1))
        session.add(
            MembershipTier(name="BRONZE", min_qualifying_spend=0, discount_rate=0, is_active=True)
        )
        for uid, role in enumerate(("customer", "manager"), 1):
            session.add(
                User(
                    id=uid,
                    email_normalized=f"{role}@example.com",
                    display_name=role,
                    password_hash=hash_password(password),
                    role=role,
                    is_active=True,
                    auth_version=1,
                )
            )
        session.add(Dish(name="Browser fixture", category="test", price=25))
    app = create_app(get_settings())
    app.state.membership_session_factory = factory
    app.mount("/", StaticFiles(directory=str(dist)), name="ui")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            with sync_playwright() as playwright:
                browser = (
                    playwright.chromium.launch(executable_path=os.getenv("AUDIT_CHROME"))
                    if os.getenv("AUDIT_CHROME")
                    else playwright.chromium.launch(channel=os.getenv("AUDIT_BROWSER", "chrome"))
                )
                page = browser.new_page()
                context = page.request

                def login(role):
                    return post(
                        context,
                        origin,
                        "auth/login",
                        {"email": f"{role}@example.com", "password": password},
                    )["access_token"]

                manager, customer = login("manager"), login("customer")
                booking = post(
                    context,
                    origin,
                    "reservations",
                    {
                        "table_id": 1,
                        "slot_date": (datetime.now(UTC) + timedelta(days=2)).date().isoformat(),
                        "slot_start": "19:30:00",
                        "party_size": 2,
                    },
                    customer,
                )
                rid = booking["id"]
                post(context, origin, f"reservations/{rid}/confirm", {}, customer)
                page.goto(origin + "/index.html")
                page.evaluate("(token) => localStorage.setItem('token', token)", customer)
                page.get_by_text("Browser fixture", exact=True).wait_for()
                page.get_by_role("button", name="Add to Cart").click()
                page.get_by_label("Name on order").fill("Browser checkout")
                page.get_by_label("Reservation ID").fill(str(rid))
                with page.expect_response(
                    lambda r: r.request.method == "POST" and "/orders" in r.url
                ) as posted:
                    page.get_by_role("button", name="Submit Order").click()
                if not posted.value.ok:
                    raise AssertionError(("POST order", posted.value.status))
                with factory() as session:
                    order = session.scalars(select(Order)).one()
                    if not (order.customer_name == "Browser checkout" and order.total_price == 25):
                        raise AssertionError(
                            'order.customer_name == "Browser checkout" and order.total_price == 25'
                        )
                    if not (order.user_id == "1" and order.reservation_id == rid):
                        raise AssertionError('order.user_id == "1" and order.reservation_id == rid')
                    order_id = order.id
                loyalty = verify_loyalty(context, origin, manager, customer, order_id)
                page.route("**/api/v1/orders/menu", lambda route: route.abort())
                page.reload(wait_until="networkidle")
                retry = page.get_by_role("button", name="Retry menu")
                retry.wait_for(timeout=5000)
                cards = page.locator(".food-item").count()
                if cards:
                    raise AssertionError(("unexpected fallback dishes", cards))
                page.unroute("**/api/v1/orders/menu")
                retry.click()
                page.get_by_text("Browser fixture", exact=True).wait_for(timeout=5000)
                print(
                    json.dumps(
                        {
                            "persisted_checkout": True,
                            "loyalty_api": loyalty,
                            "food_cards_after_menu_outage": cards,
                            "menu_recovered": True,
                        }
                    )
                )
                browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=10)


if __name__ == "__main__":
    main()
