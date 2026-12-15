"""Zatwierdzanie zmian dostaw i księgowanie ich finansowania."""

from collections import defaultdict
from datetime import datetime, time, timedelta
from hashlib import sha256
from uuid import uuid4

from api_common import WARSAW, ServiceError, missing, rows, split
from change_quotes import ChangeInput, funding_changes, portion_value, prepare_change
from fastapi.encoders import jsonable_encoder
from orders import (
    book_points,
    changed,
    conflict,
    expire_holds,
    lock_wallet,
    select_lots,
)
from psycopg.types.json import Jsonb
from pydantic import TypeAdapter

CHANGE_INPUT = TypeAdapter(ChangeInput)


def refund_portions(conn, wallet, change, day_id, reductions, now):
    # Rozdział proporcjonalny zachowuje pochodzenie pieniędzy i terminy partii punktów.
    by_lot = defaultdict(int)
    for meal_id, amount in reductions:
        funding = rows(
            conn,
            """SELECT f.id,a.lot_id,f.funded_units-f.returned_units AS available
            FROM meal_funding f LEFT JOIN loyalty_point_allocations a ON a.id=f.allocation_id
            WHERE f.day_meal_id=%s AND f.funded_units>f.returned_units ORDER BY f.id FOR UPDATE OF f""",
            meal_id,
        )
        available = [f["available"] for f in funding]
        if sum(available) < amount:
            raise conflict(
                "FUNDING_MISMATCH", "Brak pokrycia zwrotu w finansowaniu porcji."
            )
        for source, units in zip(funding, split(amount, available), strict=True):
            if units:
                conn.exec_driver_sql(
                    "UPDATE meal_funding SET returned_units=returned_units+%s WHERE id=%s",
                    (units, source["id"]),
                )
                by_lot[source["lot_id"]] += units

    business_date = now.astimezone(WARSAW).date()
    for original_lot, units in by_lot.items():
        kind = "RESTORE" if original_lot else "GRANT"
        lot = original_lot or uuid4()
        if original_lot:
            expires = conn.exec_driver_sql(
                "SELECT expires_on FROM loyalty_point_lots WHERE id=%s AND wallet_id=%s FOR UPDATE",
                (lot, wallet),
            ).scalar_one()
        else:
            expires = conn.exec_driver_sql(
                """INSERT INTO loyalty_point_lots
                (id,wallet_id,initial_units,issued_at,expires_on)
                VALUES (%s,%s,%s,%s,(%s::date + interval '1 year')::date) RETURNING expires_on""",
                (lot, wallet, units, now, business_date),
            ).scalar_one()
        entries = [(kind, units)]
        if expires <= business_date:
            entries.append(("EXPIRE", -units))
        for entry_kind, delta in entries:
            conn.exec_driver_sql(
                """INSERT INTO loyalty_transactions
                (id,lot_id,order_id,modification_id,day_id,kind,delta_units,event_key,occurred_at)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (
                    uuid4(),
                    lot,
                    change["order_id"],
                    change["id"],
                    day_id,
                    entry_kind,
                    delta,
                    f"change/{change['id']}/{day_id}/{lot}/{entry_kind}",
                    now,
                ),
            )


def apply_delivery(conn, user, change, day_id, now):
    proposed = change["proposed_snapshot"]
    day = proposed["day"]
    conn.exec_driver_sql(
        """UPDATE order_days SET version=%s,status=%s,delivery_date=%s,
        variant_id=coalesce(%s::uuid,variant_id),daily_menu_id=coalesce(%s::uuid,daily_menu_id),
        settled_value_grosz=%s,nutrition_snapshot=%s,address_snapshot=%s,diet_name_snapshot=%s,updated_at=%s
        WHERE id=%s""",
        (
            day["version"],
            day["status"],
            day["date"],
            proposed.get("variant_id"),
            proposed.get("daily_menu_id"),
            day["paid_value_grosz"],
            Jsonb(proposed["actual"]),
            Jsonb(proposed["address"]),
            day["diet_name"],
            now,
            day_id,
        ),
    )
    for portion in proposed["meals"]:
        meal = portion["meal"]
        conn.exec_driver_sql(
            """UPDATE order_day_meals SET meal_id=%s,included=%s,allocated_grosz=%s,
            name=%s,weight_g=%s,nutrition_snapshot=%s,ingredients_snapshot=%s,allergens_snapshot=%s,
            image_reference=%s WHERE id=%s AND day_id=%s""",
            (
                meal["meal_id"],
                portion["included"],
                portion["value_grosz"],
                meal["name"],
                meal["weight_g"],
                Jsonb(meal["nutrition"]),
                Jsonb(meal["ingredients"]),
                Jsonb(meal["allergens"]),
                meal["image_url"],
                portion["id"],
                day_id,
            ),
        )
    if day["status"] == "CANCELLED":
        conn.exec_driver_sql(
            """UPDATE orders SET status='CANCELLED' WHERE id=%s AND NOT EXISTS
            (SELECT 1 FROM order_days WHERE order_id=orders.id AND status<>'CANCELLED')""",
            (change["order_id"],),
        )
    snapshot = {k: proposed[k] for k in ("day", "address", "meals", "actual")}
    conn.exec_driver_sql(
        """INSERT INTO order_change_history
        (id,modification_id,day_id,actor_id,before_snapshot,after_snapshot,refund_units,surcharge_grosz,occurred_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (
            uuid4(),
            change["id"],
            day_id,
            user,
            Jsonb(change["previous_snapshot"]),
            Jsonb(snapshot),
            change["refund_units"],
            change["surcharge_grosz"],
            now,
        ),
    )


def notify_change(conn, user, change_id, template, now):
    conn.exec_driver_sql(
        """INSERT INTO notification_outbox
        (id,user_id,event_key,template,encrypted_payload,status,attempts,next_attempt_at,created_at)
        VALUES (%s,%s,%s,%s,'','PENDING',0,%s,%s)""",
        (
            uuid4(),
            user,
            f"change-applied/{change_id}",
            template,
            now,
            now,
        ),
    )
    conn.exec_driver_sql(
        """INSERT INTO notification_outbox
        (id,user_id,event_key,template,encrypted_payload,status,attempts,next_attempt_at,created_at)
        SELECT %s,%s,%s,'POINTS_GRANTED','','PENDING',0,%s,%s
        WHERE (SELECT sum(delta_units) FROM loyalty_transactions
               WHERE modification_id=%s AND kind IN ('GRANT','RESTORE','EXPIRE'))>0""",
        (uuid4(), user, f"points-granted/{change_id}", now, now, change_id),
    )


def checked_proposal(conn, user, change, limits, now):
    saved = change["proposed_snapshot"]
    body = CHANGE_INPUT.validate_python(saved["input"])
    try:
        before, after, metadata, _ = prepare_change(
            conn, user, change["order_id"], change["day_id"], body, limits, now
        )
    except ServiceError as exc:
        if exc.code == "POINTS_UNAVAILABLE":
            raise conflict(exc.code, "Saldo punktów uległo zmianie.") from exc
        if exc.status in (404, 422):
            raise changed() from exc
        raise
    if (
        jsonable_encoder(before) != change["previous_snapshot"]
        or jsonable_encoder({**after, **metadata}) != saved
    ):
        raise changed()
    return before, after


def settle_edits(conn, user, wallet, changes, limits, now):
    quote = changes[0]
    group = quote["kind"] == "MODIFY_DAYS"
    increases = []
    deliveries = []
    cutoff = now + timedelta(minutes=15)
    for change in changes:
        before, after = checked_proposal(conn, user, change, limits, now)
        reductions, additions = funding_changes(before, after)
        increases.extend(additions)
        delivery = {
            **change,
            "refund_units": sum(v for _, v in reductions),
            "surcharge_grosz": sum(v for _, v in additions),
        }
        deliveries.append((delivery, reductions))
        cutoff_date = min(before["day"]["date"], after["day"]["date"]) - timedelta(
            days=3
        )
        cutoff = min(cutoff, datetime.combine(cutoff_date, time.min, WARSAW))
    if (
        sum(d["refund_units"] for d, _ in deliveries) != quote["refund_units"]
        or sum(v for _, v in increases) != quote["surcharge_grosz"]
    ):
        raise changed()
    lots = select_lots(conn, wallet, quote["requested_points_units"], now)
    paid = quote["payable_grosz"] == 0
    if lots:
        cutoff = min(cutoff, datetime.combine(lots[0][2], time.min, WARSAW))
        book_points(
            conn,
            wallet,
            quote["order_id"],
            lots,
            paid,
            increases,
            now,
            cutoff,
            modification_id=quote["id"],
        )
    state = "APPLIED" if paid else "PENDING_PAYMENT"
    if paid:
        for delivery, reductions in deliveries:
            refund_portions(conn, wallet, delivery, delivery["day_id"], reductions, now)
            apply_delivery(conn, user, delivery, delivery["day_id"], now)
        template = (
            "DAYS_MODIFIED"
            if group
            else ("DAY_CANCELLED" if quote["kind"] == "CANCEL_DAY" else "DAY_MODIFIED")
        )
        notify_change(conn, user, quote["id"], template, now)
    result = {
        "id": str(quote["id"]),
        "state": state,
        "payable_grosz": quote["payable_grosz"],
        "refund_units": quote["refund_units"],
    }
    if group:
        result["days"] = [
            {
                "day_id": str(d["day_id"]),
                "date": d["proposed_snapshot"]["day"]["date"],
                "refund_units": d["refund_units"],
                "surcharge_grosz": d["surcharge_grosz"],
            }
            for d, _ in deliveries
        ]
    else:
        result["day_id"] = str(quote["day_id"])
    return result, state, cutoff


def settle_batch(conn, user, wallet, changes, limits, now):
    results = []
    total = 0
    for change in changes:
        before, after = checked_proposal(conn, user, change, limits, now)
        refund = before["day"]["paid_value_grosz"]
        reductions = [
            (p["id"], portion_value(p)) for p in before["meals"] if portion_value(p)
        ]
        if (
            after["day"]["status"] != "CANCELLED"
            or after["day"]["paid_value_grosz"] != 0
            or sum(amount for _, amount in reductions) != refund
        ):
            raise changed()
        # Historia dnia i księgowanie dotyczą tylko jego części wspólnej wyceny.
        day_change = {**change, "refund_units": refund}
        day_id = change["day_id"]
        refund_portions(conn, wallet, day_change, day_id, reductions, now)
        apply_delivery(conn, user, day_change, day_id, now)
        total += refund
        results.append(
            {
                "id": str(change["id"]),
                "day_id": str(day_id),
                "date": before["day"]["date"].isoformat(),
                "state": "APPLIED",
                "refund_units": refund,
                "payable_grosz": 0,
            }
        )
    quote = changes[0]
    if total != quote["refund_units"]:
        raise changed()
    notify_change(conn, user, quote["id"], "DAYS_CANCELLED", now)
    return {"changes": results}, "APPLIED", quote["expires_at"]


def confirm_change(
    conn, user, quote_id, client_key, limits, order_id, day_id, operation
):
    wallet = lock_wallet(conn, user)
    fingerprint = sha256(
        order_id.bytes + (day_id.bytes if day_id else b"") + quote_id.bytes
    ).hexdigest()
    prior = rows(
        conn,
        """SELECT request_hash,response_snapshot FROM idempotency_keys
        WHERE user_id=%s AND operation=%s AND client_key=%s""",
        user,
        operation,
        client_key,
    )
    if prior:
        if prior[0]["request_hash"] != fingerprint:
            raise conflict(
                "IDEMPOTENCY_KEY_REUSED", "Ten klucz został już użyty dla innej zmiany."
            )
        return prior[0]["response_snapshot"]
    quotes = rows(
        conn,
        """SELECT m.*,md.day_id,md.previous_snapshot,md.proposed_snapshot
        FROM order_modifications m JOIN modification_days md ON md.modification_id=m.id
        JOIN orders o ON o.id=m.order_id JOIN order_days d ON d.id=md.day_id AND d.order_id=o.id
        WHERE m.id=%s AND m.actor_id=%s AND o.user_id=%s AND o.id=%s AND (%s::uuid IS NULL OR d.id=%s)
        ORDER BY d.delivery_date,d.id FOR UPDATE OF m,o,d""",
        quote_id,
        user,
        user,
        order_id,
        day_id,
        day_id,
    )
    if not quotes:
        raise missing()
    change = quotes[0]
    expected_operation = {
        "CANCEL_DAY": "cancelDay",
        "CANCEL_DAYS": "cancelDays",
        "MODIFY_DAYS": "modifyDays",
    }.get(change["kind"], "applyChange")
    if operation != expected_operation:
        raise conflict("QUOTE_KIND_MISMATCH", "Ta wycena dotyczy innej operacji.")
    if change["status"] != "QUOTED":
        raise conflict("QUOTE_ALREADY_USED", "Ta wycena została już wykorzystana.")
    now = conn.exec_driver_sql("SELECT clock_timestamp()").scalar_one()
    if change["expires_at"] <= now:
        raise conflict("QUOTE_EXPIRED", "Wycena wygasła. Pobierz nową wycenę.")
    expire_holds(conn, wallet, user, now)
    if operation == "cancelDays":
        result, state, expires = settle_batch(conn, user, wallet, quotes, limits, now)
    else:
        result, state, expires = settle_edits(conn, user, wallet, quotes, limits, now)
    paid = state == "APPLIED"
    conn.exec_driver_sql(
        """UPDATE order_modifications SET status=%s,applied_at=%s,
        expires_at=%s WHERE id=%s""",
        (
            state,
            now if paid else None,
            change["expires_at"] if paid else expires,
            quote_id,
        ),
    )
    conn.exec_driver_sql(
        """INSERT INTO audit_logs(id,actor_id,action,entity_type,entity_id,request_id,occurred_at)
        VALUES (%s,%s,%s,'MODIFICATION',%s,%s,%s)""",
        (uuid4(), user, "CHANGE_" + state, quote_id, client_key, now),
    )
    end = conn.exec_driver_sql("SELECT clock_timestamp()").scalar_one()
    if (
        end >= min(expires, change["expires_at"])
        or end.astimezone(WARSAW).date() != now.astimezone(WARSAW).date()
    ):
        raise conflict(
            "QUOTE_EXPIRED", "Czas potwierdzenia minął. Pobierz nową wycenę."
        )
    conn.exec_driver_sql(
        """INSERT INTO idempotency_keys(id,user_id,operation,client_key,request_hash,http_status,
        response_snapshot,created_at) VALUES (%s,%s,%s,%s,%s,200,%s,%s)""",
        (uuid4(), user, operation, client_key, fingerprint, Jsonb(result), now),
    )
    return result
