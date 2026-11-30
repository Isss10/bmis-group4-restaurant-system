"""Exercise the production Vue bundle and FastAPI on loopback using headless Chrome."""

import json
import os
import socket
from pathlib import Path
from threading import Thread

import uvicorn
from fastapi.staticfiles import StaticFiles
from playwright.sync_api import sync_playwright
from sqlalchemy import select

from scripts.member4_system_audit import (
    Dish,
    StaticPool,
    create_app,
    create_engine,
    db,
    get_settings,
    import_all_models,
    sessionmaker,
)
from src.data.models.order import Order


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
    with factory.begin() as session:
        session.add(Dish(name="Browser fixture", category="test", price=25))
    app = create_app(get_settings())
    app.mount("/", StaticFiles(directory=str(dist)), name="ui")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(channel=os.getenv("AUDIT_BROWSER", "chrome"))
                page = browser.new_page()
                page.goto(origin + "/index.html")
                page.get_by_text("Browser fixture", exact=True).wait_for()
                page.get_by_role("button", name="Add to Cart").click()
                page.get_by_label("Name on order").fill("Browser checkout")
                with page.expect_response(
                    lambda r: r.request.method == "POST" and "/orders" in r.url
                ) as posted:
                    page.get_by_role("button", name="Submit Order").click()
                assert posted.value.ok, posted.value.status
                with factory() as session:
                    order = session.scalars(select(Order)).one()
                    assert order.customer_name == "Browser checkout" and order.total_price == 25
                page.route("**/api/v1/orders/menu", lambda route: route.abort())
                page.reload()
                page.wait_for_function(
                    "document.querySelectorAll('.food-item').length > 0 || document.querySelector('[role=alert]')"
                )
                print(
                    json.dumps(
                        {
                            "persisted_checkout": True,
                            "food_cards_after_menu_outage": page.locator(".food-item").count(),
                        }
                    )
                )
                browser.close()
        finally:
            server.should_exit = True
            thread.join(timeout=10)


if __name__ == "__main__":
    main()
