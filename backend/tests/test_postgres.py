from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from argon2 import PasswordHasher
from bootstrap_admin import provision
from demo import (
    WARSAW,
    apply_demo_change,
    checkout,
    customer,
    one,
    verify_demo_payment,
)
from psycopg.errors import CheckViolation
from sqlalchemy.exc import IntegrityError


def test_reference_catalog(database):
    expected = {
        "diets": 8,
        "diet_variants": 56,
        "meals": 200,
        "daily_menus": 224,
        "daily_menu_meals": 1120,
        "allergens": 14,
        "delivery_regions": 18,
        "meal_diets": 200,
    }
    with database.begin() as c:
        for table, count in expected.items():
            assert (
                c.exec_driver_sql(f"SELECT count(*) FROM {table}").scalar_one() == count
            )
        assert (
            c.exec_driver_sql("""SELECT count(*) FROM (
            SELECT array_agg(ingredient_id ORDER BY ingredient_id) FROM meal_ingredients
            GROUP BY meal_id) recipes""").scalar_one()
            == 200
        )
        assert (
            c.exec_driver_sql("""SELECT count(DISTINCT signature) FROM (SELECT array_agg(ingredient_id
            ORDER BY ingredient_id) signature FROM meal_ingredients GROUP BY meal_id) recipes""").scalar_one()
            == 200
        )
        assert not c.exec_driver_sql("""SELECT 1 FROM daily_menu_meals s JOIN daily_menus m ON m.id=s.daily_menu_id
            JOIN meals r ON r.id=s.meal_id WHERE s.slot<>r.category OR NOT EXISTS
            (SELECT 1 FROM meal_diets d WHERE d.meal_id=r.id AND d.diet_id=m.diet_id)""").first()
        assert not c.exec_driver_sql("""SELECT 1 FROM meal_diets md JOIN diets d ON d.id=md.diet_id
            JOIN meal_ingredients mi ON md.meal_id=mi.meal_id JOIN ingredients i ON i.id=mi.ingredient_id
            WHERE d.dietary_rules->'excluded' ? (i.classifications->>'class')""").first()
        assert not c.exec_driver_sql("""WITH nutrition AS (SELECT meal_id,sum(grams*kcal_100g) kcal,
            sum(grams*protein_100g) protein,sum(grams*carbs_100g) carbs FROM meal_ingredients mi
            JOIN ingredients i ON mi.ingredient_id=i.id GROUP BY meal_id)
            SELECT m.id FROM daily_menus m JOIN diets d ON d.id=m.diet_id
            JOIN daily_menu_meals s ON s.daily_menu_id=m.id JOIN nutrition n ON n.meal_id=s.meal_id
            JOIN (VALUES ('BREAKFAST',0.25),('SECOND_BREAKFAST',0.10),('LUNCH',0.35),
                         ('SNACK',0.10),('DINNER',0.20)) w(slot,weight) ON w.slot=s.slot
            GROUP BY m.id,d.slug HAVING (d.slug='strong' AND sum(weight*4*protein/kcal)<0.25)
                OR (d.slug='keto' AND sum(weight*2500*carbs/kcal)>30)""").first()


def test_cycle_overlap(database):
    with pytest.raises(IntegrityError), database.begin() as c:
        c.exec_driver_sql(
            """INSERT INTO menu_cycles VALUES(gen_random_uuid(),2,'2026-01-05',1,'2027-01-01',null)"""
        )


def test_admin_bootstrap(database):
    with database.begin() as c:
        db = c.connection.driver_connection
        args = (
            "test@example.invalid",
            "Admin",
            "Testowy",
            date(1990, 1, 1),
            str(uuid4()),
        )
        assert provision(db, *args)
        assert not provision(db, *args)
        stored = one(db, "SELECT password_hash FROM users WHERE email=%s", (args[0],))[
            "password_hash"
        ]
        assert stored.startswith("$argon2id$") and PasswordHasher().verify(
            stored, args[-1]
        )


def race(engine, function, *args):
    ready = Barrier(2)

    def worker():
        with engine.begin() as c:
            db = c.connection.driver_connection
            pid = one(db, "SELECT pg_backend_pid() pid")["pid"]
            ready.wait(timeout=8)
            return pid, function(db, *args)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: worker(), range(2)))
    assert results[0][0] != results[1][0]
    assert sorted(r[1] for r in results) == [False, True]


def test_refund_and_duplicate_confirmations(database):
    now = datetime(2026, 11, 29, 12, tzinfo=WARSAW)

    def run(fn, *args):
        with database.begin() as c:
            return fn(c.connection.driver_connection, *args)

    def scalar(statement, *args):
        with database.begin() as c:
            return c.exec_driver_sql(statement, args).scalar_one()

    def balance():
        return scalar("SELECT sum(delta_units) FROM loyalty_transactions")

    run(customer, now)
    first = run(checkout, "TEST-31", "forest", 31, 0, now)
    assert scalar("SELECT payment_grosz FROM orders WHERE id=%s", first) == 223975
    race(database, verify_demo_payment, first, now)
    race(database, apply_demo_change, first, "classic", 1, now)
    assert balance() == 1700
    lot = scalar("SELECT lot_id FROM loyalty_transactions WHERE order_id=%s", first)
    expires = scalar("SELECT expires_on FROM loyalty_point_lots WHERE id=%s", lot)
    tomorrow = now + timedelta(days=1)
    second = run(checkout, "TEST-01", "classic", 1, 1700, tomorrow, lot)
    assert scalar("SELECT payment_grosz FROM orders WHERE id=%s", second) == 4800
    # Próba użycia tej samej partii po raz drugi musi wycofać całe zamówienie.
    with pytest.raises((IntegrityError, CheckViolation)):
        run(checkout, "TEST-ROLLBACK", "classic", 1, 1700, tomorrow, lot)
    assert scalar("SELECT count(*) FROM orders WHERE order_number='TEST-ROLLBACK'") == 0
    race(database, verify_demo_payment, second, tomorrow)
    assert balance() == 0
    race(database, apply_demo_change, first, None, 2, tomorrow)
    assert balance() == 5525
    race(database, apply_demo_change, second, None, 1, tomorrow)
    assert balance() == 12025
    assert (
        scalar(
            "SELECT delta_units FROM loyalty_transactions WHERE order_id=%s AND kind='RESTORE' AND lot_id=%s",
            second,
            lot,
        )
        == 1700
    )
    assert (
        scalar("SELECT expires_on FROM loyalty_point_lots WHERE id=%s", lot) == expires
    )
    assert (
        scalar(
            "SELECT delta_units FROM loyalty_transactions WHERE order_id=%s AND kind='GRANT'",
            second,
        )
        == 4800
    )
    assert scalar("SELECT count(*) FROM payment_events") == 2
    assert scalar("SELECT count(*) FROM order_change_history") == 3
    assert (
        scalar("SELECT sum(funded_units-returned_units) FROM meal_funding") == 30 * 7225
    )
    with pytest.raises((IntegrityError, CheckViolation)), database.begin() as c:
        c.exec_driver_sql(
            """UPDATE meal_funding SET funded_units=funded_units+1
            WHERE payment_id=(SELECT id FROM payments WHERE order_id=%s)""",
            (second,),
        )
    with pytest.raises((IntegrityError, CheckViolation)), database.begin() as c:
        c.exec_driver_sql(
            "UPDATE loyalty_transactions SET delta_units=1 WHERE kind='GRANT'"
        )
