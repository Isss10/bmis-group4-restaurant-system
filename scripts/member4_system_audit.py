"""Run with python -m scripts.member4_system_audit [--strict] from the repository root."""

import argparse
import json
import math
import os
import re
import secrets
import statistics
import time
from datetime import UTC, datetime, timedelta

os.environ["APP_ENVIRONMENT"] = "testing"
os.environ["APP_JWT_SECRET_KEY"] = secrets.token_urlsafe(48)

from fastapi.testclient import TestClient
from scripts.member4_review_checks import pending_score_excluded, ranking_rows
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import src.data.database as db
from src.common.config import get_settings
from src.common.security import hash_password
from src.data.model_discovery import import_all_models
from src.data.models import Dish, Order
from src.data.schema.loyalty import MembershipTier
from src.data.schema.membership import AuthPolicyLock, User
from src.presentation.api.main import create_app

# November 9 handoff. Normalize parameter names and terminal slashes only.
CONTRACT = {
    "auth": "POST:register POST:login POST:refresh POST:logout",
    "users": "POST: PATCH:{id}/role PATCH:{id}/status",
    "reservations": "GET: GET:availability POST:{id}/confirm PATCH:{id}/status POST:expire-holds",
    "orders": "GET:menu GET:menu/{id} POST: GET:{id} PATCH:{id}/status",
    "staff": "GET:reservations PATCH:reservations/{id} GET:orders PATCH:orders/{id}",
    "reviews": "GET: GET:moderation PATCH:{id}/moderation",
    "analytics": (
        "GET:summary GET:revenue GET:table-turnover GET:demand-heatmap "
        "GET:no-show-rate GET:recommendations"
    ),
    "membership": (
        "GET:me GET:points POST:points/redeem GET:tiers POST:tiers GET:coupons "
        "POST:coupons POST:coupons/issue POST:coupons/quote POST:coupons/redeem "
        "POST:admin/points/adjust POST:admin/points/expire "
        "POST:events/orders/{id}/completed"
    ),
}


def normalize(path):
    return re.sub(r"\{[^}]+\}", "{id}", path.rstrip("/"))


def audit(client, factory, password):
    results = {}
    timings = {}
    paths = client.get("/openapi.json").json()["paths"]
    registered = {(method.upper(), normalize(path)) for path in paths for method in paths[path]}
    for module, entries in CONTRACT.items():
        for entry in entries.split():
            method, suffix = entry.split(":")
            path = normalize(f"/api/v1/{module}/{suffix}")
            results[f"{method} {path}"] = (method, path) in registered

    def login(role):
        res = client.post(
            "/api/v1/auth/login",
            headers={"Origin": "http://localhost:5173"},
            json={"email": f"{role}@example.com", "password": password},
        )
        res.raise_for_status()
        return {"Authorization": "Bearer " + res.json()["data"]["access_token"]}

    customer, waiter = login("customer"), login("waiter")
    manager, admin = login("manager"), login("admin")
    results["login and identity"] = (
        client.get("/api/v1/auth/me", headers=customer).json()["data"]["role"] == "customer"
    )
    # M2's 7-state contract (PR #47) replaced free-form reservation_time with a
    # discrete slot: a date plus a start aligned to the frozen 30-minute grid.
    slot_date = (datetime.now(UTC) + timedelta(days=2)).date()
    slot = {"table_id": 1, "slot_date": slot_date.isoformat(), "slot_start": "19:30:00"}
    booked = client.post("/api/v1/reservations", headers=customer, json=slot)
    booked.raise_for_status()
    duplicate = client.post("/api/v1/reservations", headers=customer, json=slot)
    results["second booking conflicts"] = duplicate.status_code == 409
    results["reservation visible to staff"] = any(
        row["id"] == booked.json()["data"]["id"]
        for row in client.get("/api/v1/staff/reservations", headers=waiter).json()["data"]
    )
    summary = "/api/v1/analytics/summary"
    for role, headers, status, code in (
        ("anonymous", {}, 401, 30001),
        ("customer", customer, 403, 30003),
        ("waiter", waiter, 403, 30003),
        ("manager", manager, 200, 0),
        ("admin", admin, 200, 0),
    ):
        response = client.get(summary, headers=headers)
        results[f"analytics {role} HTTP {status} code {code}"] = (
            response.status_code == status and response.json().get("code") == code
        )

    def sales_summary():
        response = client.get(summary, headers=manager)
        response.raise_for_status()
        body = response.json()
        if response.status_code != 200 or body.get("code") != 0:
            raise AssertionError("Expected manager analytics HTTP 200 with business code 0")
        return body["data"]

    before = sales_summary()
    order = client.post(
        "/api/v1/orders/",
        headers=customer,
        json={"customer_name": "Synthetic", "items": [{"dish_id": 1, "quantity": 2}]},
    )
    order.raise_for_status()
    order_id = order.json()["data"]["id"]
    results["server prices order"] = float(order.json()["data"]["total_price"]) == 50.0
    for status in ("ACCEPTED", "PREPARING", "SERVED", "COMPLETED"):
        response = client.patch(
            f"/api/v1/staff/orders/{order_id}", headers=waiter, json={"status": status}
        )
        response.raise_for_status()
    balance_path = "/api/v1/membership/me"
    balance = client.get(balance_path, headers=customer).json()["data"]["points_balance"]
    results["completed member order earns points"] = balance > 0
    completed = sales_summary()
    replay = client.post(
        f"/api/v1/membership/events/orders/{order_id}/completed",
        headers=waiter,
        json={"user_id": "1", "paid_amount": "50.00"},
    )
    results["completion replay preserves balance"] = (
        replay.status_code == 200
        and replay.json()["data"]["duplicate"]
        and client.get(balance_path, headers=customer).json()["data"]["points_balance"] == balance
    )
    after = sales_summary()
    results["analytics reflects completed sale"] = (
        completed["total_orders"] == before["total_orders"] + 1
        and float(completed["total_revenue"]) - float(before["total_revenue"]) == 50
    )
    results["membership replay preserves sales totals"] = all(
        after[key] == completed[key] for key in ("total_orders", "total_revenue")
    )
    review = client.post(
        "/api/v1/reviews/",
        headers=customer,
        json={"customer_id": 1, "dish_id": 1, "order_id": order_id, "rating": 5},
    )
    results["completed order review"] = review.status_code == 201
    ranking_response = client.get("/api/v1/reviews/dishes/ranking")
    ranking_response.raise_for_status()
    ranking = ranking_response.json()
    rows = ranking_rows(ranking)
    # FR-XX-01 checks the envelope separately from the nested payload timestamp.
    results["review ranking envelope timestamp"] = bool(ranking.get("timestamp"))
    results["unmoderated rating excluded from public ranking"] = pending_score_excluded(rows)
    reads = {
        "identity": ("/api/v1/auth/me", customer),
        "membership": (balance_path, customer),
        "menu": ("/api/v1/orders/menu", {}),
        "order": (f"/api/v1/orders/{order_id}", customer),
        "staff/reservations": ("/api/v1/staff/reservations", waiter),
        "staff/orders": ("/api/v1/staff/orders", waiter),
        "ranking": ("/api/v1/reviews/dishes/ranking", {}),
        "analytics": (summary, manager),
    }
    for size in (1, 100):
        if size > 1:
            with factory.begin() as session:
                session.add_all(
                    Dish(name=f"Dish {i}", category="test", price=25) for i in range(2, size + 1)
                )
                session.add_all(
                    Order(
                        customer_name="Benchmark",
                        total_price=25,
                        status="pending",
                        created_at=datetime.now(UTC).replace(tzinfo=None),
                    )
                    for _ in range(2, size + 1)
                )
        for name, (path, headers) in reads.items():
            client.get(path, headers=headers).raise_for_status()
            samples = []
            for _ in range(30):
                start = time.perf_counter()
                response = client.get(path, headers=headers)
                samples.append(1000 * (time.perf_counter() - start))
                response.raise_for_status()
            timings[f"{name}/{size}"] = [
                round(statistics.median(samples), 2),
                round(sorted(samples)[math.ceil(0.95 * len(samples)) - 1], 2),
            ]
    return {
        "checks": results,
        "timings_ms_p50_p95": timings,
        "observed": {
            "duplicate_http": duplicate.status_code,
            "points": balance,
            "analytics_before": before,
            "analytics_after": after,
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--strict", action="store_true", help="Exit nonzero on any failed assertion"
    )
    args = parser.parse_args()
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
        for index, role in enumerate(("customer", "waiter", "manager", "admin"), 1):
            session.add(
                User(
                    id=index,
                    email_normalized=f"{role}@example.com",
                    display_name=role,
                    password_hash=hash_password(password),
                    role=role,
                    is_active=True,
                    auth_version=1,
                )
            )
        session.add(Dish(name="Fixture", category="test", price=25))
    app = create_app(get_settings().model_copy(update={"rate_limit_enabled": False}))
    app.state.membership_session_factory = factory
    with TestClient(app, base_url="https://testserver") as client:
        result = audit(client, factory, password)
    print(json.dumps(result, indent=2))
    return int(args.strict and not all(result["checks"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
