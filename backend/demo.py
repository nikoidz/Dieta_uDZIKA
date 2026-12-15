"""Fikcyjne zamówienia i transakcje odbiorowe. Wyłącznie do lokalnych demonstracji."""

import argparse
import os
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from api_common import split
from catalog import SLOTS, insert, uid
from db import database_url, engine
from delivery_jobs import complete_deliveries
from point_jobs import process_wallet
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from renewals import enqueue_due
from sqlalchemy.engine import make_url

WARSAW = ZoneInfo("Europe/Warsaw")
CUSTOMER = uid("demo", "client")
WALLET = uid("demo", "wallet")
ADDRESS = uid("demo", "address")
WEIGHTS = [25, 10, 35, 10, 20]


@dataclass(frozen=True)
class DemoAccount:
    user: UUID
    wallet: UUID
    address: UUID
    first_name: str
    last_name: str
    email: str


PRIMARY = DemoAccount(
    CUSTOMER, WALLET, ADDRESS, "Klient", "Demonstracyjny", "klient@example.invalid"
)
PRESENTATION = DemoAccount(
    uid("demo", "presentation"),
    uid("demo", "presentation-wallet"),
    uid("demo", "presentation-address"),
    "Ola",
    "Pokazowa",
    "pokaz@dietaudzika.test",
)


def one(conn, query, args=()):
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(query, args).fetchone()


def all_rows(conn, query, args=()):
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(query, args).fetchall()


def create(conn, table, ident, **fields):
    insert(conn, table, [dict(id=ident, **fields)])
    return ident


def customer(conn, now, account=PRIMARY):
    create(
        conn,
        "users",
        account.user,
        first_name=account.first_name,
        last_name=account.last_name,
        birth_date="1990-01-01",
        email=account.email,
        password_hash="!",
        role="CUSTOMER",
        account_status="ACTIVE",
        email_verified=True,
        created_at=now,
        updated_at=now,
    )
    create(
        conn, "loyalty_wallets", account.wallet, user_id=account.user, created_at=now
    )
    create(
        conn,
        "addresses",
        account.address,
        user_id=account.user,
        label="Adres pokazowy",
        city="Warszawa",
        postal_code="00-001",
        street="Przykładowa",
        building="1",
        is_default=True,
        region_id=uid("delivery_regions", "756135"),
        distance_km=0,
        latitude=52.22977,
        longitude=21.01178,
        verified_at=now,
        updated_at=now,
    )


def menu(conn, diet, date):
    row = one(
        conn,
        """SELECT m.id FROM daily_menus m JOIN menu_cycles c ON c.id=m.cycle_id
        WHERE m.diet_id=%s AND %s BETWEEN c.effective_from AND coalesce(c.effective_until,'infinity')
        AND m.cycle_day=1+mod(mod(%s-c.reference_date,28)+28,28)""",
        (uid("diets", diet), date, date),
    )
    return row["id"]


def snapshot_meals(conn, day, menu_id, value):
    amounts = split(value, WEIGHTS)
    for slot, amount, weight in zip(SLOTS, amounts, WEIGHTS):
        meal = one(
            conn,
            """SELECT m.* FROM daily_menu_meals d JOIN meals m ON m.id=d.meal_id
            WHERE d.daily_menu_id=%s AND d.slot=%s""",
            (menu_id, slot),
        )
        ingredients = all_rows(
            conn,
            """SELECT i.id,i.name,mi.grams,i.kcal_100g,i.protein_100g,i.fat_100g,
            i.carbs_100g,i.fibre_100g FROM meal_ingredients mi JOIN ingredients i ON i.id=mi.ingredient_id
            WHERE mi.meal_id=%s ORDER BY i.id""",
            (meal["id"],),
        )
        factor = (2000 * weight) / sum(i["grams"] * i["kcal_100g"] for i in ingredients)
        portion = [
            {
                "id": str(i["id"]),
                "name": i["name"],
                "grams": float(round(i["grams"] * factor, 2)),
            }
            for i in ingredients
        ]
        nutrition = {
            key: float(
                round(
                    sum(
                        i["grams"] * factor * i[key + "_100g"] / 100
                        for i in ingredients
                    ),
                    2,
                )
            )
            for key in ("kcal", "protein", "fat", "carbs", "fibre")
        }
        allergens = all_rows(
            conn,
            """SELECT DISTINCT a.code FROM meal_ingredients mi
            JOIN ingredient_allergens ia USING (ingredient_id) JOIN allergens a ON a.id=ia.allergen_id
            WHERE mi.meal_id=%s ORDER BY a.code""",
            (meal["id"],),
        )
        ident = uid(day, slot)
        fields = {
            "day_id": day,
            "meal_id": meal["id"],
            "slot": slot,
            "included": True,
            "allocated_grosz": amount,
            "name": meal["name"],
            "weight_g": sum(i["grams"] for i in portion),
            "nutrition_snapshot": Jsonb(nutrition),
            "ingredients_snapshot": Jsonb(portion),
            "allergens_snapshot": Jsonb([a["code"] for a in allergens]),
            "image_reference": meal["image_reference"],
        }
        create(conn, "order_day_meals", ident, **fields)
        conn.execute(
            """UPDATE order_day_meals SET meal_id=%(meal_id)s, allocated_grosz=%(allocated_grosz)s,
            name=%(name)s, weight_g=%(weight_g)s, nutrition_snapshot=%(nutrition_snapshot)s,
            ingredients_snapshot=%(ingredients_snapshot)s, allergens_snapshot=%(allergens_snapshot)s,
            image_reference=%(image_reference)s WHERE id=%(id)s""",
            dict(fields, id=ident),
        )
    conn.execute(
        """UPDATE order_days SET nutrition_snapshot=(SELECT jsonb_object_agg(nutrient, quantity)
        FROM (SELECT nutrient,sum(val::numeric) quantity FROM order_day_meals m,
        jsonb_each_text(m.nutrition_snapshot) AS n(nutrient,val)
        WHERE m.day_id=%s AND included GROUP BY nutrient) totals) WHERE id=%s""",
        (day, day),
    )


def checkout(conn, number, diet, count, points, now, lot=None, *, account=PRIMARY):
    """Tworzy wycenę i oczekującą płatność fikcyjnego klienta przy 2000 kcal."""
    price = one(conn, "SELECT base_price_grosz,name FROM diets WHERE slug=%s", (diet,))
    daily = price["base_price_grosz"] + 1600
    percent = 15 if count >= 31 else 10 if count >= 21 else 5 if count >= 11 else 0
    base = daily * count
    net = base - (base * percent + 50) // 100
    order = uid("demo-order", number)
    variant = uid("diet_variants", (diet, 2000))
    first = now.date() + timedelta(days=5)
    expires = now + timedelta(minutes=15)
    quote = create(
        conn,
        "order_quotes",
        uid(order, "quote"),
        user_id=account.user,
        variant_id=variant,
        address_id=account.address,
        choices=Jsonb({"days": count, "first": first.isoformat()}),
        price_snapshot=Jsonb({"base_grosz": base, "net_grosz": net}),
        expires_at=expires,
        created_at=now,
    )
    create(
        conn,
        "orders",
        order,
        user_id=account.user,
        quote_id=quote,
        order_number=number,
        initial_variant_id=variant,
        initial_days_count=count,
        base_grosz=base,
        discount_percent=percent,
        discount_grosz=base - net,
        points_used_units=points,
        payment_grosz=net - points,
        status="PENDING_PAYMENT",
        created_at=now,
        expires_at=expires,
    )
    for i, value in enumerate(split(net, [1] * count)):
        date = first + timedelta(days=i)
        menu_id = menu(conn, diet, date)
        day = create(
            conn,
            "order_days",
            uid(order, i),
            order_id=order,
            delivery_date=date,
            variant_id=variant,
            daily_menu_id=menu_id,
            version=1,
            status="SCHEDULED",
            original_value_grosz=value,
            settled_value_grosz=value,
            nutrition_snapshot=Jsonb({}),
            address_snapshot=Jsonb(
                {"city": "Warszawa", "street": "Przykładowa", "building": "1"}
            ),
            diet_name_snapshot=price["name"],
            created_at=now,
            updated_at=now,
        )
        snapshot_meals(conn, day, menu_id, value)
    if points:
        reservation = create(
            conn,
            "loyalty_reservations",
            uid(order, "reservation"),
            wallet_id=account.wallet,
            order_id=order,
            status="HELD",
            created_at=now,
            expires_at=expires,
        )
        create(
            conn,
            "loyalty_point_allocations",
            uid(order, "allocation"),
            reservation_id=reservation,
            lot_id=lot,
            units=points,
        )
    create(
        conn,
        "payments",
        uid(order, "payment"),
        order_id=order,
        provider="DEMO",
        session_id=str(order),
        amount_grosz=net - points,
        currency="PLN",
        status="PENDING",
        created_at=now,
    )
    return order


def lock_demo_order(conn, order):
    wallet = one(
        conn,
        """SELECT w.id FROM loyalty_wallets w JOIN orders o ON o.user_id=w.user_id
        JOIN payments p ON p.order_id=o.id AND p.provider='DEMO'
        WHERE o.id=%s FOR UPDATE OF w""",
        (order,),
    )
    if not wallet:
        raise ValueError("Brak zamówienia z płatnością demonstracyjną.")
    purchase = one(conn, "SELECT * FROM orders WHERE id=%s FOR UPDATE", (order,))
    return purchase, wallet["id"]


def verify_demo_payment(conn, order, now):
    record, _ = lock_demo_order(conn, order)
    payment = one(
        conn,
        "SELECT * FROM payments WHERE order_id=%s AND provider='DEMO' FOR UPDATE",
        (order,),
    )
    if payment["status"] == "VERIFIED":
        return False
    if payment["status"] != "PENDING" or record["expires_at"] <= now:
        raise ValueError("Płatność poza terminem")
    allocation = one(
        conn,
        """SELECT a.* FROM loyalty_point_allocations a JOIN loyalty_reservations r
                              ON r.id=a.reservation_id WHERE r.order_id=%s AND r.status='HELD'""",
        (order,),
    )
    points = record["points_used_units"]
    if points:
        tx = create(
            conn,
            "loyalty_transactions",
            uid(order, "spend"),
            lot_id=allocation["lot_id"],
            order_id=order,
            kind="SPEND",
            delta_units=-points,
            event_key=f"spend/{order}",
            occurred_at=now,
        )
        conn.execute(
            "UPDATE loyalty_point_allocations SET spend_tx_id=%s WHERE id=%s",
            (tx, allocation["id"]),
        )
        conn.execute(
            "UPDATE loyalty_reservations SET status='CONSUMED' WHERE id=%s",
            (allocation["reservation_id"],),
        )
    meals = all_rows(
        conn,
        """SELECT m.id,m.allocated_grosz FROM order_day_meals m JOIN order_days d ON d.id=m.day_id
        WHERE d.order_id=%s ORDER BY d.delivery_date,array_position(%s,m.slot)""",
        (order, list(SLOTS)),
    )
    for meal, used in zip(meals, split(points, [m["allocated_grosz"] for m in meals])):
        for column, ident, amount in (
            ("allocation_id", allocation["id"] if allocation else None, used),
            ("payment_id", payment["id"], meal["allocated_grosz"] - used),
        ):
            if amount:
                create(
                    conn,
                    "meal_funding",
                    uid(meal["id"], column),
                    day_meal_id=meal["id"],
                    funded_units=amount,
                    returned_units=0,
                    **{column: ident},
                )
    create(
        conn,
        "payment_events",
        uid(order, "verified"),
        payment_id=payment["id"],
        event_key=f"demo/{order}",
        kind="DEMO_VERIFICATION",
        received_at=now,
        processed_at=now,
        result="VERIFIED",
    )
    conn.execute(
        "UPDATE payments SET status='VERIFIED',verified_at=%s WHERE id=%s",
        (now, payment["id"]),
    )
    conn.execute(
        "UPDATE orders SET status='ACTIVE',paid_at=%s WHERE id=%s", (now, order)
    )
    return True


def apply_demo_change(conn, order, target_diet, expected_version, now):
    """Jedna testowa dostawa. Identyfikator potwierdzenia zależy od wersji i operacji."""
    day = uid(order, 0)
    change = uid(day, expected_version, target_diet or "cancel")
    purchase, wallet = lock_demo_order(conn, order)
    before = one(conn, "SELECT * FROM order_days WHERE id=%s FOR UPDATE", (day,))
    if one(
        conn, "SELECT id FROM order_change_history WHERE modification_id=%s", (change,)
    ):
        return False
    if (
        before["version"] != expected_version
        or before["status"] != "SCHEDULED"
        or purchase["status"] != "ACTIVE"
        or before["delivery_date"] < now.date() + timedelta(days=4)
    ):
        raise ValueError("Dostawa poza zakresem zmiany")
    new_value = 0
    if target_diet:
        diet = one(conn, "SELECT * FROM diets WHERE slug=%s", (target_diet,))
        gross = diet["base_price_grosz"] + 1600
        new_value = gross - (gross * purchase["discount_percent"] + 50) // 100
    refund = before["settled_value_grosz"] - new_value
    if refund <= 0:
        raise ValueError("Scenariusz obejmuje wyłącznie zwrot")
    create(
        conn,
        "order_modifications",
        change,
        order_id=order,
        actor_id=purchase["user_id"],
        kind="CHANGE_DIET" if target_diet else "CANCEL_DAY",
        status="APPLIED",
        requested_points_units=0,
        refund_units=refund,
        surcharge_grosz=0,
        payable_grosz=0,
        created_at=now,
        expires_at=now,
        applied_at=now,
    )
    sources = defaultdict(int)
    for slot, remaining in zip(SLOTS, split(new_value, WEIGHTS)):
        meal = uid(day, slot)
        funding = all_rows(
            conn,
            """SELECT f.*,a.lot_id FROM meal_funding f LEFT JOIN loyalty_point_allocations a
            ON a.id=f.allocation_id WHERE f.day_meal_id=%s ORDER BY f.id FOR UPDATE OF f""",
            (meal,),
        )
        available = [f["funded_units"] - f["returned_units"] for f in funding]
        for f, amount in zip(funding, split(sum(available) - remaining, available)):
            if amount:
                sources[f["lot_id"]] += amount
                conn.execute(
                    "UPDATE meal_funding SET returned_units=returned_units+%s WHERE id=%s",
                    (amount, f["id"]),
                )
    if sum(sources.values()) != refund:
        raise ValueError("Niezgodne finansowanie dostawy")
    for lot, amount in sources.items():
        kind = "RESTORE" if lot else "GRANT"
        if lot is None:
            lot = uid(change, "grant")
            expires = one(
                conn,
                "SELECT (%s::date + interval '1 year')::date AS date",
                (now.date(),),
            )["date"]
            create(
                conn,
                "loyalty_point_lots",
                lot,
                wallet_id=wallet,
                initial_units=amount,
                issued_at=now,
                expires_on=expires,
            )
        event = f"{change}/{lot}/{kind}"
        create(
            conn,
            "loyalty_transactions",
            uid(event),
            lot_id=lot,
            day_id=day,
            order_id=order,
            modification_id=change,
            kind=kind,
            delta_units=amount,
            event_key=event,
            occurred_at=now,
        )
        if (
            one(conn, "SELECT expires_on FROM loyalty_point_lots WHERE id=%s", (lot,))[
                "expires_on"
            ]
            <= now.date()
        ):
            create(
                conn,
                "loyalty_transactions",
                uid(event, "expire"),
                lot_id=lot,
                day_id=day,
                order_id=order,
                modification_id=change,
                kind="EXPIRE",
                delta_units=-amount,
                event_key=event + "/expire",
                occurred_at=now,
            )
    state = "SCHEDULED" if target_diet else "CANCELLED"
    if target_diet:
        menu_id = menu(conn, target_diet, before["delivery_date"])
        snapshot_meals(conn, day, menu_id, new_value)
        conn.execute(
            "UPDATE order_days SET variant_id=%s,daily_menu_id=%s,diet_name_snapshot=%s WHERE id=%s",
            (uid("diet_variants", (target_diet, 2000)), menu_id, diet["name"], day),
        )
    else:
        conn.execute(
            "UPDATE order_day_meals SET included=false WHERE day_id=%s", (day,)
        )
        if not one(
            conn,
            "SELECT id FROM order_days WHERE order_id=%s AND id<>%s AND status<>'CANCELLED'",
            (order, day),
        ):
            conn.execute("UPDATE orders SET status='CANCELLED' WHERE id=%s", (order,))
    previous = Jsonb(
        {
            "value": before["settled_value_grosz"],
            "diet": before["diet_name_snapshot"],
            "status": before["status"],
        }
    )
    after = Jsonb(
        {
            "value": new_value,
            "diet": diet["name"] if target_diet else before["diet_name_snapshot"],
            "status": state,
        }
    )
    conn.execute(
        "UPDATE order_days SET version=version+1,status=%s,settled_value_grosz=%s,updated_at=%s WHERE id=%s",
        (state, new_value, now, day),
    )
    create(
        conn,
        "modification_days",
        uid(change, "day"),
        modification_id=change,
        day_id=day,
        expected_version=expected_version,
        proposed_snapshot=after,
        previous_snapshot=previous,
    )
    create(
        conn,
        "order_change_history",
        uid(change, "history"),
        modification_id=change,
        day_id=day,
        actor_id=purchase["user_id"],
        before_snapshot=previous,
        after_snapshot=after,
        refund_units=refund,
        surcharge_grosz=0,
        occurred_at=now,
    )
    return True


def populate_demo(conn, now):
    conn.execute("SELECT pg_advisory_xact_lock(28111990)")
    if one(conn, "SELECT id FROM orders WHERE order_number='DEMO-31'"):
        return
    customer(conn, now)
    other = uid("demo", "second-client")
    create(
        conn,
        "users",
        other,
        first_name="Osoba",
        last_name="Przykładowa",
        birth_date="1992-06-01",
        email="osoba@example.invalid",
        password_hash="!",
        role="CUSTOMER",
        account_status="ACTIVE",
        email_verified=True,
        created_at=now,
        updated_at=now,
    )
    create(conn, "loyalty_wallets", uid(other, "wallet"), user_id=other, created_at=now)
    first = checkout(conn, "DEMO-31", "forest", 31, 0, now)
    verify_demo_payment(conn, first, now)
    apply_demo_change(conn, first, "classic", 1, now)
    original = uid(uid(uid(first, 0), 1, "classic"), "grant")
    next_day = now + timedelta(days=1)
    second = checkout(conn, "DEMO-01", "classic", 1, 1700, next_day, original)
    verify_demo_payment(conn, second, next_day)
    apply_demo_change(conn, first, None, 2, next_day)
    apply_demo_change(conn, second, None, 1, next_day)
    past = now - timedelta(days=12)
    completed = checkout(conn, "DEMO-HIST", "classic", 1, 0, past)
    verify_demo_payment(conn, completed, past)
    conn.execute(
        "UPDATE order_days SET status='COMPLETED' WHERE order_id=%s", (completed,)
    )
    conn.execute(
        "UPDATE orders SET status='COMPLETED',completed_at=%s WHERE id=%s",
        (past + timedelta(days=5), completed),
    )


def opening_points(conn, today):
    # Saldo przeniesione z historii sprzed pierwszej dostępnej wersji jadłospisu.
    for days, units in ((-1, 500), (7, 1200), (30, 2300)):
        target = today + timedelta(days=days)
        # 29 lutego nie ma odpowiednika w poprzednim roku.
        expires = (
            target.replace(day=28) if (target.month, target.day) == (2, 29) else target
        )
        issued = expires.replace(year=expires.year - 1)
        granted_at = datetime.combine(issued, datetime.min.time(), tzinfo=WARSAW)
        lot = create(
            conn,
            "loyalty_point_lots",
            uid(PRESENTATION.wallet, "opening", days),
            wallet_id=PRESENTATION.wallet,
            initial_units=units,
            issued_at=granted_at,
            expires_on=expires,
        )
        create(
            conn,
            "loyalty_transactions",
            uid(lot, "grant"),
            lot_id=lot,
            kind="GRANT",
            delta_units=units,
            event_key=f"demo/opening/{lot}",
            occurred_at=granted_at,
        )


def populate_presentation(connection, now, *, settle=True):
    """Rozszerzenie lokalnego demo o konto do prezentacji z aplikacji Android."""
    conn = connection.connection.driver_connection
    conn.execute("SELECT pg_advisory_xact_lock(28111990)")
    # Konto i wszystkie przykłady powstają w jednej transakcji. Po zmianie hasła,
    # adresu, zamówienia lub usunięciu konta nie odtwarzamy pierwotnego stanu.
    if one(conn, "SELECT id FROM users WHERE id=%s", (PRESENTATION.user,)):
        return False
    if one(
        conn,
        "SELECT id FROM users WHERE lower(email)=%s AND deleted_at IS NULL",
        (PRESENTATION.email,),
    ):
        raise ValueError("Adres pokazowy jest już zajęty przez inne konto.")
    customer(conn, now - timedelta(days=370), PRESENTATION)
    opening_points(conn, now.date())
    for number, diet, count, days_ago in (
        ("POKAZ-HIST", "veggie", 3, 14),
        ("POKAZ-DZIS", "strong", 4, 5),
        ("POKAZ-PLAN", "forest", 8, 0),
    ):
        purchased_at = now - timedelta(days=days_ago)
        order = checkout(
            conn, number, diet, count, 0, purchased_at, account=PRESENTATION
        )
        verify_demo_payment(conn, order, purchased_at)
        if number == "POKAZ-PLAN":
            apply_demo_change(conn, order, None, 1, now)
    if settle:
        complete_deliveries(connection, PRESENTATION.user)
        process_wallet(connection, PRESENTATION.user)
    return True


def presentation_job(connection, job):
    user = PRESENTATION.user
    active = connection.exec_driver_sql(
        """SELECT id FROM users WHERE id=%s AND role='CUSTOMER'
        AND account_status='ACTIVE' AND deleted_at IS NULL FOR SHARE""",
        (user,),
    ).scalar_one_or_none()
    if active is None:
        raise SystemExit(
            "Brak aktywnego konta pokazowego. Sprawdź import --presentation."
        )
    if job == "deliveries":
        days, orders = complete_deliveries(connection, user)
        return f"Zakończone dostawy: {days}. Zamknięte zamówienia: {orders}."
    if job == "points":
        expired, queued = process_wallet(connection, user)
        return f"Wygasłe partie: {expired}. Dodane przypomnienia: {queued}."
    if job == "renewals":
        queued = enqueue_due(connection, user=user)
        return f"Oferty przedłużenia dodane do kolejki wysyłki: {queued}."
    raise ValueError("Nieznane zadanie pokazowe.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--presentation",
        action="store_true",
        help="Dodaj także konto prezentacyjne z dostawami na dziś i jutro.",
    )
    mode.add_argument(
        "--prepare-presentation",
        action="store_true",
        help="Zaimportuj nowe konto pokazowe przed rozliczeniem dostaw i punktów.",
    )
    mode.add_argument(
        "--presentation-job",
        choices=("deliveries", "points", "renewals"),
        help="Uruchom jedno zadanie dla konta pokazowego bez importowania danych.",
    )
    args = parser.parse_args()
    host = make_url(database_url()).host
    local_compose = host == "db" and not os.getenv("DATABASE_URL")
    if not local_compose and host not in ("localhost", "127.0.0.1", "::1"):
        raise SystemExit("Dane demonstracyjne są przeznaczone do lokalnej bazy.")
    importing = args.presentation or args.prepare_presentation
    if (importing or args.presentation_job) and os.getenv(
        "SMTP_MODE", "mailpit"
    ).lower() != "mailpit":
        raise SystemExit("Konto prezentacyjne wymaga lokalnej skrzynki Mailpit.")
    if args.presentation_job:
        with engine().begin() as connection:
            result = presentation_job(connection, args.presentation_job)
        print(result)
        return
    with engine().begin() as connection:
        now = connection.exec_driver_sql("SELECT now()").scalar_one().astimezone(WARSAW)
        populate_demo(connection.connection.driver_connection, now - timedelta(days=1))
        if importing:
            added = populate_presentation(connection, now, settle=args.presentation)
    print("Fikcyjne zamówienia gotowe.")
    if importing:
        if added:
            print(
                f"Ustaw pierwsze hasło przez „Nie pamiętasz hasła?” dla {PRESENTATION.email} w Mailpit."
            )
        else:
            print("Zestaw prezentacyjny był już zaimportowany.")


if __name__ == "__main__":
    main()
