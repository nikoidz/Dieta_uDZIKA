from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import api
import api_common
import pytest
from access import issue_access
from delivery_dates import DeliveryLimits
from demo import CUSTOMER, customer

BASE = "/api/v1/calendar"
PAGE = BASE + "/availability"
GENERATE = BASE + "/generate-dates"
VALIDATE = BASE + "/validate-dates"
TUESDAY = date(2026, 12, 22)  # First eligible day is Saturday, 26 December.
RANGE = {"from": "2026-12-22", "to": "2026-12-29"}
OPTIONS = {"start": "2026-12-22", "skip_weekends": True, "day_count": 3}


@pytest.fixture
def calendar_client(client, database, monkeypatch):
    monkeypatch.setattr(api, "today", lambda: TUESDAY)
    with database.begin() as conn:
        customer(conn.connection.driver_connection, datetime.now(UTC))
    client.headers["Authorization"] = "Bearer " + issue_access(CUSTOMER)
    return client


def test_lead_time_and_weekends(calendar_client):
    for skip in (False, True):
        params = dict(RANGE, skip_weekends=str(skip).lower())
        days = calendar_client.get(PAGE, params=params).json()["items"]
        assert [d["date"] for d in days if d["selectable"]] == (
            ["2026-12-28", "2026-12-29"]
            if skip
            else ["2026-12-26", "2026-12-27", "2026-12-28", "2026-12-29"]
        )
        assert all(bool(d.get("reason")) == (not d["selectable"]) for d in days)
    generated = calendar_client.post(GENERATE, json=OPTIONS).json()
    assert generated == {
        "dates": ["2026-12-28", "2026-12-29", "2026-12-30"],
        "day_count": 3,
        "skip_weekends": True,
    }
    assert calendar_client.post(VALIDATE, json=generated).json() == {
        "valid": True,
        "earliest": "2026-12-26",
        "rejected_dates": [],
    }


def test_closed_range_and_holiday(calendar_client):
    # 1 January 2027 is Friday. Only the weekend switch excludes days.
    exact = dict(OPTIONS, start="2026-12-31", end="2027-01-04")
    assert calendar_client.post(GENERATE, json=exact).json()["dates"] == [
        "2026-12-31",
        "2027-01-01",
        "2027-01-04",
    ]
    for count in (2, 4):
        r = calendar_client.post(GENERATE, json=dict(exact, day_count=count))
        assert r.status_code == 422 and r.json()["code"] == "INVALID_DATES"
    assert (
        calendar_client.post(GENERATE, json=dict(OPTIONS, end="2026-12-21")).status_code
        == 422
    )
    assert (
        calendar_client.get(
            PAGE, params={"from": RANGE["to"], "to": RANGE["from"]}
        ).status_code
        == 422
    )
    single = dict(OPTIONS, start="2026-12-28", end="2026-12-28", day_count=1)
    assert calendar_client.post(GENERATE, json=single).json()["dates"] == ["2026-12-28"]


def test_manual_selection(calendar_client):
    selection = {
        "dates": ["2027-01-05", "2026-12-28"],
        "day_count": 2,
        "skip_weekends": True,
    }
    assert calendar_client.post(VALIDATE, json=selection).json()["valid"]
    mixed = dict(
        selection, dates=["2026-12-21", "2026-12-25", "2026-12-26", "2026-12-28"]
    )
    r = calendar_client.post(VALIDATE, json=mixed)
    assert r.status_code == 200
    assert (
        r.json()["valid"] is False and r.json()["rejected_dates"] == mixed["dates"][:3]
    )
    wrong_count = calendar_client.post(
        VALIDATE, json=dict(selection, day_count=3)
    ).json()
    assert (
        not wrong_count["valid"]
        and not wrong_count["rejected_dates"]
        and wrong_count["reason"]
    )
    for dates in (
        [],
        ["2026-12-28"] * 2,
        ["2026-02-30"],
        [1861920000],
        ["2026-12-28T00:00:00Z"],
    ):
        assert (
            calendar_client.post(
                VALIDATE, json=dict(selection, dates=dates)
            ).status_code
            == 422
        )


def test_cursor_scope_and_midnight(calendar_client, monkeypatch):
    first = calendar_client.get(PAGE, params=dict(RANGE, limit=3)).json()
    cursor = first["next_cursor"]
    rest = calendar_client.get(
        PAGE, params=dict(RANGE, cursor=cursor, limit=100)
    ).json()
    assert rest["next_cursor"] is None
    assert (
        first["items"] + rest["items"]
        == calendar_client.get(PAGE, params=RANGE).json()["items"]
    )
    for params in (
        dict(RANGE, to="2027-01-01", cursor=cursor),
        dict(RANGE, skip_weekends="true", cursor=cursor),
        dict(RANGE, cursor=cursor[::-1]),
    ):
        assert (
            calendar_client.get(PAGE, params=params).json()["code"] == "INVALID_CURSOR"
        )
    monkeypatch.setattr(api, "today", lambda: TUESDAY + timedelta(days=1))
    assert (
        calendar_client.get(PAGE, params=dict(RANGE, cursor=cursor)).status_code == 422
    )


def test_horizon_and_limits(calendar_client, monkeypatch):
    # The default horizon allows a whole 365-delivery order even with weekends skipped.
    result = calendar_client.post(GENERATE, json=dict(OPTIONS, day_count=365)).json()
    assert (
        len(set(result["dates"])) == 365
        and calendar_client.post(VALIDATE, json=result).json()["valid"]
    )
    monkeypatch.setattr(api.app.state, "delivery_limits", DeliveryLimits(3, 7))
    assert calendar_client.post(GENERATE, json=dict(OPTIONS, day_count=2)).json()[
        "dates"
    ] == ["2026-12-28", "2026-12-29"]
    assert (
        calendar_client.post(GENERATE, json=OPTIONS).json()["code"] == "INVALID_DATES"
    )
    assert (
        calendar_client.post(GENERATE, json=dict(OPTIONS, day_count=4)).json()["code"]
        == "INVALID_DAY_COUNT"
    )
    invalid = {"dates": ["2026-12-30"], "skip_weekends": False, "day_count": 1}
    assert (
        calendar_client.post(VALIDATE, json=invalid).json()["rejected_dates"]
        == invalid["dates"]
    )
    assert (
        calendar_client.post(
            "/api/v1/orders/estimate", json={"variant_id": str(uuid4()), "day_count": 4}
        ).json()["code"]
        == "INVALID_DAY_COUNT"
    )
    last = calendar_client.get(
        PAGE, params={"from": "9999-12-31", "to": "9999-12-31"}
    ).json()
    assert last["next_cursor"] is None and not last["items"][0]["selectable"]
    assert (
        calendar_client.post(
            GENERATE, json=dict(OPTIONS, start="9999-12-31")
        ).status_code
        == 422
    )


def test_calendar_requires_verified_account(client, database):
    def responses():
        return [
            client.get(PAGE, params=RANGE),
            client.post(GENERATE, json=OPTIONS),
            client.post(
                VALIDATE,
                json={"dates": ["2026-12-28"], "day_count": 1, "skip_weekends": True},
            ),
        ]

    assert all(r.status_code == 401 for r in responses())
    with database.begin() as c:
        customer(c.connection.driver_connection, datetime.now(UTC))
        c.exec_driver_sql(
            "UPDATE users SET email_verified=false WHERE id=%s", (CUSTOMER,)
        )
    client.headers["Authorization"] = "Bearer " + issue_access(CUSTOMER)
    try:
        assert all(r.status_code == 403 for r in responses())
    finally:
        with database.begin() as c:
            c.exec_driver_sql(
                "UPDATE users SET email_verified=true WHERE id=%s", (CUSTOMER,)
            )


def test_warsaw_midnight_and_leap_day(calendar_client, monkeypatch):
    class Clock(datetime):
        @classmethod
        def now(cls, tz):
            return instant.astimezone(tz)

    monkeypatch.setattr(api_common, "datetime", Clock)
    monkeypatch.setattr(api, "today", api_common.today)
    for instant, earliest in [
        (datetime(2024, 2, 24, 22, 59, tzinfo=UTC), "2024-02-28"),
        (datetime(2024, 2, 24, 23, 0, tzinfo=UTC), "2024-02-29"),
        (datetime(2026, 3, 29, 22, 0, tzinfo=UTC), "2026-04-03"),
    ]:
        result = calendar_client.post(
            GENERATE,
            json={"start": "2020-01-01", "day_count": 1, "skip_weekends": False},
        )
        assert result.json()["dates"] == [earliest]
