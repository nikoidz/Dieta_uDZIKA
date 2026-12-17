import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier
from urllib.parse import urlsplit
from uuid import uuid4

import p24
import pytest
from access import issue_access
from api_common import WARSAW
from catalog import uid
from point_jobs import process_wallet
from worker import JOB, claim, run_once

ORDERS = "/api/v1/orders"


@pytest.fixture
def buyer(client, database):
    user, wallet, address = uuid4(), uuid4(), uuid4()
    with database.begin() as c:
        c.exec_driver_sql(
            """INSERT INTO users (id,first_name,last_name,birth_date,email,password_hash,role,
            account_status,email_verified,created_at,updated_at) VALUES (%s,'Klient','Test','1990-01-01',
            %s,'!','CUSTOMER','ACTIVE',true,now(),now())""",
            (user, f"{user}@example.invalid"),
        )
        c.exec_driver_sql(
            "INSERT INTO loyalty_wallets(id,user_id,created_at) VALUES (%s,%s,now())",
            (wallet, user),
        )
        c.exec_driver_sql(
            """INSERT INTO addresses(id,user_id,label,city,postal_code,building,is_default,
            region_id,distance_km,latitude,longitude,verified_at,updated_at) SELECT %s,%s,'Test',name,'00-001','12',
            true,id,0,latitude,longitude,now(),now() FROM delivery_regions WHERE name='Warszawa'""",
            (address, user),
        )
    client.headers["Authorization"] = "Bearer " + issue_access(user)
    return user, wallet, address


def quote(client, buyer, count=1, units=0, promo=None):
    today = datetime.now(WARSAW).date()
    body = {
        "address_id": str(buyer[2]),
        "variant_id": str(uid("diet_variants", ("classic", 2000))),
        "dates": [(today + timedelta(days=5 + i)).isoformat() for i in range(count)],
        "skip_weekends": False,
        "requested_point_units": units,
    }
    if promo:
        body["promotion_id"] = str(promo)
    response = client.post(ORDERS + "/quote", json=body)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def confirm(client, quote_id, key):
    return client.post(
        ORDERS, headers={"Idempotency-Key": str(key)}, json={"quote_id": quote_id}
    )


def grant(database, buyer, amount, days):
    lot = uuid4()
    with database.begin() as c:
        c.exec_driver_sql(
            """INSERT INTO loyalty_point_lots(id,wallet_id,initial_units,issued_at,expires_on)
            VALUES (%s,%s,%s,now(),(now() AT TIME ZONE 'Europe/Warsaw')::date+%s)""",
            (lot, buyer[1], amount, days),
        )
        c.exec_driver_sql(
            """INSERT INTO loyalty_transactions(id,lot_id,kind,delta_units,event_key,occurred_at)
            VALUES (gen_random_uuid(),%s,'GRANT',%s,%s,now())""",
            (lot, amount, str(lot)),
        )
    return lot


@pytest.mark.parametrize("modification", [False, True])
@pytest.mark.parametrize("online", [False, True])
def test_demo_payment_in_browser(
    client, database, buyer, monkeypatch, modification, online
):
    origin = "https://demo.example.invalid" if online else "http://127.0.0.1:8000"
    flag = "HOSTED_DEMO_PAYMENTS" if online else "LOCAL_DEMO_PAYMENTS"
    monkeypatch.setenv(flag, "1")
    monkeypatch.setenv("PUBLIC_BASE_URL", origin)
    monkeypatch.setenv("SMTP_MODE", "starttls" if online else "mailpit")

    def unexpected_operator_request(*args, **kwargs):
        pytest.fail("Płatność demonstracyjna wywołała Przelewy24.")

    monkeypatch.setattr(p24, "request_json", unexpected_operator_request)
    if modification:
        grant(database, buyer, 6500, 30)
    purchase = confirm(
        client, quote(client, buyer, units=6500 if modification else 0), uuid4()
    ).json()
    root = ORDERS + "/" + purchase["id"]
    if modification:
        (day,) = client.get(root + "/days").json()["items"]
        path = root + "/days/" + day["id"]
        change = client.post(
            path + "/modification-quote",
            json={"kind": "CHANGE_CALORIES", "kcal": 2250, "version": day["version"]},
        ).json()
        assert (
            client.post(
                path + "/modify",
                json={"quote_id": change["id"]},
                headers={"Idempotency-Key": str(uuid4())},
            ).json()["state"]
            == "PENDING_PAYMENT"
        )
        subject = {"modification_id": change["id"]}
    else:
        assert purchase["status"] == "PENDING_PAYMENT"
        subject = {"order_id": purchase["id"]}

    def attempt():
        result = client.post(
            "/api/v1/payments/create",
            json=subject,
            headers={"Idempotency-Key": str(uuid4())},
        )
        assert result.status_code == 201
        payment = result.json()
        path = urlsplit(payment["redirect_url"]).path
        assert payment["redirect_url"] == origin + path
        return payment, path

    payment, page = attempt()
    assert payment["id"] not in page
    status_url = "/api/v1/payments/" + payment["id"] + "/status"
    with monkeypatch.context() as disabled:
        disabled.setenv("PUBLIC_BASE_URL", "http://not-local.example.invalid")
        assert client.post(page + "/potwierdz").status_code == 404
    if online:
        with monkeypatch.context() as sandbox:
            sandbox.setenv("P24_MERCHANT_ID", "1")
            assert client.post(page + "/potwierdz").status_code == 404
    preview = client.get(page).text
    assert "Tryb demonstracyjny" not in preview
    assert "Użyj fikcyjnych danych. Kwota nie zostanie pobrana." in preview
    assert "Numer karty" in preview and "Podaj kod BLIK" in preview
    # Jedyną nazwaną kontrolką jest wybór metody poza oboma formularzami.
    assert re.findall(r'<input[^>]*\bname="([^"]+)"', preview) == ["method", "method"]
    assert client.get(status_url).json()["status"] == "PENDING"
    assert "Płatność anulowana." in client.post(page + "/anuluj").text
    assert client.get(status_url).json()["status"] == "CANCELLED"
    assert "Płatność anulowana." in client.post(page + "/potwierdz").text
    retry, page = attempt()
    assert retry["id"] != payment["id"]
    for _ in range(2):
        assert "Płatność zakończona pomyślnie." in client.post(page + "/potwierdz").text
    assert (
        client.get("/api/v1/payments/" + retry["id"] + "/status").json()["status"]
        == "VERIFIED"
    )
    if modification:
        changed = client.get(path).json()
        assert changed["day"]["kcal"] == 2250
        assert changed["day"]["version"] == day["version"] + 1
    else:
        assert client.get(root).json()["status"] == "ACTIVE"
    with database.connect() as conn:
        assert (
            conn.exec_driver_sql(
                "SELECT provider FROM payments WHERE id=%s", (retry["id"],)
            ).scalar_one()
            == "DEMO"
        )
        assert (
            conn.exec_driver_sql(
                "SELECT count(*) FROM payment_events WHERE payment_id=%s AND kind='VERIFY'",
                (retry["id"],),
            ).scalar_one()
            == 1
        )


def test_equal_expiry_reservation_and_worker_replay(client, database, buyer):
    first = grant(database, buyer, 1000, 3)
    second = grant(database, buyer, 1500, 3)
    with database.begin() as conn:
        conn.exec_driver_sql(
            "UPDATE loyalty_point_lots SET issued_at=now()-interval '1 hour' WHERE id=%s",
            (first,),
        )
    result = confirm(client, quote(client, buyer, units=1700), uuid4()).json()
    with database.begin() as conn:
        held = conn.exec_driver_sql(
            """SELECT lot_id,units FROM loyalty_point_allocations a
            JOIN loyalty_reservations r ON r.id=a.reservation_id WHERE r.order_id=%s AND r.status='HELD'""",
            (result["id"],),
        )
        assert dict(held.all()) == {first: 1000, second: 700}
    expired = grant(database, buyer, 800, 3)
    with database.begin() as conn:
        conn.exec_driver_sql(
            """UPDATE loyalty_point_lots SET issued_at=now()-interval '1 year',
            expires_on=(now() AT TIME ZONE 'Europe/Warsaw')::date WHERE id=%s""",
            (expired,),
        )
        assert process_wallet(conn, buyer[0])[0] == 1
    with database.begin() as conn:
        assert process_wallet(conn, buyer[0]) == (0, 0)
        assert (
            conn.exec_driver_sql(
                "SELECT delta_units FROM loyalty_transactions WHERE lot_id=%s AND kind='EXPIRE'",
                (expired,),
            ).scalar_one()
            == -800
        )


def test_worker_reclaims_expired_lease_and_settles_expired_hold(
    client, database, buyer
):
    lot = grant(database, buyer, 1500, 1)
    purchase = confirm(client, quote(client, buyer, units=1000), uuid4()).json()
    assert purchase["status"] == "PENDING_PAYMENT"
    with database.begin() as conn:
        run = claim(conn, JOB)
        assert run is not None
        conn.exec_driver_sql(
            "UPDATE scheduled_job_runs SET lease_until=now()-interval '1 second' WHERE id=%s",
            (run.id,),
        )
        conn.exec_driver_sql(
            """UPDATE loyalty_point_lots SET issued_at=now()-interval '1 year',
            expires_on=(now() AT TIME ZONE 'Europe/Warsaw')::date WHERE id=%s""",
            (lot,),
        )
        for table, field in (("orders", "id"), ("loyalty_reservations", "order_id")):
            conn.exec_driver_sql(
                f"""UPDATE {table} SET created_at=now()-interval '2 days',
                expires_at=now()-interval '1 day' WHERE {field}=%s""",
                (purchase["id"],),
            )
    run_once(database)
    run_once(database)
    assert client.get(ORDERS + "/" + purchase["id"]).json()["status"] == "EXPIRED"
    with database.connect() as conn:
        assert (
            conn.exec_driver_sql(
                "SELECT status FROM loyalty_reservations WHERE order_id=%s",
                (purchase["id"],),
            ).scalar_one()
            == "EXPIRED"
        )
        assert (
            conn.exec_driver_sql(
                "SELECT delta_units FROM loyalty_transactions WHERE lot_id=%s AND kind='EXPIRE'",
                (lot,),
            ).scalar_one()
            == -1500
        )
        assert (
            conn.exec_driver_sql(
                "SELECT status FROM scheduled_job_runs WHERE job_name=%s ORDER BY started_at DESC LIMIT 1",
                (JOB,),
            ).scalar_one()
            == "COMPLETED"
        )


@pytest.mark.parametrize(
    "scenario",
    ["purchase", "cancelled_purchase", "expired_surcharge", "group_surcharge"],
)
def test_sandbox_notification_and_replay(
    client, buyer, database, monkeypatch, scenario
):
    merchant, crc = 12345, str(uuid4())
    for key, value in {
        "P24_MERCHANT_ID": str(merchant),
        "P24_POS_ID": str(merchant),
        "P24_API_KEY": str(uuid4()),
        "P24_CRC_KEY": crc,
        "PUBLIC_BASE_URL": "https://odbior.example.test",
    }.items():
        monkeypatch.setenv(key, value)
    outgoing = []

    def operator(method, url, *, body, **kwargs):
        outgoing.append((method, url, body))
        if method == "POST" and url == p24.API + "/transaction/register":
            return {"responseCode": 0, "data": {"token": "test-token"}}
        assert method == "PUT" and url == p24.API + "/transaction/verify"
        return {"responseCode": 0, "data": {"status": "success"}}

    monkeypatch.setattr(p24, "request_json", operator)
    if scenario == "expired_surcharge":
        grant(database, buyer, 6500, 30)
        purchase = confirm(client, quote(client, buyer, units=6500), uuid4()).json()
        days = ORDERS + "/" + purchase["id"] + "/days"
        (day,) = client.get(days).json()["items"]
        path = days + "/" + day["id"]
        change = client.post(
            path + "/modification-quote",
            json={"kind": "CHANGE_CALORIES", "kcal": 2250, "version": day["version"]},
        ).json()
        assert change["payable_grosz"] > 0
        assert client.post(
            path + "/modify",
            headers={"Idempotency-Key": str(uuid4())},
            json={"quote_id": change["id"]},
        ).is_success
        subject = {"modification_id": change["id"]}
    elif scenario == "group_surcharge":
        grant(database, buyer, 13000, 30)
        purchase = confirm(
            client, quote(client, buyer, count=2, units=13000), uuid4()
        ).json()
        root = ORDERS + "/" + purchase["id"]
        days = client.get(root + "/days").json()["items"]
        group = root + "/modify-days"
        preview = client.post(
            group + "/quote",
            json={
                "days": [
                    {
                        "day_id": d["id"],
                        "change": {
                            "kind": "CHANGE_CALORIES",
                            "kcal": 2250,
                            "version": d["version"],
                        },
                    }
                    for d in days
                ]
            },
        )
        assert preview.status_code == 201 and preview.json()["payable_grosz"] > 0
        change = preview.json()
        headers = {"Idempotency-Key": str(uuid4())}
        body = {"quote_id": change["id"]}
        accepted = client.post(group, json=body, headers=headers)
        assert accepted.json()["state"] == "PENDING_PAYMENT"
        assert client.post(group, json=body, headers=headers).json() == accepted.json()
        group_status = group + "/" + change["id"]
        assert client.get(group_status).json()["state"] == "PENDING_PAYMENT"
        assert [d["version"] for d in client.get(root + "/days").json()["items"]] == [
            d["version"] for d in days
        ]
        subject = {"modification_id": change["id"]}
    else:
        purchase = confirm(client, quote(client, buyer), uuid4()).json()
        subject = {"order_id": purchase["id"]}
    payments = "/api/v1/payments"
    response = client.post(
        payments + "/create",
        json=subject,
        headers={"Idempotency-Key": str(uuid4())},
    )
    assert response.status_code == 201, response.text
    payment = response.json()
    assert payment["redirect_url"] == p24.SANDBOX + "/trnRequest/test-token"
    if scenario == "expired_surcharge":
        with database.begin() as conn:
            conn.exec_driver_sql(
                """UPDATE order_modifications SET created_at=now()-interval '16 minutes',
                expires_at=now()-interval '1 minute' WHERE id=%s""",
                (change["id"],),
            )
    if scenario == "cancelled_purchase":
        assert client.post(payments + "/" + payment["id"] + "/cancel").is_success
    notice = {
        "merchantId": merchant,
        "posId": merchant,
        "sessionId": payment["id"],
        "amount": payment["amount_grosz"],
        "originAmount": payment["amount_grosz"],
        "currency": "PLN",
        "orderId": uuid4().int % (2**62) + 1,
        "methodId": 1,
        "statement": "TEST",
    }
    signature = p24.digest(notice, crc)
    if scenario == "purchase":
        invalid = client.post(
            payments + "/przelewy24/callback", json={**notice, "sign": "0" * 96}
        )
        assert invalid.status_code == 403 and invalid.json()["code"] == "P24_SIGNATURE"
        assert len(outgoing) == 1
        assert (
            client.get(payments + "/" + payment["id"] + "/status").json()["status"]
            == "PENDING"
        )
    notice["sign"] = signature
    for _ in range(2):
        assert (
            client.post(payments + "/przelewy24/callback", json=notice).status_code
            == 200
        )
    assert len(outgoing) == 2
    assert outgoing[1][2]["amount"] == payment["amount_grosz"]
    state = client.get(payments + "/" + payment["id"] + "/status").json()
    assert state["status"] == (
        "VERIFIED" if scenario in ("purchase", "group_surcharge") else "REVIEW"
    )
    order = client.get(ORDERS + "/" + purchase["id"]).json()
    assert order["status"] == (
        "PENDING_PAYMENT" if scenario == "cancelled_purchase" else "ACTIVE"
    )
    if scenario == "expired_surcharge":
        unchanged = client.get(path).json()
        assert (
            unchanged["day"]["version"] == day["version"]
            and unchanged["day"]["kcal"] == 2000
        )
        assert unchanged["change_history"] == []
    if scenario == "group_surcharge":
        assert client.get(group_status).json()["state"] == "APPLIED"
        for day in days:
            detail = client.get(root + "/days/" + day["id"]).json()
            assert detail["day"]["version"] == day["version"] + 1
            assert detail["day"]["kcal"] == 2250
            assert len(detail["change_history"]) == 1
    with database.connect() as conn:
        assert (
            conn.exec_driver_sql(
                "SELECT count(*) FROM payment_events WHERE payment_id=%s AND kind='VERIFY'",
                (payment["id"],),
            ).scalar_one()
            == 1
        )


def race(client, requests):
    barrier = Barrier(len(requests))

    def run(pair):
        barrier.wait(timeout=10)
        return confirm(client, *pair)

    with ThreadPoolExecutor(max_workers=len(requests)) as pool:
        return list(pool.map(run, requests))


def test_group_cancellation_returns_points_to_original_lots(client, database, buyer):
    lots = {
        grant(database, buyer, 7000, 30): 7000,
        grant(database, buyer, 6000, 60): 6000,
    }
    purchase = confirm(client, quote(client, buyer, count=2, units=13000), uuid4())
    assert purchase.status_code == 201 and purchase.json()["status"] == "ACTIVE"
    root = ORDERS + "/" + purchase.json()["id"]
    days = client.get(root + "/days").json()["items"]
    group = root + "/cancel-days"
    preview = client.post(
        group + "/quote",
        json={"days": [{"day_id": d["id"], "version": d["version"]} for d in days]},
    )
    assert preview.status_code == 201 and preview.json()["refund_units"] == 13000
    body = {"quote_id": preview.json()["id"]}
    headers = {"Idempotency-Key": str(uuid4())}
    result = client.post(group, json=body, headers=headers)
    assert result.status_code == 200
    assert client.post(group, json=body, headers=headers).json() == result.json()
    assert {row["day_id"]: row["date"] for row in result.json()["changes"]} == {
        d["id"]: d["date"] for d in days
    }
    assert all(
        d["status"] == "CANCELLED" for d in client.get(root + "/days").json()["items"]
    )
    wallet = "/api/v1/loyalty"
    assert client.get(wallet + "/wallet").json()["available_units"] == 13000
    lot_page = client.get(wallet + "/lots", params={"limit": 1}).json()
    assert lot_page["items"][0]["id"] == str(next(iter(lots)))
    assert client.get(
        wallet + "/lots", params={"cursor": lot_page["next_cursor"]}
    ).json()["items"][0]["id"] == str(next(reversed(lots)))
    assert [lot["id"] for lot in client.get(wallet + "/expiring").json()["items"]] == [
        str(next(iter(lots)))
    ]
    history = client.get(wallet + "/transactions", params={"limit": 1}).json()
    tail = client.get(
        wallet + "/transactions", params={"cursor": history["next_cursor"]}
    ).json()
    entries = history["items"] + tail["items"]
    assert sum(entry["delta_units"] for entry in entries) == 13000
    refunds = [entry for entry in entries if entry.get("change_id") == body["quote_id"]]
    assert sum(entry["delta_units"] for entry in refunds) == 13000
    assert {entry["change_kind"] for entry in refunds} == {"CANCEL_DAYS"}
    with database.connect() as conn:
        restored = conn.exec_driver_sql(
            """SELECT lot_id,sum(delta_units) FROM loyalty_transactions
            WHERE lot_id=ANY(%s) AND delta_units>0 AND kind<>'GRANT' GROUP BY lot_id""",
            (list(lots),),
        )
        assert dict(restored.all()) == lots


def test_concurrent_cancellations_refund_once(client, database, buyer):
    lot = grant(database, buyer, 6500, 30)
    purchase = confirm(client, quote(client, buyer, units=6500), uuid4())
    assert purchase.status_code == 201 and purchase.json()["status"] == "ACTIVE"
    root = ORDERS + "/" + purchase.json()["id"]
    (day,) = client.get(root + "/days").json()["items"]
    path = root + "/days/" + day["id"]
    choice = {"kind": "CANCEL_DAY", "version": day["version"]}
    previews = [
        client.post(path + "/modification-quote", json=choice) for _ in range(2)
    ]
    assert all(preview.status_code == 201 for preview in previews)
    barrier = Barrier(2)

    def cancel(preview):
        barrier.wait(timeout=10)
        return client.post(
            path + "/cancel",
            json={"quote_id": preview.json()["id"]},
            headers={"Idempotency-Key": str(uuid4())},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(
            response.status_code for response in pool.map(cancel, previews)
        ) == [200, 409]
    detail = client.get(path).json()
    assert detail["day"]["status"] == "CANCELLED"
    assert len(detail["change_history"]) == 1
    with database.connect() as conn:
        assert (
            conn.exec_driver_sql(
                "SELECT sum(delta_units) FROM loyalty_transactions WHERE lot_id=%s",
                (lot,),
            ).scalar_one()
            == 6500
        )


def test_parallel_confirmation_and_replay(client, database, buyer):
    quote_id = quote(client, buyer, 31)
    key = uuid4()
    a, b = race(client, [(quote_id, key), (quote_id, key)])
    assert (a.status_code, b.status_code) == (201, 201), (a.text, b.text)
    result = a.json()
    assert result == b.json() and result["status"] == "PENDING_PAYMENT"
    ident = result["id"]
    assert result["price"]["payable_grosz"] == 171275
    with database.begin() as c:
        assert (
            c.exec_driver_sql(
                "SELECT count(*) FROM orders WHERE quote_id=%s", (quote_id,)
            ).scalar_one()
            == 1
        )
        assert c.exec_driver_sql(
            """SELECT count(*),sum(original_value_grosz),min(address_snapshot->>'city')
            FROM order_days WHERE order_id=%s""",
            (ident,),
        ).one() == (31, 171275, "Warszawa")
        assert c.exec_driver_sql(
            """SELECT count(*),sum(allocated_grosz) FROM order_day_meals m JOIN order_days d
            ON m.day_id=d.id WHERE d.order_id=%s""",
            (ident,),
        ).one() == (155, 171275)
        c.exec_driver_sql(
            "UPDATE order_quotes SET expires_at=now()-interval '1 second' WHERE id=%s",
            (quote_id,),
        )
    assert confirm(client, quote_id, key).json() == result
    assert confirm(client, quote_id, uuid4()).json()["code"] == "QUOTE_ALREADY_USED"
    other = quote(client, buyer)
    assert confirm(client, other, key).json()["code"] == "IDEMPOTENCY_KEY_REUSED"
    assert client.post(ORDERS, json={"quote_id": other}).status_code == 422


def test_competing_orders_reserve_only_once(client, database, buyer):
    grant(database, buyer, 1700, 20)
    first, second = [quote(client, buyer, units=1700) for _ in range(2)]
    a, b = race(client, [(first, uuid4()), (second, uuid4())])
    accepted, conflicted = sorted([a, b], key=lambda r: r.status_code)
    assert (
        accepted.status_code == 201
        and accepted.json()["price"]["payable_grosz"] == 4800
    )
    assert (
        conflicted.status_code == 409
        and conflicted.json()["code"] == "POINTS_UNAVAILABLE"
    )
    with database.begin() as c:
        assert c.exec_driver_sql(
            """SELECT r.status,sum(a.units) FROM loyalty_reservations r
            JOIN loyalty_point_allocations a ON a.reservation_id=r.id WHERE wallet_id=%s GROUP BY r.status""",
            (buyer[1],),
        ).one() == ("HELD", 1700)
        assert not c.exec_driver_sql(
            "SELECT id FROM loyalty_transactions WHERE order_id=%s",
            (accepted.json()["id"],),
        ).first()
        # Simulate the deadline passing before the next checkout on the same wallet.
        c.exec_driver_sql(
            "UPDATE orders SET expires_at=now()-interval '1 second' WHERE id=%s",
            (accepted.json()["id"],),
        )
        c.exec_driver_sql(
            "UPDATE loyalty_reservations SET expires_at=now()-interval '1 second' WHERE wallet_id=%s",
            (buyer[1],),
        )
    assert confirm(client, quote(client, buyer, units=1700), uuid4()).status_code == 201
    with database.connect() as c:
        assert (
            c.exec_driver_sql(
                "SELECT status FROM orders WHERE id=%s", (accepted.json()["id"],)
            ).scalar_one()
            == "EXPIRED"
        )


def test_full_points_funding_and_promotion(client, database, buyer):
    source = confirm(client, quote(client, buyer), uuid4()).json()["id"]
    promo = uuid4()
    with database.begin() as c:
        c.exec_driver_sql(
            """INSERT INTO discount_tokens(id,user_id,source_order_id,token_hash,percent,expires_at,issued_at)
            VALUES (%s,%s,%s,%s,10,now()+interval '1 day',now())""",
            (promo, buyer[0], source, str(promo)),
        )
    late = grant(database, buyer, 6000, 30)
    early = grant(database, buyer, 1000, 1)
    quote_id = quote(client, buyer, units=5850, promo=promo)
    key = uuid4()
    a, b = race(client, [(quote_id, key), (quote_id, key)])
    assert a.status_code == b.status_code == 201, (a.text, b.text)
    result = a.json()
    assert b.json() == result and result["status"] == "ACTIVE" and result["paid_at"]
    assert (
        result["price"]["payable_grosz"] == 0
        and result["price"]["applied_discount"] == "RENEWAL"
    )
    ident = result["id"]
    with database.connect() as c:
        assert dict(
            c.exec_driver_sql(
                "SELECT lot_id,delta_units FROM loyalty_transactions WHERE order_id=%s",
                (ident,),
            ).all()
        ) == {early: -1000, late: -4850}
        assert c.exec_driver_sql(
            "SELECT reserved_order_id,used_order_id::text FROM discount_tokens WHERE id=%s",
            (promo,),
        ).one() == (None, ident)
        assert (
            c.exec_driver_sql(
                "SELECT status FROM loyalty_reservations WHERE order_id=%s", (ident,)
            ).scalar_one()
            == "CONSUMED"
        )
        assert not c.exec_driver_sql(
            "SELECT id FROM payments WHERE order_id=%s", (ident,)
        ).first()
        assert (
            c.exec_driver_sql(
                "SELECT count(*) FROM notification_outbox WHERE event_key=%s",
                (f"order-confirmed/{ident}",),
            ).scalar_one()
            == 1
        )
        funded = c.exec_driver_sql(
            """SELECT m.id,m.allocated_grosz,sum(f.funded_units) FROM order_day_meals m JOIN order_days d
            ON d.id=m.day_id LEFT JOIN meal_funding f ON f.day_meal_id=m.id WHERE d.order_id=%s GROUP BY m.id""",
            (ident,),
        ).all()
        assert len(funded) == 5 and all(net == booked for _, net, booked in funded)


@pytest.mark.parametrize(
    "change,code",
    [
        ("address", "QUOTE_CHANGED"),
        ("expiry", "QUOTE_EXPIRED"),
        ("recipe", "QUOTE_CHANGED"),
    ],
)
def test_stale_quotes_leave_no_order(client, database, buyer, change, code):
    quote_id = quote(client, buyer)
    with database.begin() as c:
        if change == "expiry":
            c.exec_driver_sql(
                "UPDATE order_quotes SET expires_at=now() WHERE id=%s", (quote_id,)
            )
        elif change == "address":
            c.exec_driver_sql(
                "UPDATE addresses SET updated_at=clock_timestamp(),building='13' WHERE id=%s",
                (buyer[2],),
            )
        else:
            meal = c.exec_driver_sql(
                """SELECT m.id FROM order_quotes q JOIN daily_menu_meals s ON
                s.daily_menu_id=(q.choices->'delivery_menus'->>0)::uuid JOIN meals m ON m.id=s.meal_id
                WHERE q.id=%s LIMIT 1""",
                (quote_id,),
            ).scalar_one()
            c.exec_driver_sql("UPDATE meals SET is_active=false WHERE id=%s", (meal,))
    try:
        r = confirm(client, quote_id, uuid4())
        assert r.status_code == 409 and r.json()["code"] == code
        with database.connect() as c:
            assert not c.exec_driver_sql(
                "SELECT id FROM orders WHERE quote_id=%s", (quote_id,)
            ).first()
            assert not c.exec_driver_sql(
                "SELECT id FROM idempotency_keys WHERE user_id=%s", (buyer[0],)
            ).first()
    finally:
        if change == "recipe":
            with database.begin() as c:
                c.exec_driver_sql(
                    "UPDATE meals SET is_active=true WHERE id=%s", (meal,)
                )


def test_cannot_confirm_other_customer_quote(client, database, buyer):
    quote_id = quote(client, buyer)
    other = uuid4()
    with database.begin() as c:
        c.exec_driver_sql(
            """INSERT INTO users SELECT (jsonb_populate_record(null::users,to_jsonb(u)||
            jsonb_build_object('id',%s::uuid,'email',%s::text))).* FROM users u WHERE u.id=%s""",
            (other, f"{other}@example.invalid", buyer[0]),
        )
    client.headers["Authorization"] = "Bearer " + issue_access(other)
    assert confirm(client, quote_id, uuid4()).status_code == 404
    client.headers.pop("Authorization")
    assert confirm(client, quote_id, uuid4()).status_code == 401


def test_purchased_snapshots_survive_catalogue_and_address_edits(
    client, database, buyer
):
    order = confirm(client, quote(client, buyer, count=2), uuid4()).json()
    url = ORDERS + "/" + order["id"]
    assert client.get(url).json()["price"] == order["price"]
    assert client.get(ORDERS + "/active").json()["items"] == []
    day = client.get(url + "/days").json()["items"][0]
    detail_url = url + "/days/" + day["id"]
    initial = client.get(detail_url).json()
    purchased = initial["meals"][0]["meal"]
    assert day["paid_value_grosz"] == 0 and not day["can_modify"]
    assert initial["day"] == day and initial["actual"]["kcal"] == pytest.approx(
        2000, abs=40
    )
    assert (
        purchased["description"]
        and purchased["ingredients"]
        and initial["address"]["building"] == "12"
    )
    with database.begin() as c:
        recipe = c.exec_driver_sql(
            "SELECT name,description FROM meals WHERE id=%s", (purchased["meal_id"],)
        ).one()
        c.exec_driver_sql(
            "UPDATE meals SET name='Nowa nazwa',description='Nowy opis' WHERE id=%s",
            (purchased["meal_id"],),
        )
        c.exec_driver_sql(
            "UPDATE addresses SET building='200',updated_at=now() WHERE id=%s",
            (buyer[2],),
        )
        c.exec_driver_sql(
            "UPDATE orders SET expires_at=now() WHERE id=%s", (order["id"],)
        )
    try:
        assert purchased["description"] == recipe[1]
        assert client.get(detail_url).json() == initial
        assert client.get(url).json()["status"] == "EXPIRED"
    finally:
        with database.begin() as c:
            c.exec_driver_sql(
                "UPDATE meals SET name=%s,description=%s WHERE id=%s",
                (*recipe, purchased["meal_id"]),
            )
