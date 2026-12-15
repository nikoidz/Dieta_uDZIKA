"""Odczyt zamówień wielu klientów dla panelu administratora."""

import json
from datetime import date, datetime
from hashlib import sha256
from typing import Literal

from admin_payments import order_payments
from api_common import cursor_position, encode_cursor, missing, rows
from delivery_dates import ordered_interval
from order_history import (
    DAY_READ,
    DAY_SELECT,
    ORDER_READ,
    day_view,
    delivery_address,
    delivery_snapshots,
    order_details,
    order_view,
)

OrderState = Literal[
    "PENDING_PAYMENT", "PAID", "ACTIVE", "COMPLETED", "CANCELLED", "EXPIRED"
]


def list_orders(
    conn, actor, user_id, status, number, city, diet, start, end, limit, cursor
):
    if start and end:
        ordered_interval(start, end)
    filters = json.dumps([user_id, status, number, city, diet, start, end], default=str)
    scope = f"admin/orders/{actor}/" + sha256(filters.encode()).hexdigest()
    query = f"""SELECT purchase.*, u.first_name,u.last_name FROM ({ORDER_READ}) purchase
        JOIN users u ON u.id=purchase.user_id WHERE true"""
    args = []
    if user_id:
        query += " AND purchase.user_id=%s"
        args.append(user_id)
    if status:
        query += " AND purchase.status=%s"
        args.append(status)
    if number:
        query += " AND strpos(lower(purchase.order_number),lower(%s))>0"
        args.append(number.strip())
    if city or diet or start or end:
        query += " AND EXISTS (SELECT 1 FROM order_days d WHERE d.order_id=purchase.id"
        if city:
            query += " AND strpos(lower(d.address_snapshot->>'city'),lower(%s))>0"
            args.append(city.strip())
        if diet:
            query += " AND strpos(lower(d.diet_name_snapshot),lower(%s))>0"
            args.append(diet.strip())
        if start:
            query += " AND d.delivery_date>=%s"
            args.append(start)
        if end:
            query += " AND d.delivery_date<=%s"
            args.append(end)
        query += ")"
    if cursor:
        query += " AND (purchase.created_at,purchase.id)<(%s,%s)"
        args.extend(cursor_position(cursor, scope, datetime))
    found = rows(
        conn,
        query + " ORDER BY purchase.created_at DESC,purchase.id DESC LIMIT %s",
        *args,
        limit + 1,
    )
    items = [
        {
            "order": order_view(r),
            "customer_id": r["user_id"],
            "customer_name": f"{r['first_name']} {r['last_name']}",
        }
        for r in found[:limit]
    ]
    next_cursor = None
    if len(found) > limit:
        last = found[limit - 1]
        next_cursor = encode_cursor(scope, last["created_at"].isoformat(), last["id"])
    return {"items": items, "next_cursor": next_cursor}


def order_report(conn, actor, order_id, earliest, image_url, days_limit, days_cursor):
    owners = rows(
        conn,
        """SELECT u.id,u.first_name,u.last_name,
        CASE WHEN u.deleted_at IS NULL AND u.account_status<>'DELETED' THEN u.email END AS email
        FROM orders o JOIN users u ON u.id=o.user_id WHERE o.id=%s""",
        order_id,
    )
    if not owners:
        raise missing()
    owner = owners[0]
    user_id = owner["id"]
    order = order_details(conn, user_id, order_id)
    order.pop("renewal_offer", None)
    contact = {
        "customer_id": user_id,
        "customer_name": f"{owner['first_name']} {owner['last_name']}",
        "order": order,
    }
    if owner["email"]:
        contact["customer_email"] = owner["email"]

    query = DAY_SELECT + " AND o.id=%s"
    args = [user_id, order_id]
    scope = f"admin/orders/{actor}/{order_id}/days"
    if days_cursor:
        query += " AND (d.delivery_date,d.id)>(%s,%s)"
        args.extend(cursor_position(days_cursor, scope, date))
    query += " ORDER BY d.delivery_date,d.id"
    if days_limit is not None:
        query += " LIMIT %s"
        args.append(days_limit + 1)
    records = rows(conn, query, *args)
    following = None
    if days_limit and len(records) > days_limit:
        records = records[:days_limit]
        last = records[-1]
        following = encode_cursor(scope, last["delivery_date"].isoformat(), last["id"])
    days = delivery_snapshots(conn, records, order_id, earliest, image_url)
    return {
        "order": contact,
        "days": days,
        "next_days_cursor": following,
        "payments": order_payments(conn, order_id),
    }


def list_deliveries(conn, actor, delivery_date, earliest, limit, cursor):
    scope = f"admin/deliveries/{actor}/{delivery_date}"
    query = (
        DAY_READ
        + """ WHERE d.delivery_date=%s AND o.paid_at IS NOT NULL
                            AND d.status IN ('SCHEDULED','COMPLETED')"""
    )
    args = [delivery_date]
    if cursor:
        query += " AND (o.created_at,d.id)>(%s,%s)"
        args.extend(cursor_position(cursor, scope, datetime))
    records = rows(
        conn,
        f"""SELECT day.*,u.first_name,u.last_name FROM ({query}) day
            JOIN users u ON u.id=day.customer_id
            ORDER BY day.order_created_at,day.id LIMIT %s""",
        *args,
        limit + 1,
    )
    items = [
        {
            "day": day_view(r, earliest),
            "customer_id": r["customer_id"],
            "customer_name": f"{r['first_name']} {r['last_name']}",
            "order_number": r["order_number"],
            "address": delivery_address(r),
        }
        for r in records[:limit]
    ]
    next_cursor = None
    if len(records) > limit:
        last = records[limit - 1]
        next_cursor = encode_cursor(
            scope, last["order_created_at"].isoformat(), last["id"]
        )
    return {"items": items, "next_cursor": next_cursor}


def delivery_report(conn, day_id, earliest, image_url):
    records = rows(conn, DAY_READ + " WHERE d.id=%s AND o.paid_at IS NOT NULL", day_id)
    if not records:
        raise missing()
    return delivery_snapshots(
        conn, records, records[0]["order_id"], earliest, image_url
    )[0]
