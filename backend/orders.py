"""Potwierdzanie wyceny i rozliczanie zamówień w jednej transakcji PostgreSQL."""

from collections import deque
from datetime import UTC, date, datetime, time, timedelta
from hashlib import sha256
from uuid import UUID, uuid4

from api_common import WARSAW, ServiceError, missing, rows, split
from delivery_dates import DeliveryWindow
from order_quotes import VariantChoice, menu_snapshot, price_for_order
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict


class ConfirmQuote(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quote_id: UUID


def conflict(code, message):
    return ServiceError(409, code, message)


def changed():
    return conflict(
        "QUOTE_CHANGED", "Warunki wyceny uległy zmianie. Pobierz nową wycenę."
    )


def expire_holds(conn, wallet, user, now):
    conn.exec_driver_sql(
        """UPDATE loyalty_reservations SET status='EXPIRED'
        WHERE wallet_id=%s AND status='HELD' AND expires_at<=%s""",
        (wallet, now),
    )
    conn.exec_driver_sql(
        """WITH expired AS (UPDATE order_modifications SET status='EXPIRED'
        WHERE order_id IN (SELECT id FROM orders WHERE user_id=%s)
        AND status='PENDING_PAYMENT' AND expires_at<=%s RETURNING id)
        UPDATE payments SET status='EXPIRED' WHERE status='PENDING'
        AND modification_id IN (SELECT id FROM expired)""",
        (user, now),
    )
    expired = rows(
        conn,
        """UPDATE orders SET status='EXPIRED' WHERE user_id=%s
        AND status='PENDING_PAYMENT' AND expires_at<=%s RETURNING id""",
        user,
        now,
    )
    if expired:
        ids = [row["id"] for row in expired]
        conn.exec_driver_sql(
            "UPDATE payments SET status='EXPIRED' WHERE order_id=ANY(%s) AND status='PENDING'",
            (ids,),
        )
        conn.exec_driver_sql(
            "UPDATE discount_tokens SET reserved_order_id=NULL WHERE reserved_order_id=ANY(%s) AND used_order_id IS NULL",
            (ids,),
        )


def checked_terms(conn, quote, user, limits, now):
    choices, snap = quote["choices"], quote["price_snapshot"]
    if "dates" not in choices or "menus" not in snap:
        raise changed()
    dates = [date.fromisoformat(d) for d in choices["dates"]]
    day = now.astimezone(WARSAW).date()
    window = DeliveryWindow.starting_today(day, limits)
    if len(dates) > limits.max_days or any(
        window.blocked_reason(d, choices["skip_weekends"]) for d in dates
    ):
        raise changed()
    address = rows(
        conn,
        """SELECT a.*, r.radius_km FROM addresses a JOIN delivery_regions r ON r.id=a.region_id
        WHERE a.id=%s AND a.user_id=%s AND a.archived_at IS NULL FOR SHARE OF a,r""",
        quote["address_id"],
        user,
    )
    if not address:
        raise changed()
    addr = address[0]
    if (
        addr["updated_at"] != datetime.fromisoformat(choices["address_version"])
        or addr["verified_at"] != datetime.fromisoformat(choices["address_verified_at"])
        or addr["distance_km"] > addr["radius_km"]
    ):
        raise changed()
    choice = VariantChoice(variant_id=quote["variant_id"])
    if quote["promotion_id"]:
        choice.promotion_id = quote["promotion_id"]
    try:
        preview, variant, rules = price_for_order(conn, user, choice, len(dates), day)
        days, menus = menu_snapshot(conn, variant, dates, rules)
    except ServiceError as exc:
        if exc.status == 404 or exc.code == "MENU_UNAVAILABLE":
            raise changed() from exc
        raise
    price = {k: snap[k] for k in preview["price"]}
    if (
        any(
            price[k] != preview["price"][k]
            for k in ("net_grosz", "base_grosz", "applied_percent", "applied_discount")
        )
        or price["net_grosz"] - price["points_used_units"] * rules["point_unit_grosz"]
        != price["payable_grosz"]
        or rules["slot_percent"] != snap["slot_percent"]
        or menus != snap["menus"]
        or [str(d["id"]) for d in days] != choices["delivery_menus"]
    ):
        raise changed()
    address_copy = {
        k: addr[k]
        for k in (
            "label",
            "city",
            "postal_code",
            "street",
            "building",
            "apartment",
            "instructions",
        )
        if addr[k] is not None
    }
    return price, variant["name"], days, address_copy


def select_lots(conn, wallet, units, now):
    if not units:
        return []
    lots = rows(
        conn,
        """SELECT l.id,l.expires_on,
        coalesce((SELECT sum(t.delta_units) FROM loyalty_transactions t WHERE t.lot_id=l.id),0)
        - coalesce((SELECT sum(a.units) FROM loyalty_point_allocations a JOIN loyalty_reservations r
          ON r.id=a.reservation_id WHERE a.lot_id=l.id AND r.status='HELD'),0) AS available
        FROM loyalty_point_lots l WHERE wallet_id=%s AND issued_at<=%s AND expires_on>%s
        ORDER BY expires_on,issued_at,l.id FOR UPDATE OF l""",
        wallet,
        now,
        now.astimezone(WARSAW).date(),
    )
    chosen = []
    for lot in lots:
        amount = min(units, int(lot["available"]))
        if amount > 0:
            chosen.append((lot["id"], amount, lot["expires_on"]))
            units -= amount
        if not units:
            break
    if units:
        raise conflict(
            "POINTS_UNAVAILABLE", "Saldo punktów uległo zmianie. Pobierz nową wycenę."
        )
    return chosen


def write_deliveries(conn, order_id, quote, price, diet_name, days, address, now):
    snap = quote["price_snapshot"]
    day_rows, meal_rows, portions = [], [], []
    for day, amount in zip(
        days, split(price["net_grosz"], [1] * len(days)), strict=True
    ):
        ident = uuid4()
        menu = snap["menus"][str(day["id"])]
        day_rows.append(
            (
                ident,
                order_id,
                day["delivery_date"],
                quote["variant_id"],
                day["id"],
                amount,
                amount,
                Jsonb(menu["actual"]),
                Jsonb(address),
                diet_name,
                now,
                now,
            )
        )
        for meal, value in zip(
            menu["meals"], split(amount, snap["slot_percent"]), strict=True
        ):
            meal_id = uuid4()
            meal_rows.append(
                (
                    meal_id,
                    ident,
                    meal["meal_id"],
                    meal["category"],
                    value,
                    meal["name"],
                    meal["weight_g"],
                    Jsonb(meal["nutrition"]),
                    Jsonb(meal["ingredients"]),
                    Jsonb(meal["allergens"]),
                    meal["image_reference"],
                )
            )
            portions.append((meal_id, value))
    conn.exec_driver_sql(
        """INSERT INTO order_days(id,order_id,delivery_date,variant_id,daily_menu_id,version,status,
        original_value_grosz,settled_value_grosz,nutrition_snapshot,address_snapshot,diet_name_snapshot,created_at,updated_at)
        VALUES (%s,%s,%s,%s,%s,1,'SCHEDULED',%s,%s,%s,%s,%s,%s,%s)""",
        day_rows,
    )
    conn.exec_driver_sql(
        """INSERT INTO order_day_meals(id,day_id,meal_id,slot,included,allocated_grosz,name,weight_g,
        nutrition_snapshot,ingredients_snapshot,allergens_snapshot,image_reference)
        VALUES (%s,%s,%s,%s,true,%s,%s,%s,%s,%s,%s,%s)""",
        meal_rows,
    )
    return portions


def book_points(
    conn, wallet, order_id, lots, paid, portions, now, expires, modification_id=None
):
    reservation = uuid4()
    conn.exec_driver_sql(
        """INSERT INTO loyalty_reservations(id,wallet_id,order_id,modification_id,status,created_at,expires_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s)""",
        (
            reservation,
            wallet,
            None if modification_id else order_id,
            modification_id,
            "CONSUMED" if paid else "HELD",
            now,
            expires,
        ),
    )
    funds = deque()
    for lot, units, _ in lots:
        tx = None
        if paid:
            tx = uuid4()
            conn.exec_driver_sql(
                """INSERT INTO loyalty_transactions(id,lot_id,order_id,modification_id,kind,delta_units,event_key,occurred_at)
                VALUES (%s,%s,%s,%s,'SPEND',%s,%s,%s)""",
                (
                    tx,
                    lot,
                    order_id,
                    modification_id,
                    -units,
                    f"spend/{modification_id or order_id}/{lot}",
                    now,
                ),
            )
        allocation = uuid4()
        conn.exec_driver_sql(
            """INSERT INTO loyalty_point_allocations(id,reservation_id,lot_id,units,spend_tx_id)
            VALUES (%s,%s,%s,%s,%s)""",
            (allocation, reservation, lot, units, tx),
        )
        funds.append((allocation, units))
    if paid:
        # Every grosz of a fully paid portion is covered by one of the consumed FEFO lots.
        sources = []
        for meal_id, remaining in portions:
            while remaining:
                allocation, available = funds.popleft()
                used = min(remaining, available)
                sources.append((uuid4(), meal_id, allocation, used))
                remaining -= used
                if used < available:
                    funds.appendleft((allocation, available - used))
        if sources:
            conn.exec_driver_sql(
                """INSERT INTO meal_funding(id,day_meal_id,allocation_id,funded_units,returned_units)
                                    VALUES (%s,%s,%s,%s,0)""",
                sources,
            )


def lock_wallet(conn, user):
    # A wallet write serializes all purchase attempts by this owner. A concurrent
    # SERIALIZABLE transaction retries with a fresh view of the committed result.
    return conn.exec_driver_sql(
        """INSERT INTO loyalty_wallets(id,user_id,created_at)
        VALUES (%s,%s,now()) ON CONFLICT (user_id) DO UPDATE SET user_id=excluded.user_id RETURNING id""",
        (uuid4(), user),
    ).scalar_one()


def confirm(conn, user, quote_id, client_key, limits):
    wallet = lock_wallet(conn, user)
    fingerprint = sha256(quote_id.bytes).hexdigest()
    prior = rows(
        conn,
        """SELECT request_hash,response_snapshot FROM idempotency_keys
        WHERE user_id=%s AND operation='createOrder' AND client_key=%s""",
        user,
        client_key,
    )
    if prior:
        if prior[0]["request_hash"] != fingerprint:
            raise conflict(
                "IDEMPOTENCY_KEY_REUSED",
                "Ten klucz został użyty do potwierdzenia innej wyceny.",
            )
        return prior[0]["response_snapshot"]
    quotes = rows(
        conn,
        "SELECT * FROM order_quotes WHERE id=%s AND user_id=%s FOR UPDATE",
        quote_id,
        user,
    )
    if not quotes:
        raise missing()
    quote = quotes[0]
    if rows(conn, "SELECT id FROM orders WHERE quote_id=%s", quote_id):
        raise conflict("QUOTE_ALREADY_USED", "Ta wycena ma już zamówienie.")
    now = conn.exec_driver_sql("SELECT clock_timestamp()").scalar_one().astimezone(UTC)
    if quote["expires_at"] <= now:
        raise conflict("QUOTE_EXPIRED", "Wycena wygasła. Pobierz nową wycenę.")
    expire_holds(conn, wallet, user, now)
    price, name, days, address = checked_terms(conn, quote, user, limits, now)
    lots = select_lots(conn, wallet, price["points_used_units"], now)
    expires = now + timedelta(minutes=15)
    if lots:
        expires = min(expires, datetime.combine(lots[0][2], time.min, WARSAW))
    if quote["promotion_id"]:
        valid_until = conn.exec_driver_sql(
            "SELECT expires_at FROM discount_tokens WHERE id=%s FOR UPDATE",
            (quote["promotion_id"],),
        ).scalar_one()
        expires = min(expires, valid_until)
    paid = price["payable_grosz"] == 0
    status = "ACTIVE" if paid else "PENDING_PAYMENT"
    ident = uuid4()
    number = f"DU-{ident.hex.upper()}"
    conn.exec_driver_sql(
        """INSERT INTO orders(id,user_id,quote_id,order_number,initial_variant_id,initial_days_count,
        base_grosz,discount_percent,discount_grosz,points_used_units,payment_grosz,renewal_token_id,status,created_at,expires_at,paid_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (
            ident,
            user,
            quote_id,
            number,
            quote["variant_id"],
            len(days),
            price["base_grosz"],
            price["applied_percent"],
            price["discount_grosz"],
            price["points_used_units"],
            price["payable_grosz"],
            quote["promotion_id"],
            status,
            now,
            expires,
            now if paid else None,
        ),
    )
    portions = write_deliveries(conn, ident, quote, price, name, days, address, now)
    if lots:
        book_points(conn, wallet, ident, lots, paid, portions, now, expires)
    if quote["promotion_id"]:
        updated = conn.exec_driver_sql(
            """UPDATE discount_tokens SET reserved_order_id=%s,used_order_id=%s
            WHERE id=%s AND user_id=%s AND expires_at>clock_timestamp() AND used_order_id IS NULL
            AND reserved_order_id IS NULL""",
            (
                None if paid else ident,
                ident if paid else None,
                quote["promotion_id"],
                user,
            ),
        )
        if updated.rowcount != 1:
            raise changed()
    if paid:
        # The worker can resolve this event by order id. The queue needs no private payload.
        conn.exec_driver_sql(
            """INSERT INTO notification_outbox(id,user_id,event_key,template,encrypted_payload,
            status,attempts,next_attempt_at,created_at) VALUES (%s,%s,%s,'ORDER_CONFIRMED','','PENDING',0,%s,%s)""",
            (uuid4(), user, f"order-confirmed/{ident}", now, now),
        )
    conn.exec_driver_sql(
        """INSERT INTO audit_logs(id,actor_id,action,entity_type,entity_id,request_id,occurred_at)
        VALUES (%s,%s,'ORDER_CREATED','ORDER',%s,%s,%s)""",
        (uuid4(), user, ident, client_key, now),
    )
    result = {
        "id": str(ident),
        "number": number,
        "status": status,
        "initial_variant_id": str(quote["variant_id"]),
        "day_count": len(days),
        "price": price,
        "created_at": now.isoformat(),
    }
    if paid:
        result["paid_at"] = now.isoformat()
    end = conn.exec_driver_sql("SELECT clock_timestamp()").scalar_one()
    if (
        end >= quote["expires_at"]
        or end >= expires
        or end.astimezone(WARSAW).date() != now.astimezone(WARSAW).date()
    ):
        raise conflict(
            "QUOTE_EXPIRED", "Czas potwierdzenia minął. Pobierz nową wycenę."
        )
    conn.exec_driver_sql(
        """INSERT INTO idempotency_keys(id,user_id,operation,client_key,request_hash,http_status,
        response_snapshot,created_at) VALUES (%s,%s,'createOrder',%s,%s,201,%s,%s)""",
        (uuid4(), user, client_key, fingerprint, Jsonb(result), now),
    )
    return result
