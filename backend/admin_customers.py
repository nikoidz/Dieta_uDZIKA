"""Odczyt kontaktów klientów i rozliczonych zakupów w panelu administratora."""

from datetime import datetime
from hashlib import sha256

from api_common import cursor_position, missing, page, rows
from customer_statistics import purchase_statistics
from loyalty import available_units

CUSTOMERS = """SELECT id,first_name,last_name,email,email_verified,account_status AS status,created_at
    FROM users WHERE role='CUSTOMER' AND deleted_at IS NULL AND account_status<>'DELETED'"""


def customer_list(conn, actor, term, limit, cursor):
    text = (term or "").strip()
    scope = f"admin/users/{actor}/" + sha256(text.encode()).hexdigest()
    query = CUSTOMERS
    args = []
    if text:
        query += """ AND (strpos(lower(first_name||' '||last_name),lower(%s))>0
                    OR strpos(lower(email),lower(%s))>0)"""
        args.extend([text, text])
    if cursor:
        query += " AND (created_at,id)<(%s,%s)"
        args.extend(cursor_position(cursor, scope, datetime))
    result = page(
        rows(
            conn, query + " ORDER BY created_at DESC,id DESC LIMIT %s", *args, limit + 1
        ),
        limit,
        scope,
        "created_at",
    )
    customers = result["items"]
    if customers:
        stats = purchase_statistics(conn, [c["id"] for c in customers])
        result["items"] = [
            {"user": dict(c), "statistics": stats[c["id"]]} for c in customers
        ]
    return result


def customer_details(conn, user, business_date):
    customers = rows(conn, CUSTOMERS + " AND id=%s", user)
    if not customers:
        raise missing()
    return {
        "user": dict(customers[0]),
        "statistics": purchase_statistics(conn, [user])[user],
        "available_point_units": available_units(conn, user, business_date),
    }
