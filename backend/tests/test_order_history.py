from datetime import datetime, timedelta
from uuid import uuid4

import api
import pytest
from access import issue_access
from api_common import WARSAW
from catalog import SLOTS, uid
from demo import CUSTOMER, populate_demo

ORDERS = "/api/v1/orders"
NOW = datetime(2026, 11, 29, 12, tzinfo=WARSAW)


@pytest.fixture
def history(client, database, monkeypatch):
    with database.begin() as c:
        populate_demo(c.connection.driver_connection, NOW)
    monkeypatch.setattr(api, "today", lambda: NOW.date())
    client.headers["Authorization"] = "Bearer " + issue_access(CUSTOMER)
    return client


def test_history_and_active_pages(history):
    orders = history.get(ORDERS).json()["items"]
    assert [o["number"] for o in orders] == ["DEMO-01", "DEMO-31", "DEMO-HIST"]
    first = history.get(ORDERS, params={"limit": 1}).json()
    rest = history.get(ORDERS, params={"cursor": first["next_cursor"]}).json()
    assert first["items"] + rest["items"] == orders and rest["next_cursor"] is None
    active = history.get(ORDERS + "/active").json()["items"]
    assert [o["number"] for o in active] == ["DEMO-31"]
    assert (
        history.get(
            ORDERS + "/active", params={"cursor": first["next_cursor"]}
        ).status_code
        == 422
    )
    for order in orders:
        detail = history.get(ORDERS + "/" + order["id"]).json()
        summary = detail.pop("history_summary")
        assert detail == order
        assert summary["p24_paid_grosz"] == 0
        if order["number"] == "DEMO-01":
            assert summary["cancelled_days"] == 1
            assert summary["credited_point_units"] == 6500
    assert (
        orders[0]["price"]["points_used_units"] == 1700
        and orders[0]["price"]["payable_grosz"] == 4800
    )


def test_date_filters_and_archive(history):
    order = uid("demo-order", "DEMO-31")
    url = f"{ORDERS}/{order}/days"
    first = history.get(url, params={"limit": 2}).json()
    days = first["items"]
    assert len(days) == 2 and days[0]["status"] == "CANCELLED" and days[1]["can_modify"]
    dates = {"from": days[0]["date"], "to": days[1]["date"]}
    assert history.get(url, params=dates).json() == {"items": days, "next_cursor": None}
    assert (
        history.get(url, params=dict(dates, cursor=first["next_cursor"])).status_code
        == 422
    )
    assert (
        history.get(url, params={"from": dates["to"], "to": dates["from"]}).status_code
        == 422
    )
    assert history.get(url, params={"from": "2027-03-01"}).json()["items"] == []
    assert history.get(url, params={"to": "2020-06-01"}).json()["items"] == []
    more = history.get(url, params={"cursor": first["next_cursor"]}).json()
    assert len(more["items"]) == 29 and days[-1]["date"] < more["items"][0]["date"]
    detail = history.get(url + "/" + days[0]["id"]).json()
    assert detail["day"] == days[0] and detail["day"]["paid_value_grosz"] == 0
    assert all(v == 0 for v in detail["actual"].values())
    assert len(detail["meals"]) == 5 and not any(m["included"] for m in detail["meals"])
    assert [m["meal"]["category"] for m in detail["meals"]] == list(SLOTS)
    for m in detail["meals"]:
        meal = m["meal"]
        assert {a for i in meal["ingredients"] for a in i["allergens"]} == set(
            meal["allergens"]
        )
    changes = detail["change_history"]
    assert [h["kind"] for h in changes] == ["CHANGE_DIET", "CANCEL_DAY"]
    assert [h["refund_units"] for h in changes] == [1700, 5525]
    assert [h["after"]["version"] for h in changes] == [2, 3]
    assert changes[0]["before"]["paid_value_grosz"] == 7225
    assert changes[0]["before"]["diet_id"] == str(uid("diets", "forest"))
    assert changes[0]["after"]["diet_id"] == str(uid("diets", "classic"))
    assert detail["address"]["postal_code"] == "00-001"


def test_access_checks_include_order_and_day(history):
    active = uid("demo-order", "DEMO-31")
    cancelled = uid("demo-order", "DEMO-01")
    foreign = uid("demo", "second-client")
    day = uid(active, 0)
    assert history.get(f"{ORDERS}/{cancelled}/days/{day}").status_code == 404
    history.headers["Authorization"] = "Bearer " + issue_access(foreign)
    assert history.get(ORDERS).json()["items"] == []
    assert history.get(ORDERS + "/active").json()["items"] == []
    for suffix in ("", "/days", f"/days/{day}"):
        assert history.get(f"{ORDERS}/{active}" + suffix).status_code == 404
        assert history.get(f"{ORDERS}/{uuid4()}" + suffix).status_code == 404
    history.headers.pop("Authorization")
    assert history.get(f"{ORDERS}/{active}/days/{day}").status_code == 401


def test_pending_change_and_cutoff(history, database, monkeypatch):
    order = uid("demo-order", "DEMO-31")
    day = uid(order, 1)
    url = f"{ORDERS}/{order}/days/{day}"
    assert history.get(url).json()["day"]["can_cancel"]
    change = uuid4()
    with database.begin() as c:
        c.exec_driver_sql(
            """INSERT INTO order_modifications(id,order_id,actor_id,kind,status,requested_points_units,
            refund_units,surcharge_grosz,payable_grosz,created_at,expires_at) VALUES (%s,%s,%s,'CHANGE_DIET',
            'PENDING_PAYMENT',0,0,500,500,now(),now()+interval '1 hour')""",
            (change, order, CUSTOMER),
        )
        c.exec_driver_sql(
            """INSERT INTO modification_days VALUES (gen_random_uuid(),%s,%s,1,'{}','{}')""",
            (change, day),
        )
    try:
        actual = history.get(url).json()
        assert (
            actual["pending_change_id"] == str(change)
            and not actual["day"]["can_modify"]
        )
        assert not actual["day"]["can_cancel"]
        with database.begin() as c:
            c.exec_driver_sql(
                "UPDATE order_modifications SET status='EXPIRED' WHERE id=%s", (change,)
            )
        monkeypatch.setattr(api, "today", lambda: NOW.date() + timedelta(days=2))
        boundary = history.get(url).json()
        assert "pending_change_id" not in boundary and boundary["day"]["can_modify"]
        monkeypatch.setattr(api, "today", lambda: NOW.date() + timedelta(days=3))
        locked = history.get(url).json()["day"]
        assert (
            locked["status"] == "LOCKED"
            and not locked["can_modify"]
            and not locked["can_cancel"]
        )
    finally:
        with database.begin() as c:
            c.exec_driver_sql(
                "DELETE FROM modification_days WHERE modification_id=%s", (change,)
            )
            c.exec_driver_sql("DELETE FROM order_modifications WHERE id=%s", (change,))
