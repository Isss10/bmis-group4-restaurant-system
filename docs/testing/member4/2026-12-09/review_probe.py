"""Run from the root of commit 656fa6c with the audit dependencies installed."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
from scripts import member4_system_audit as audit
from fastapi.testclient import TestClient

original = TestClient.post


def probe(client, url, **kwargs):
    if url == "/api/v1/reviews/":
        with audit.db._session_factory.begin() as session:
            dish = audit.Dish(name="Unpurchased", category="test", price=17)
            session.add(dish)
            session.flush()
            dish_id = dish.id
        assert dish_id != kwargs["json"]["dish_id"]
        kwargs["json"]["dish_id"] = dish_id
        response = original(client, url, **kwargs)
        print(
            dict(
                ordered_dish=1,
                reviewed_dish=dish_id,
                http=response.status_code,
                code=response.json().get("code"),
            )
        )
        raise SystemExit(0 if response.status_code in (400, 403, 422) else 1)
    return original(client, url, **kwargs)


TestClient.post = probe
audit.main()
raise RuntimeError("Review submission was not exercised")
