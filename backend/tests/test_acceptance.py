import csv
import os
import re
from datetime import date, datetime, timedelta
from decimal import Decimal
from io import StringIO
from secrets import token_urlsafe
from uuid import uuid4

import addresses
import geocoding
import httpx
import pytest
from access import issue_access
from api_common import WARSAW
from bootstrap_admin import provision
from catalog import uid
from conftest import isolated_database
from demo import PRESENTATION, populate_presentation
from mail_delivery import MailSettings, dispatch
from point_jobs import process_wallet
from psycopg.types.json import Jsonb
from registration import PASSWORDS
from renewals import enqueue_due

API = "/api/v1"


def test_gus_can_fall_back_to_searching_by_locality(monkeypatch):
    form = addresses.AddressInput(
        label="Dom",
        city="Radzieszyn",
        postal_code="56-420",
        street="Droga polna",
        building="9999",
    )
    calls = []

    def provider(method, endpoint, **kwargs):
        query = kwargs["params"]
        assert set(query) == {"q", "idx", "cnt"}
        calls.append(query["q"])
        features = (
            []
            if query["q"] == "56-420"
            else [
                {
                    "properties": {
                        "miejsc_nazwa": "Radzieszyn",
                        "pkt_kodPocztowy": "56-420",
                    },
                    "geometry": {"type": "Point", "coordinates": [17.51, 51.05]},
                }
            ]
        )
        return {"type": "FeatureCollection", "features": features}

    monkeypatch.setattr(geocoding, "request_json", provider)
    assert geocoding.gus_lookup(geocoding.GUS_ENDPOINT, form, None) == (51.05, 17.51)
    assert calls == ["56-420", "Radzieszyn"]


@pytest.fixture
def database():
    with isolated_database() as scoped:
        yield scoped


@pytest.fixture
def mail_token(database, monkeypatch):
    port = os.getenv("DIETA_TEST_MAILPIT_HTTP_PORT")
    if not port:
        pytest.skip("Wymaga lokalnego Mailpit i DIETA_TEST_MAILPIT_HTTP_PORT")
    monkeypatch.setenv("SMTP_MODE", "mailpit")
    monkeypatch.setenv("SMTP_HOST", "127.0.0.1")
    monkeypatch.setenv("PUBLIC_BASE_URL", "http://127.0.0.1:8000")
    settings = MailSettings.configured()
    mailbox = f"http://127.0.0.1:{int(port)}/api/v1"

    def token_from_message(recipient, path):
        dispatch(database, settings)
        messages = httpx.get(mailbox + "/messages", params={"limit": 100}).json()
        for item in messages["messages"]:
            if not any(to["Address"] == recipient for to in item["To"]):
                continue
            body = httpx.get(mailbox + "/message/" + item["ID"]).json()["Text"]
            token = re.search(re.escape(path) + r"#([\w-]+)", body)
            if token:
                return token[1]
        pytest.fail(f"Brak wiadomości z odnośnikiem {path} w lokalnym Mailpit")

    return token_from_message


def test_account_lifecycle_with_mailpit(client, mail_token):
    email = f"odbior-{uuid4().hex}@dietaudzika.test"
    new_email = "nowy-" + email
    password, changed, reset = (token_urlsafe(24) for _ in range(3))

    def login(address, secret):
        return client.post(
            API + "/auth/login", json={"email": address, "password": secret}
        )

    account = {
        "first_name": "Ola",
        "last_name": "Testowa",
        "birth_date": "1990-01-01",
        "email": email,
        "password": password,
        "accepted_demo_terms": True,
    }
    assert client.post(API + "/auth/register", json=account).status_code == 202
    token = mail_token(email, "/potwierdz-email")
    verify = API + "/auth/verify-email"
    assert client.post(verify, json={"token": token}).status_code == 204
    assert client.post(verify, json={"token": token}).status_code == 422
    me = API + "/users/me"
    client.headers["Authorization"] = (
        "Bearer " + login(email, password).json()["access_token"]
    )
    assert client.get(me).json()["email_verified"]
    assert (
        client.post(
            me + "/change-password",
            json={"current_password": password, "new_password": changed},
        ).status_code
        == 204
    )
    assert login(email, password).status_code == 401
    client.headers["Authorization"] = (
        "Bearer " + login(email, changed).json()["access_token"]
    )
    assert (
        client.post(
            me + "/change-email",
            json={"current_password": changed, "new_email": new_email},
        ).status_code
        == 202
    )
    token = mail_token(new_email, "/zmiana-email")
    assert (
        client.post(me + "/confirm-email-change", json={"token": token}).status_code
        == 204
    )
    assert login(email, changed).status_code == 401
    assert (
        client.post(
            API + "/auth/forgot-password", json={"email": new_email}
        ).status_code
        == 202
    )
    token = mail_token(new_email, "/reset-hasla")
    assert (
        client.post(
            API + "/auth/reset-password", json={"token": token, "new_password": reset}
        ).status_code
        == 204
    )
    assert login(new_email, changed).status_code == 401
    client.headers["Authorization"] = (
        "Bearer " + login(new_email, reset).json()["access_token"]
    )
    assert client.get(me).json()["email"] == new_email


def test_refresh_rotates_and_logout_revokes_only_the_device(
    client, database, presentation
):
    password = token_urlsafe(24)
    with database.begin() as conn:
        conn.exec_driver_sql(
            "UPDATE users SET password_hash=%s WHERE id=%s",
            (PASSWORDS.hash(password), PRESENTATION.user),
        )
    login = API + "/auth/login"
    credentials = {"email": PRESENTATION.email, "password": password}
    first, second = [client.post(login, json=credentials).json() for _ in range(2)]

    def exchange(path, session):
        return client.post(
            API + "/auth/" + path, json={"refresh_token": session["refresh_token"]}
        )

    def profile(session):
        return client.get(
            API + "/users/me",
            headers={"Authorization": "Bearer " + session["access_token"]},
        )

    current = exchange("refresh", first)
    assert current.status_code == 200 and current.headers["Cache-Control"] == "no-store"
    rotated = current.json()
    assert rotated["refresh_token"] != first["refresh_token"]
    assert profile(rotated).status_code == 200
    replay = exchange("refresh", first)
    assert replay.status_code == 401 and replay.json()["code"] == "SESSION_EXPIRED"
    assert profile(rotated).status_code == 401
    assert exchange("refresh", rotated).status_code == 401
    assert profile(second).status_code == 200
    for _ in range(2):
        assert exchange("logout", second).status_code == 204
    assert exchange("refresh", second).status_code == 401
    assert profile(second).status_code == 401


@pytest.fixture
def presentation(database):
    now = datetime.now(WARSAW)
    email = "test-admin@dietaudzika.test"
    with database.begin() as conn:
        assert populate_presentation(conn, now)
        assert not populate_presentation(conn, now)
        provision(
            conn.connection.driver_connection,
            email,
            "Admin",
            "Test",
            date(1990, 1, 1),
            token_urlsafe(24),
        )
        admin = conn.exec_driver_sql(
            "SELECT id FROM users WHERE email=%s", (email,)
        ).scalar_one()
    return admin


def test_admin_reports_and_kitchen_csv(client, presentation):
    today = datetime.now(WARSAW).date()
    params = {"from": today.isoformat(), "to": (today + timedelta(days=14)).isoformat()}
    admin = API + "/admin"
    client.headers["Authorization"] = "Bearer " + issue_access(presentation)
    home = client.get(admin + "/dashboard").json()
    assert (
        home["paid_orders"],
        home["repeat_orders"],
        home["returning_customers"],
    ) == (3, 2, 1)
    demand = client.get(
        admin + "/ingredient-demand", params={**params, "limit": 100}
    ).json()
    assert demand["deliveries"] > 0 and demand["meals"] == 5 * demand["deliveries"]
    exported = client.get(admin + "/ingredient-demand/export", params=params)
    assert (
        exported.status_code == 200 and "text/csv" in exported.headers["Content-Type"]
    )
    records = list(csv.DictReader(StringIO(exported.content.decode("utf-8-sig"))))
    assert len(records) == len(demand["items"]) > 0
    for row, item in zip(records, demand["items"], strict=True):
        assert row["ingredient_id"] == item["ingredient_id"]
        assert Decimal(row["grams"]) == Decimal(str(item["grams"]))
        assert Decimal(row["quantity"]) == Decimal(str(item["quantity"]))
        assert row["unit"] == item["unit"]
    assert client.get(admin + "/production-summary", params=params).json()["items"]
    for item in demand["items"]:
        if item["unit"] == "szt.":
            assert Decimal(str(item["quantity"])) == (
                Decimal(str(item["grams"])) / Decimal(str(item["grams_per_piece"]))
            ).to_integral_value(rounding="ROUND_CEILING")
    period = client.get(
        admin + "/statistics",
        params={
            "from": (today - timedelta(days=5)).isoformat(),
            "to": today.isoformat(),
        },
    ).json()
    assert (
        period["paid_orders"],
        period["repeat_orders"],
        period["returning_customers"],
    ) == (2, 2, 1)
    client.headers["Authorization"] = "Bearer " + issue_access(PRESENTATION.user)
    assert client.get(admin + "/ingredient-demand", params=params).status_code == 403


def test_admin_filtered_history_and_customer_access(client, presentation):
    root = API + "/admin"
    client.headers["Authorization"] = "Bearer " + issue_access(presentation)
    filters = {"user_id": str(PRESENTATION.user), "limit": 1}
    first = client.get(root + "/orders", params=filters).json()
    more = client.get(
        root + "/orders", params={**filters, "cursor": first["next_cursor"]}
    )
    assert more.status_code == 200 and more.json()["items"] != first["items"]
    wrong_scope = client.get(
        root + "/orders",
        params={**filters, "status": "ACTIVE", "cursor": first["next_cursor"]},
    )
    assert wrong_scope.status_code == 422
    result = client.get(
        root + "/orders",
        params={
            **filters,
            "status": "ACTIVE",
            "number": "pokaz-plan",
            "city": "warsz",
            "diet": "leśna",
        },
    )
    (item,) = result.json()["items"]
    order_id = item["order"]["id"]
    detail = client.get(root + "/orders/" + order_id, params={"days_limit": 1}).json()
    assert detail["order"]["customer_email"] == PRESENTATION.email
    assert detail["payments"]
    (day,) = detail["days"]
    page = client.get(
        root + "/orders/" + order_id,
        params={"days_limit": 1, "days_cursor": detail["next_days_cursor"]},
    )
    assert page.status_code == 200 and page.json()["days"][0]["day"] != day["day"]
    if day["day"]["status"] == "CANCELLED":
        day = page.json()["days"][0]
    deliveries = client.get(root + "/deliveries", params={"date": day["day"]["date"]})
    assert any(
        item["day"]["id"] == day["day"]["id"] for item in deliveries.json()["items"]
    )
    customers = client.get(root + "/users", params={"q": PRESENTATION.email}).json()
    (customer,) = customers["items"]
    summary = client.get(root + "/users/" + str(PRESENTATION.user)).json()
    assert summary["user"] == customer["user"]
    assert summary["statistics"] == customer["statistics"]
    assert summary["available_point_units"] > 0
    assert client.get(root + "/users/" + str(uuid4())).status_code == 404

    client.headers["Authorization"] = "Bearer " + issue_access(PRESENTATION.user)
    for path in (
        "/orders",
        "/orders/" + order_id,
        "/users",
        "/users/" + str(PRESENTATION.user),
        "/deliveries/" + day["day"]["id"],
    ):
        assert client.get(root + path).status_code == 403


def test_delivery_changes_and_history(client, database, presentation):
    client.headers["Authorization"] = "Bearer " + issue_access(PRESENTATION.user)
    orders = API + "/orders"
    order = next(
        o for o in client.get(orders).json()["items"] if o["number"] == "POKAZ-PLAN"
    )
    days = orders + "/" + order["id"] + "/days"
    day = next(d for d in client.get(days).json()["items"] if d["can_modify"])
    url = days + "/" + day["id"]
    detail = client.get(url).json()
    portion = detail["meals"][0]

    def change(kind, *, pay_difference=False, **fields):
        version = client.get(url).json()["day"]["version"]
        quote = client.post(
            url + "/modification-quote",
            json={"kind": kind, "version": version, **fields},
        )
        assert quote.status_code == 201, quote.text
        if pay_difference:
            difference = quote.json()["surcharge_grosz"]
            assert difference > 0
            quote = client.post(
                url + "/modification-quote",
                json={
                    "kind": kind,
                    "version": version,
                    "requested_point_units": difference,
                    **fields,
                },
            )
            assert quote.status_code == 201 and quote.json()["payable_grosz"] == 0
        confirmation = client.post(
            url + ("/cancel" if kind == "CANCEL_DAY" else "/modify"),
            headers={"Idempotency-Key": str(uuid4())},
            json={"quote_id": quote.json()["id"]},
        )
        assert confirmation.is_success, confirmation.text
        result = client.get(url).json()
        assert result["day"]["version"] == version + 1
        return result["change_history"][-1]

    removed = change("REMOVE_MEAL", day_meal_id=portion["id"])
    assert (
        removed["previous_meals"][0]["included"]
        and not removed["updated_meals"][0]["included"]
    )
    restored = change(
        "RESTORE_MEAL",
        day_meal_id=portion["id"],
        requested_point_units=removed["refund_units"],
    )
    assert restored["updated_meals"][0]["meal"]["name"] == portion["meal"]["name"]
    assert restored["updated_meals"][0]["included"]
    cheaper = change(
        "CHANGE_DIET", variant_id=str(uid("diet_variants", ("classic", day["kcal"])))
    )
    assert cheaper["after"]["diet_name"] == "Dzika Klasyka"
    assert (
        cheaper["refund_units"]
        == cheaper["before"]["paid_value_grosz"] - cheaper["after"]["paid_value_grosz"]
        > 0
    )
    upgraded = change(
        "CHANGE_DIET",
        pay_difference=True,
        variant_id=str(uid("diet_variants", ("forest", day["kcal"]))),
    )
    assert upgraded["surcharge_grosz"] == cheaper["refund_units"]
    new_kcal = day["kcal"] - 250
    calories = change("CHANGE_CALORIES", kcal=new_kcal)
    assert calories["after"]["kcal"] == new_kcal
    assert calories["refund_units"] > 0
    address = uuid4()
    with database.begin() as conn:
        conn.exec_driver_sql(
            """INSERT INTO addresses SELECT (jsonb_populate_record(null::addresses,
            to_jsonb(a)||jsonb_build_object('id',%s::uuid,'is_default',false,'building','91','label','Odbiór'))).*
            FROM addresses a WHERE id=%s""",
            (address, PRESENTATION.address),
        )
    event = change("CHANGE_ADDRESS", address_id=str(address))
    assert event["before_address"] == detail["address"]
    assert event["after_address"]["building"] == "91"
    client.headers["Authorization"] = "Bearer " + issue_access(presentation)
    admin = client.get(API + "/admin/deliveries/" + day["id"]).json()
    assert admin["change_history"][-1] == event
    client.headers["Authorization"] = "Bearer " + issue_access(PRESENTATION.user)
    cancelled = change("CANCEL_DAY")
    assert cancelled["after"]["status"] == "CANCELLED"
    assert cancelled["refund_units"] == event["after"]["paid_value_grosz"]

    password = token_urlsafe(24)
    with database.begin() as conn:
        conn.exec_driver_sql(
            "UPDATE users SET password_hash=%s WHERE id=%s",
            (PASSWORDS.hash(password), PRESENTATION.user),
        )

    def delete_account():
        return client.request(
            "DELETE", API + "/users/me", json={"current_password": password}
        )

    assert delete_account().json()["code"] == "ACTIVE_ORDERS"
    # Przygotuj drugi moment cyklu konta, gdy pozostałe dostawy są już zakończone.
    with database.begin() as conn:
        conn.exec_driver_sql(
            """UPDATE order_days d SET status='COMPLETED' FROM orders o
            WHERE o.id=d.order_id AND o.user_id=%s AND d.status='SCHEDULED'""",
            (PRESENTATION.user,),
        )
        conn.exec_driver_sql(
            "UPDATE orders SET status='COMPLETED' WHERE user_id=%s AND status='ACTIVE'",
            (PRESENTATION.user,),
        )
    assert delete_account().status_code == 204
    client.headers["Authorization"] = "Bearer " + issue_access(presentation)
    archived = client.get(API + "/admin/deliveries/" + day["id"]).json()
    previous = next(e for e in archived["change_history"] if e["id"] == event["id"])
    assert (
        previous["kind"] == "CHANGE_ADDRESS"
        and "before_address" not in previous
        and "after_address" not in previous
    )
    assert archived["address"]["postal_code"] == "00-000"


def test_group_change_conflict_is_atomic(client, presentation):
    client.headers["Authorization"] = "Bearer " + issue_access(PRESENTATION.user)
    order = next(
        o
        for o in client.get(API + "/orders").json()["items"]
        if o["number"] == "POKAZ-PLAN"
    )
    root = API + "/orders/" + order["id"]
    days = [d for d in client.get(root + "/days").json()["items"] if d["can_modify"]][
        :2
    ]
    assert len(days) == 2
    edits = []
    for day in days:
        detail = client.get(root + "/days/" + day["id"]).json()
        edits.append(
            {
                "day_id": day["id"],
                "change": {
                    "kind": "REMOVE_MEAL",
                    "version": day["version"],
                    "day_meal_id": detail["meals"][0]["id"],
                },
            }
        )
    group = root + "/modify-days"
    quote = client.post(group + "/quote", json={"days": edits})
    assert quote.status_code == 201
    single = root + "/days/" + days[1]["id"]
    newer = client.post(single + "/modification-quote", json=edits[1]["change"]).json()
    assert client.post(
        single + "/modify",
        headers={"Idempotency-Key": str(uuid4())},
        json={"quote_id": newer["id"]},
    ).is_success
    result = client.post(
        group,
        headers={"Idempotency-Key": str(uuid4())},
        json={"quote_id": quote.json()["id"]},
    )
    assert result.status_code == 409
    first = client.get(root + "/days/" + days[0]["id"]).json()
    assert (
        first["day"]["version"] == days[0]["version"] and first["meals"][0]["included"]
    )
    second = client.get(single).json()
    edits[1]["change"].update(
        version=second["day"]["version"], day_meal_id=second["meals"][1]["id"]
    )
    updated = client.post(group + "/quote", json={"days": edits})
    assert updated.status_code == 201
    header = {"Idempotency-Key": str(uuid4())}
    for _ in range(2):
        assert client.post(
            group, headers=header, json={"quote_id": updated.json()["id"]}
        ).is_success
    for edit in edits:
        detail = client.get(root + "/days/" + edit["day_id"]).json()
        assert detail["day"]["version"] == edit["change"]["version"] + 1
        portion = next(
            m for m in detail["meals"] if m["id"] == edit["change"]["day_meal_id"]
        )
        assert not portion["included"]


def test_renewal_mail_and_expiry(client, database, presentation, mail_token):
    user = PRESENTATION.user
    with database.begin() as conn:
        assert enqueue_due(conn, user=user) == 1
        assert enqueue_due(conn, user=user) == 0
        assert process_wallet(conn, user) == (0, 0)
    token = mail_token(PRESENTATION.email, "/przedluz-diete")
    url = API + "/promotions/validate"
    client.headers["Authorization"] = "Bearer " + issue_access(user)
    offer = client.post(url, json={"token": token}).json()
    assert offer["percent"] == 10 and offer["link_receipt"]
    with database.begin() as conn:
        assert enqueue_due(conn, user=user) == 0
        assert conn.exec_driver_sql(
            "SELECT expires_at-issued_at FROM discount_tokens WHERE id=%s",
            (offer["id"],),
        ).scalar_one() == timedelta(hours=168)
        conn.exec_driver_sql(
            "UPDATE discount_tokens SET issued_at=issued_at-interval '8 days',expires_at=expires_at-interval '8 days' WHERE id=%s",
            (offer["id"],),
        )
    assert client.post(url, json={"token": token}).status_code == 422


def test_geocoder_address_saved_using_cached_match(
    client, database, presentation, monkeypatch
):
    client.headers["Authorization"] = "Bearer " + issue_access(PRESENTATION.user)
    monkeypatch.setenv("GEOCODER_SEARCH_URL", "http://localhost:18026/search")
    form = {
        "label": "Odbiór",
        "city": "Warszawa",
        "postal_code": "00-001",
        "street": "Testowa",
        "building": "2",
    }
    with database.connect() as conn:
        lat, lon = conn.exec_driver_sql(
            "SELECT latitude,longitude FROM delivery_regions WHERE name='Warszawa'"
        ).one()
    calls = []

    def provider(method, url, **kwargs):
        calls.append(url)
        return [
            {
                "lat": str(lat),
                "lon": str(lon),
                "address": {
                    "country_code": "pl",
                    "postcode": "00-001",
                    "city": "Warszawa",
                    "road": "Testowa",
                    "house_number": "2",
                },
            }
        ]

    monkeypatch.setattr(geocoding, "request_json", provider)
    base = API + "/addresses"
    validation = client.post(base + "/validate", json=form)
    assert validation.json()["deliverable"] and validation.json()["distance_km"] == 0
    saved = client.post(base, json=form)
    assert saved.status_code == 201
    assert saved.json()["address"] == form and len(calls) == 1
    monkeypatch.setenv("GEOCODER_SEARCH_URL", "http://127.0.0.1:18027/search")

    def offline(*args, **kwargs):
        raise httpx.ConnectError("Brak połączenia z geokoderem testowym")

    monkeypatch.setattr(geocoding, "request_json", offline)
    failed = client.post(base, json={**form, "building": "9"})
    assert failed.status_code == 503 and failed.json()["code"] == "GEOCODER_UNAVAILABLE"
    assert all(
        item["address"]["building"] != "9" for item in client.get(base).json()["items"]
    )


@pytest.mark.parametrize(
    ("distance", "allowed"), [(0, True), (20, True), (20.001, False)]
)
def test_region_radius_boundary(database, monkeypatch, distance, allowed):
    # Dokładna wartość na granicy nie zależy od zaokrąglenia współrzędnych wejściowych.
    monkeypatch.setattr(addresses, "distance_km", lambda lat, lon, city: distance)
    with database.connect() as conn:
        _, region = addresses.region_for(conn, (52.23, 21.01))
    assert region["deliverable"] is allowed


def test_local_demo_geocoder_can_edit_presentation_address(
    client, presentation, monkeypatch
):
    client.headers["Authorization"] = "Bearer " + issue_access(PRESENTATION.user)
    monkeypatch.delenv("GEOCODER_SEARCH_URL", raising=False)
    monkeypatch.delenv("GEOCODER_GUS_ENABLED", raising=False)
    monkeypatch.setenv("LOCAL_DEMO_GEOCODER", "1")
    monkeypatch.setenv("SMTP_MODE", "mailpit")
    monkeypatch.setenv("PUBLIC_BASE_URL", "http://127.0.0.1:8000")
    base = API + "/addresses"
    saved_address = base + "/" + str(PRESENTATION.address)
    form = {
        "label": "Adres pokazowy",
        "city": "Warszawa",
        "postal_code": "00-001",
        "street": "Kuby",
        "building": "1",
    }

    check = client.post(base + "/validate", json=form)
    assert check.status_code == 200 and check.json()["deliverable"]
    edited = client.put(saved_address, json=form)
    assert edited.status_code == 200 and edited.json()["address"] == form

    unknown = client.put(saved_address, json={**form, "postal_code": "99-999"})
    assert unknown.status_code == 422 and unknown.json()["code"] == "ADDRESS_NOT_FOUND"
    outside = client.put(
        saved_address,
        json={
            **form,
            "city": "Suwałki",
            "postal_code": "16-400",
            "street": "Testowa",
            "building": "2",
        },
    )
    assert (
        outside.status_code == 422 and outside.json()["code"] == "ADDRESS_OUT_OF_RANGE"
    )
    assert client.get(base).json()["items"][0]["address"] == form

    monkeypatch.setenv("PUBLIC_BASE_URL", "https://demo.example.test")
    disabled = client.post(base + "/validate", json=form)
    assert (
        disabled.status_code == 503
        and disabled.json()["code"] == "GEOCODER_UNAVAILABLE"
    )


def test_gus_geocoder_uses_locality_and_reuses_result_for_a_different_building(
    client, database, presentation, monkeypatch
):
    client.headers["Authorization"] = "Bearer " + issue_access(PRESENTATION.user)
    monkeypatch.delenv("GEOCODER_SEARCH_URL", raising=False)
    monkeypatch.delenv("LOCAL_DEMO_GEOCODER", raising=False)
    monkeypatch.setenv("GEOCODER_GUS_ENABLED", "1")
    form = {
        "label": "Budynek publiczny",
        "city": "Warszawa",
        "postal_code": "00-110",
        "street": "Plac Defilad",
        "building": "1",
        "apartment": "123",
        "instructions": "Wskazówka testowa",
    }
    calls = []

    def provider(method, endpoint, **kwargs):
        assert (method, endpoint) == ("GET", geocoding.GUS_ENDPOINT)
        assert set(kwargs["params"]) == {"q", "idx", "cnt"}
        calls.append(kwargs["params"]["q"])
        return {
            "type": "FeatureCollection",
            "features": [
                {
                    "properties": {
                        "miejsc_nazwa": "Warszawa",
                        "pkt_kodPocztowy": "00-110",
                    },
                    "geometry": {
                        "type": "Point",
                        "coordinates": [21.006775298, 52.231915198],
                    },
                },
            ],
        }

    monkeypatch.setattr(geocoding, "request_json", provider)
    base = API + "/addresses"
    checked = client.post(base + "/validate", json=form)
    assert checked.status_code == 200 and checked.json()["deliverable"]
    saved = client.post(base, json=form)
    assert saved.status_code == 201 and saved.json()["address"] == form
    assert len(calls) == 1
    with database.begin() as conn:
        conn.exec_driver_sql(
            "UPDATE auth_rate_limits SET expires_at=now() WHERE bucket LIKE 'gus:%%'"
        )
    rejected = client.post(base, json={**form, "postal_code": "00-901"})
    assert (
        rejected.status_code == 422 and rejected.json()["code"] == "ADDRESS_NOT_FOUND"
    )
    assert calls == ["00-110", "00-901", "Warszawa"]
    changed = client.put(
        base + "/" + saved.json()["id"],
        json={**form, "building": "9999", "street": "Droga polna"},
    )
    assert (
        changed.status_code == 200 and changed.json()["address"]["building"] == "9999"
    )
    assert len(calls) == 3
    assert all(
        item["address"]["postal_code"] != "00-901"
        for item in client.get(base).json()["items"]
    )


def test_kitchen_egg_pieces_after_cancellation(client, database, presentation):
    with database.begin() as conn:
        days = conn.exec_driver_sql("""SELECT d.id,d.status,d.delivery_date FROM order_days d
            JOIN orders o ON o.id=d.order_id WHERE o.order_number='POKAZ-PLAN'
            ORDER BY d.delivery_date LIMIT 3""").all()
        assert [d.status for d in days] == ["CANCELLED", "SCHEDULED", "SCHEDULED"]
        egg = conn.exec_driver_sql(
            "SELECT id FROM ingredients WHERE name='Jajo kurze'"
        ).scalar_one()
        portion = Jsonb(
            [{"ingredient_id": str(egg), "name": "Jajo kurze", "grams": 55}]
        )
        conn.exec_driver_sql(
            """UPDATE order_day_meals SET ingredients_snapshot=
            CASE WHEN slot='BREAKFAST' THEN %s::jsonb ELSE '[]'::jsonb END WHERE day_id=ANY(%s)""",
            (portion, [d.id for d in days]),
        )
    client.headers["Authorization"] = "Bearer " + issue_access(presentation)
    params = {
        "from": days[0].delivery_date.isoformat(),
        "to": days[-1].delivery_date.isoformat(),
        "diet_id": str(uid("diets", "forest")),
    }
    path = API + "/admin/ingredient-demand"
    report = client.get(path, params=params).json()
    assert report["deliveries"] == 2
    (item,) = report["items"]
    assert (
        item["ingredient_id"],
        Decimal(str(item["grams"])),
        Decimal(str(item["quantity"])),
        item["unit"],
    ) == (str(egg), 110, 3, "szt.")
    exported = client.get(path + "/export", params=params)
    (row,) = csv.DictReader(StringIO(exported.content.decode("utf-8-sig")))
    assert (Decimal(row["grams"]), Decimal(row["quantity"]), row["unit"]) == (
        110,
        3,
        "szt.",
    )
