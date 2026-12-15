from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import jwt
import pytest
from access import AUDIENCE, ISSUER, issue_access, key
from api_common import ServiceError
from catalog import SLOTS, uid
from demo import CUSTOMER, checkout, customer
from menu import portion_weights

DIETS = "/api/v1/diets"
ESTIMATE = "/api/v1/orders/estimate"
FOREST = uid("diets", "forest")
VARIANT = uid("diet_variants", ("forest", 2000))


def headers(user=CUSTOMER):
    return {"Authorization": "Bearer " + issue_access(user)}


def test_catalog_pages_and_details(client):
    assert (
        client.get("/health/live").status_code
        == client.get("/health/ready").status_code
        == 200
    )
    results = client.get(DIETS).json()["items"]
    assert len(results) == 8
    first = client.get(DIETS, params={"limit": 3}).json()
    rest = client.get(DIETS, params={"cursor": first["next_cursor"]}).json()
    assert first["items"] + rest["items"] == results and rest["next_cursor"] is None
    assert (
        client.get(
            DIETS, params={"cursor": first["next_cursor"], "q": "vegan"}
        ).status_code
        == 422
    )
    assert client.get(DIETS, params={"q": "%"}).json()["items"] == []
    vegan = client.get(DIETS, params={"q": "WEGAŃSKA"}).json()["items"][0]
    details = client.get(DIETS + "/" + vegan["id"]).json()
    assert details["diet"] == vegan and details["ingredients"] and details["rules"]
    assert len(details["sample_meals"]) == 5 and "Mleko" not in details["allergens"]
    image = client.get(vegan["image_url"])
    assert image.status_code == 200 and image.headers["content-type"] == "image/webp"
    assert client.get(DIETS + "/" + str(uuid4())).status_code == 404
    assert client.get(DIETS + "/bad-id").json()["code"] == "INVALID_INPUT"


def test_all_variants_and_menu_cycle(client):
    for diet in client.get(DIETS).json()["items"]:
        url = DIETS + "/" + diet["id"]
        variants = client.get(url + "/variants").json()
        assert [v["kcal"] for v in variants] == list(range(1000, 2501, 250))
        for v in variants:
            assert (
                v["daily_price_grosz"]
                == diet["daily_from_grosz"] + (v["kcal"] - 1000) // 250 * 400
            )
            menu = client.get(
                url + "/menu", params={"date": "2026-11-29", "kcal": v["kcal"]}
            ).json()
            assert abs(menu["actual"]["kcal"] - v["kcal"]) <= v["kcal"] * 0.02
            assert tuple(m["category"] for m in menu["meals"]) == SLOTS
            for m in menu["meals"]:
                assert m["weight_g"] == pytest.approx(
                    sum(i["grams"] for i in m["ingredients"])
                )
                assert set(m["allergens"]) == {
                    a for i in m["ingredients"] for a in i["allergens"]
                }
        repeated = client.get(
            url + "/menu", params={"date": "2026-12-27", "kcal": 2500}
        ).json()
        assert (
            repeated["cycle_day"] == menu["cycle_day"]
            and repeated["meals"] == menu["meals"]
        )
    assert (
        client.get(
            url + "/menu", params={"date": "2026-12-27", "kcal": 1999}
        ).status_code
        == 422
    )


def test_estimate_and_session(client, database):
    now = datetime.now(UTC)
    with database.begin() as c:
        customer(c.connection.driver_connection, now)
    body = {"variant_id": str(VARIANT), "day_count": 31}
    assert client.post(ESTIMATE, json=body).status_code == 401
    expired = jwt.encode(
        {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "type": "access",
            "sub": str(CUSTOMER),
            "jti": str(uuid4()),
            "iat": now - timedelta(hours=1),
            "exp": now - timedelta(minutes=1),
        },
        key(),
        algorithm="HS256",
    )
    assert (
        client.post(
            ESTIMATE, json=body, headers={"Authorization": "Bearer " + expired}
        ).status_code
        == 401
    )
    assert client.post(ESTIMATE, json=body, headers=headers(uuid4())).status_code == 401
    h = headers()
    data = client.post(ESTIMATE, json=body, headers=h).json()
    assert data["daily_grosz"] == 8500 and "next_threshold_at_days" not in data
    assert data["price"] == {
        "base_grosz": 263500,
        "quantity_percent": 15,
        "renewal_percent": 0,
        "applied_percent": 15,
        "applied_discount": "QUANTITY",
        "discount_grosz": 39525,
        "net_grosz": 223975,
        "points_used_units": 0,
        "payable_grosz": 223975,
    }
    for count, discount, next_at in [
        (10, 0, 11),
        (11, 5, 21),
        (20, 5, 21),
        (21, 10, 31),
        (30, 10, 31),
    ]:
        response = client.post(
            ESTIMATE, json=dict(body, day_count=count), headers=h
        ).json()
        assert (
            response["price"]["quantity_percent"],
            response["next_threshold_at_days"],
        ) == (discount, next_at)
    for invalid in (
        dict(body, day_count=True),
        dict(body, day_count=366),
        dict(body, promotion_id=None),
        dict(body, points_used_units=50),
    ):
        assert client.post(ESTIMATE, json=invalid, headers=h).status_code == 422
    with database.begin() as c:
        c.exec_driver_sql(
            "UPDATE users SET email_verified=false WHERE id=%s", (CUSTOMER,)
        )
    try:
        assert client.post(ESTIMATE, json=body, headers=h).status_code == 403
    finally:
        with database.begin() as c:
            c.exec_driver_sql(
                "UPDATE users SET email_verified=true WHERE id=%s", (CUSTOMER,)
            )


def test_promotion_read_only_and_pricing_from_database(client, database):
    promotion = uuid4()
    now = datetime.now(UTC)
    with database.begin() as c:
        db = c.connection.driver_connection
        customer(db, now)
        source = checkout(db, "API-PROMO", "classic", 1, 0, now)
        c.exec_driver_sql(
            """INSERT INTO discount_tokens
            (id,user_id,source_order_id,token_hash,percent,expires_at,issued_at)
            VALUES (%s,%s,%s,%s,10,now()+interval '1 day',now())""",
            (promotion, CUSTOMER, source, str(promotion)),
        )
        c.exec_driver_sql(
            "UPDATE diets SET base_price_grosz=7001 WHERE id=%s", (FOREST,)
        )
    body = {"variant_id": str(VARIANT), "day_count": 1, "promotion_id": str(promotion)}
    try:
        h = headers()
        price = client.post(ESTIMATE, json=body, headers=h).json()["price"]
        assert (
            price["base_grosz"],
            price["discount_grosz"],
            price["applied_discount"],
        ) == (8601, 860, "RENEWAL")
        tie = client.post(ESTIMATE, json=dict(body, day_count=21), headers=h).json()[
            "price"
        ]
        assert tie["applied_discount"] == "QUANTITY"
        with database.begin() as c:
            assert c.exec_driver_sql(
                "SELECT reserved_order_id,used_order_id FROM discount_tokens WHERE id=%s",
                (promotion,),
            ).one() == (None, None)
            c.exec_driver_sql(
                "UPDATE discount_tokens SET expires_at=now() WHERE id=%s", (promotion,)
            )
        assert client.post(ESTIMATE, json=body, headers=h).status_code == 404
    finally:
        with database.begin() as c:
            c.exec_driver_sql(
                "UPDATE diets SET base_price_grosz=6900 WHERE id=%s", (FOREST,)
            )


def test_fixed_and_bounded_portions():
    def ingredient(grams, scalable, maximum=None):
        return {
            "grams": Decimal(grams),
            "scalable": scalable,
            "min_grams": None,
            "max_grams": maximum,
            "kcal_100g": Decimal(100),
        }

    items = [
        ingredient(10, False),
        ingredient(10, True, Decimal(15)),
        ingredient(20, True),
    ]
    assert portion_weights(items, Decimal(100)) == [10, 15, 75]
    with pytest.raises(ServiceError):
        portion_weights(items[:1], Decimal(50))
