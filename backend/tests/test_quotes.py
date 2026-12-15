from datetime import datetime, timedelta
from uuid import uuid4

import pytest
from access import issue_access
from api_common import WARSAW
from catalog import uid
from demo import ADDRESS, CUSTOMER, WALLET, checkout, create, customer

QUOTE = "/api/v1/orders/quote"
ADDRESSES = "/api/v1/addresses"


@pytest.fixture
def buyer(client, database):
    with database.begin() as conn:
        customer(conn.connection.driver_connection, datetime.now(WARSAW))
    client.headers["Authorization"] = "Bearer " + issue_access(CUSTOMER)
    return client


def selection(count=1, diet="classic"):
    start = datetime.now(WARSAW).date() + timedelta(days=5)
    return {
        "variant_id": str(uid("diet_variants", (diet, 2000))),
        "address_id": str(ADDRESS),
        "dates": [(start + timedelta(days=i)).isoformat() for i in range(count)],
        "skip_weekends": False,
        "requested_point_units": 0,
    }


def test_persisted_quote(buyer, database):
    body = selection(31, "forest")
    body["dates"].reverse()
    response = buyer.post(QUOTE, json=body)
    assert response.status_code == 201
    quote = response.json()
    assert (
        quote["price"]["payable_grosz"] == 223975
        and quote["price"]["discount_grosz"] == 39525
    )
    assert quote["day_count"] == 31 and "next_threshold_days" not in quote
    with database.connect() as conn:
        saved = (
            conn.exec_driver_sql(
                "SELECT * FROM order_quotes WHERE id=%s", (quote["id"],)
            )
            .mappings()
            .one()
        )
        assert saved["user_id"] == CUSTOMER and saved["address_id"] == ADDRESS
        assert saved["expires_at"] == datetime.fromisoformat(quote["expires_at"])
        assert saved["expires_at"] - saved["created_at"] == timedelta(minutes=15)
        assert saved["choices"]["dates"] == sorted(body["dates"])
        assert (
            len(saved["choices"]["delivery_menus"]) == 31
            and saved["choices"]["address_version"]
        )
        snapshot = saved["price_snapshot"]
        assert {k: snapshot[k] for k in quote["price"]} == quote["price"]
        assert set(snapshot["menus"]) == set(saved["choices"]["delivery_menus"])
        assert len(snapshot["menus"]) == 28
        assert all(len(menu["meals"]) == 5 for menu in snapshot["menus"].values())
        assert not conn.exec_driver_sql(
            "SELECT id FROM orders WHERE quote_id=%s", (quote["id"],)
        ).first()


def test_available_points_and_no_reservations(buyer, database):
    now = datetime.now(WARSAW)
    with database.begin() as c:
        db = c.connection.driver_connection

        def grant(amount, expires):
            lot = uuid4()
            create(
                db,
                "loyalty_point_lots",
                lot,
                wallet_id=WALLET,
                initial_units=amount,
                issued_at=now - timedelta(days=365),
                expires_on=expires,
            )
            create(
                db,
                "loyalty_transactions",
                uuid4(),
                lot_id=lot,
                kind="GRANT",
                delta_units=amount,
                event_key=str(lot),
                occurred_at=now - timedelta(days=365),
            )
            return lot

        lot = grant(7000, now.date() + timedelta(days=10))
        grant(5000, now.date())
        order = checkout(db, "QUOTE-HELD", "classic", 1, 5300, now, lot)
        held = c.exec_driver_sql(
            "SELECT id FROM loyalty_reservations WHERE order_id=%s", (order,)
        ).scalar_one()
    body = selection()
    for _ in range(2):
        response = buyer.post(QUOTE, json=dict(body, requested_point_units=1700))
        assert response.status_code == 201
        price = response.json()["price"]
        assert (
            price["points_used_units"],
            price["net_grosz"],
            price["payable_grosz"],
        ) == (1700, 6500, 4800)
    for units, code in [(1701, "POINTS_UNAVAILABLE"), (6501, "POINTS_EXCEED_PRICE")]:
        result = buyer.post(QUOTE, json=dict(body, requested_point_units=units))
        assert result.status_code == 422 and result.json()["code"] == code
    with database.begin() as c:
        assert (
            c.exec_driver_sql(
                "SELECT count(*) FROM loyalty_reservations WHERE wallet_id=%s",
                (WALLET,),
            ).scalar_one()
            == 1
        )
        assert (
            c.exec_driver_sql(
                "SELECT count(*) FROM loyalty_transactions WHERE lot_id=%s", (lot,)
            ).scalar_one()
            == 1
        )
        c.exec_driver_sql(
            "UPDATE loyalty_reservations SET expires_at=now()-interval '1 second' WHERE id=%s",
            (held,),
        )
    assert (
        buyer.post(QUOTE, json=dict(body, requested_point_units=6500)).json()["price"][
            "payable_grosz"
        ]
        == 0
    )


def test_rejected_quote_leaves_no_row(buyer, database):
    body = selection()
    with database.connect() as c:
        before = c.exec_driver_sql("SELECT count(*) FROM order_quotes").scalar_one()
    for changes, status in [
        ({"dates": [datetime.now(WARSAW).date().isoformat()]}, 422),
        ({"dates": body["dates"] * 2}, 422),
        ({"requested_point_units": False}, 422),
        ({"day_count": 1}, 422),
        ({"requested_point_units": -1}, 422),
        ({"promotion_id": None}, 422),
        ({"address_id": str(uuid4())}, 404),
        ({"variant_id": str(uuid4())}, 404),
        ({"promotion_id": str(uuid4())}, 404),
    ]:
        assert buyer.post(QUOTE, json=dict(body, **changes)).status_code == status
    buyer.headers.pop("Authorization")
    assert buyer.post(QUOTE, json=body).status_code == 401
    with database.connect() as c:
        assert (
            c.exec_driver_sql("SELECT count(*) FROM order_quotes").scalar_one()
            == before
        )


def test_owned_addresses_and_pagination(buyer, database):
    other = uuid4()
    with database.begin() as c:
        c.exec_driver_sql(
            """INSERT INTO users (id,first_name,last_name,birth_date,email,password_hash,role,
            account_status,email_verified,created_at,updated_at) VALUES (%s,'Drugi','Test','1990-01-01',
            'drugi@example.invalid','!','CUSTOMER','ACTIVE',true,now(),now())""",
            (other,),
        )
        c.exec_driver_sql(
            """INSERT INTO addresses SELECT (jsonb_populate_record(null::addresses,
            to_jsonb(a)||jsonb_build_object('id',gen_random_uuid(),'is_default',false,'label','Praca'))).*
            FROM addresses a WHERE id=%s""",
            (ADDRESS,),
        )
    first = buyer.get(ADDRESSES, params={"limit": 1}).json()
    assert first["items"][0]["id"] == str(ADDRESS)
    assert first["items"][0]["region"]["deliverable"]
    next_page = buyer.get(ADDRESSES, params={"cursor": first["next_cursor"]}).json()
    assert (
        next_page["items"][0]["address"]["label"] == "Praca"
        and next_page["next_cursor"] is None
    )
    own_auth = buyer.headers["Authorization"]
    buyer.headers["Authorization"] = "Bearer " + issue_access(other)
    assert buyer.get(ADDRESSES).json()["items"] == []
    assert (
        buyer.get(ADDRESSES, params={"cursor": first["next_cursor"]}).status_code == 422
    )
    assert buyer.post(QUOTE, json=selection()).status_code == 404
    buyer.headers["Authorization"] = own_auth
    with database.begin() as c:
        c.exec_driver_sql(
            "UPDATE addresses SET archived_at=now() WHERE id=%s",
            (next_page["items"][0]["id"],),
        )
    assert (
        buyer.post(
            QUOTE, json=dict(selection(), address_id=next_page["items"][0]["id"])
        ).status_code
        == 404
    )
    assert len(buyer.get(ADDRESSES).json()["items"]) == 1
    assert set(buyer.get("/openapi.json").json()["paths"][ADDRESSES]) == {"get", "post"}


def test_applied_promotion_only(buyer, database):
    promotion = uuid4()
    with database.begin() as c:
        source = checkout(
            c.connection.driver_connection,
            "QUOTE-PROMO",
            "classic",
            1,
            0,
            datetime.now(WARSAW),
        )
        c.exec_driver_sql(
            """INSERT INTO discount_tokens (id,user_id,source_order_id,token_hash,percent,
            expires_at,issued_at) VALUES (%s,%s,%s,%s,10,now()+interval '1 day',now())""",
            (promotion, CUSTOMER, source, str(promotion)),
        )
    for count, discount in ((1, "RENEWAL"), (21, "QUANTITY")):
        result = buyer.post(
            QUOTE, json=dict(selection(count), promotion_id=str(promotion))
        ).json()
        assert result["price"]["applied_discount"] == discount
        assert result.get("granted_promotion_id") == (
            str(promotion) if count == 1 else None
        )
        assert result["next_threshold_days"] == 10
        with database.connect() as c:
            assert c.exec_driver_sql(
                "SELECT promotion_id FROM order_quotes WHERE id=%s", (result["id"],)
            ).scalar_one() == (promotion if count == 1 else None)
            assert c.exec_driver_sql(
                "SELECT used_order_id,reserved_order_id FROM discount_tokens WHERE id=%s",
                (promotion,),
            ).one() == (None, None)
