"""Odczyt prób płatności i dopłat na potrzeby panelu administratora."""

from datetime import datetime

from api_common import cursor_position, page, rows
from delivery_dates import ordered_interval

PAYMENT_READ = """
    SELECT p.id,p.order_id,p.modification_id,p.provider,p.currency,p.amount_grosz,p.created_at,
           o.id AS related_order_id,o.order_number,o.user_id AS customer_id,
           CASE WHEN p.status='PENDING' AND coalesce(m.expires_at,o.expires_at)<=now()
                THEN 'EXPIRED' ELSE p.status END AS status
    FROM payments p
    LEFT JOIN order_modifications m ON m.id=p.modification_id
    JOIN orders o ON o.id=coalesce(p.order_id,m.order_id)
"""
SORT = " ORDER BY p.created_at DESC,p.id DESC"


def payment_entry(record):
    return {
        "payment": {k: record[k] for k in ("id", "amount_grosz", "currency", "status")},
        "customer_id": record["customer_id"],
        "provider": record["provider"],
        "created_at": record["created_at"],
        "related_order_id": record["related_order_id"],
        "order_number": record["order_number"],
        **{
            k: record[k]
            for k in ("order_id", "modification_id")
            if record[k] is not None
        },
    }


def order_payments(conn, order_id):
    return [
        payment_entry(r)
        for r in rows(conn, PAYMENT_READ + " WHERE o.id=%s" + SORT, order_id)
    ]


def payment_list(conn, actor, start, end, limit, cursor):
    ordered_interval(start, end)
    scope = f"admin/payments/{actor}/{start}/{end}"
    # Granice w czasie lokalnym wyznaczamy oddzielnie również przy zmianie czasu.
    query = (
        PAYMENT_READ
        + """
        WHERE p.created_at >= (%s::date::timestamp AT TIME ZONE 'Europe/Warsaw')
          AND p.created_at < ((%s::date + 1)::timestamp AT TIME ZONE 'Europe/Warsaw')"""
    )
    args = [start, end]
    if cursor:
        query += " AND (p.created_at,p.id)<(%s,%s)"
        args.extend(cursor_position(cursor, scope, datetime))
    records = rows(conn, query + SORT + " LIMIT %s", *args, limit + 1)
    result = page(records, limit, scope, "created_at")
    result["items"] = [payment_entry(r) for r in result["items"]]
    return result
