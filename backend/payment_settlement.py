"""Rozliczenie zweryfikowanej wpłaty i przypisanie źródeł finansowania do posiłków."""

from collections import deque
from datetime import date
from uuid import uuid4

from api_common import WARSAW, rows, split
from change_quotes import funding_changes
from change_settlement import apply_delivery, notify_change, refund_portions
from delivery_dates import DeliveryWindow
from orders import changed


def fund(conn, payment, target, portions, now):
    order = target["order_id"]
    modification = payment["modification_id"]
    allocations = rows(
        conn,
        """SELECT a.id,a.units,a.lot_id,r.id AS reservation
        FROM loyalty_point_allocations a JOIN loyalty_reservations r ON r.id=a.reservation_id
        JOIN loyalty_point_lots l ON l.id=a.lot_id
        WHERE (r.order_id=%s OR r.modification_id=%s) AND r.status='HELD' AND r.expires_at>%s
        ORDER BY l.expires_on,l.issued_at,l.id FOR UPDATE OF a,r""",
        payment["order_id"],
        modification,
        now,
    )
    units = sum(a["units"] for a in allocations)
    values = [value for _, value in portions]
    if units != target["points"] or sum(values) != units + payment["amount_grosz"]:
        raise changed()
    allocations_left = deque()
    for a in allocations:
        tx = uuid4()
        conn.exec_driver_sql(
            """INSERT INTO loyalty_transactions
            (id,lot_id,order_id,modification_id,kind,delta_units,event_key,occurred_at)
            VALUES (%s,%s,%s,%s,'SPEND',%s,%s,%s)""",
            (
                tx,
                a["lot_id"],
                order,
                modification,
                -a["units"],
                f"spend/{modification or order}/{a['lot_id']}",
                now,
            ),
        )
        conn.exec_driver_sql(
            "UPDATE loyalty_point_allocations SET spend_tx_id=%s WHERE id=%s",
            (tx, a["id"]),
        )
        allocations_left.append((a["id"], a["units"]))
    for reservation in {a["reservation"] for a in allocations}:
        conn.exec_driver_sql(
            "UPDATE loyalty_reservations SET status='CONSUMED' WHERE id=%s",
            (reservation,),
        )
    sources = []
    for (meal, total), points in zip(portions, split(units, values), strict=True):
        if total > points:
            sources.append((uuid4(), meal, payment["id"], None, total - points))
        while points:
            allocation, left = allocations_left.popleft()
            used = min(left, points)
            sources.append((uuid4(), meal, None, allocation, used))
            points -= used
            if left > used:
                allocations_left.appendleft((allocation, left - used))
    if sources:
        conn.exec_driver_sql(
            """INSERT INTO meal_funding(id,day_meal_id,payment_id,allocation_id,funded_units,returned_units)
            VALUES (%s,%s,%s,%s,%s,0)""",
            sources,
        )


def settle(conn, payment, target, limits, now):
    if (
        payment["status"] != "PENDING"
        or target["status"] != "PENDING_PAYMENT"
        or target["expires_at"] <= now
        or target["amount"] != payment["amount_grosz"]
    ):
        raise changed()
    order = target["order_id"]
    window = DeliveryWindow.starting_today(now.astimezone(WARSAW).date(), limits)
    if payment["modification_id"]:
        changes = rows(
            conn,
            """SELECT m.*, md.day_id,md.previous_snapshot,md.proposed_snapshot,md.expected_version,
            d.version,d.delivery_date,d.status AS day_status,o.status AS order_status FROM order_modifications m
            JOIN modification_days md ON md.modification_id=m.id JOIN order_days d ON d.id=md.day_id
            JOIN orders o ON o.id=m.order_id WHERE m.id=%s ORDER BY d.delivery_date,d.id FOR UPDATE OF d,o""",
            payment["modification_id"],
        )
        if not changes:
            raise changed()
        group = changes[0]["kind"] == "MODIFY_DAYS"
        if not group and len(changes) != 1:
            raise changed()
        additions = []
        deliveries = []
        for change in changes:
            after = change["proposed_snapshot"]
            date_after = date.fromisoformat(after["day"]["date"])
            if (
                change["order_status"] != "ACTIVE"
                or change["day_status"] != "SCHEDULED"
                or change["version"] != change["expected_version"]
                or min(change["delivery_date"], date_after) < window.earliest
            ):
                raise changed()
            if date_after != change["delivery_date"] and rows(
                conn,
                "SELECT id FROM order_days WHERE order_id=%s AND delivery_date=%s",
                order,
                date_after,
            ):
                raise changed()
            reductions, increases = funding_changes(change["previous_snapshot"], after)
            additions.extend(increases)
            deliveries.append(
                (
                    {
                        **change,
                        "refund_units": sum(v for _, v in reductions),
                        "surcharge_grosz": sum(v for _, v in increases),
                    },
                    reductions,
                )
            )
        if (
            sum(d["refund_units"] for d, _ in deliveries) != changes[0]["refund_units"]
            or sum(v for _, v in additions) != changes[0]["surcharge_grosz"]
        ):
            raise changed()
        fund(conn, payment, target, additions, now)
        wallet = conn.exec_driver_sql(
            "SELECT id FROM loyalty_wallets WHERE user_id=%s", (target["user_id"],)
        ).scalar_one()
        for delivery, reductions in deliveries:
            refund_portions(conn, wallet, delivery, delivery["day_id"], reductions, now)
            apply_delivery(conn, target["user_id"], delivery, delivery["day_id"], now)
        conn.exec_driver_sql(
            "UPDATE order_modifications SET status='APPLIED', applied_at=%s WHERE id=%s",
            (now, payment["modification_id"]),
        )
        notify_change(
            conn,
            target["user_id"],
            payment["modification_id"],
            "DAYS_MODIFIED" if group else "DAY_MODIFIED",
            now,
        )
    else:
        days = rows(
            conn,
            """SELECT d.delivery_date,d.status,(q.choices->>'skip_weekends')::boolean AS skip_weekends
            FROM order_days d JOIN orders o ON o.id=d.order_id
            JOIN order_quotes q ON q.id=o.quote_id WHERE o.id=%s FOR UPDATE OF d""",
            order,
        )
        if not days or any(
            d["status"] != "SCHEDULED"
            or window.blocked_reason(d["delivery_date"], d["skip_weekends"])
            for d in days
        ):
            raise changed()
        meals = rows(
            conn,
            """SELECT m.id,m.allocated_grosz FROM order_day_meals m JOIN order_days d ON d.id=m.day_id
            WHERE d.order_id=%s AND m.included ORDER BY d.delivery_date,m.slot,m.id""",
            order,
        )
        fund(
            conn, payment, target, [(m["id"], m["allocated_grosz"]) for m in meals], now
        )
        if target["renewal_token_id"]:
            count = conn.exec_driver_sql(
                """UPDATE discount_tokens SET used_order_id=%s,reserved_order_id=NULL
                WHERE id=%s AND reserved_order_id=%s AND used_order_id IS NULL AND expires_at>clock_timestamp()""",
                (order, target["renewal_token_id"], order),
            ).rowcount
            if count != 1:
                raise changed()
        conn.exec_driver_sql(
            "UPDATE orders SET status='ACTIVE',paid_at=%s WHERE id=%s", (now, order)
        )
        conn.exec_driver_sql(
            """INSERT INTO notification_outbox
            (id,user_id,event_key,template,encrypted_payload,status,attempts,next_attempt_at,created_at)
            VALUES (%s,%s,%s,'ORDER_CONFIRMED','','PENDING',0,%s,%s)""",
            (uuid4(), target["user_id"], f"order-confirmed/{order}", now, now),
        )
