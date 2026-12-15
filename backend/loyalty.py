"""Saldo, aktywne partie i historia Leśnej skarbonki."""

from datetime import date, datetime

from api_common import cursor_position, page, rows

# Sumujemy księgowania i rezerwacje osobno. Połączenie obu list przed
# zsumowaniem wielokrotnie policzyłoby ten sam wpis lub tę samą rezerwację.
ACTIVE_LOTS = """WITH lot_balances AS (
    SELECT l.id,l.issued_at AS granted_at,l.expires_on,l.initial_units,
        coalesce((SELECT sum(t.delta_units) FROM loyalty_transactions t
                  WHERE t.lot_id=l.id),0)::bigint AS balance_units,
        coalesce((SELECT sum(a.units) FROM loyalty_point_allocations a
                  JOIN loyalty_reservations r ON r.id=a.reservation_id
                  WHERE a.lot_id=l.id AND r.status='HELD' AND r.expires_at>now()),0)::bigint AS reserved_units
    FROM loyalty_wallets w JOIN loyalty_point_lots l ON l.wallet_id=w.id
    WHERE w.user_id=%s AND l.expires_on>%s AND l.issued_at<=now()
) """


# Grupowa edycja może zawierać różne operacje. Anulowanie grupowe ma jeden typ.
CONTEXT_COLUMNS = """o.order_number,
    CASE WHEN m.kind='MODIFY_DAYS' THEN coalesce(md.proposed_snapshot->'input'->>'kind',m.kind)
    ELSE m.kind END AS change_kind"""
CONTEXT_JOINS = """LEFT JOIN orders o ON o.id=t.order_id AND o.user_id=%s
    LEFT JOIN order_modifications m ON m.id=t.modification_id AND m.order_id=o.id
    LEFT JOIN modification_days md ON md.modification_id=m.id AND md.day_id=t.day_id"""


def wallet_summary(conn, user, business_date):
    row = rows(
        conn,
        ACTIVE_LOTS
        + """
        SELECT coalesce(sum(balance_units-reserved_units),0) AS available_units,
               coalesce(sum(reserved_units),0) AS reserved_units,
               coalesce(sum(balance_units) FILTER (WHERE expires_on<=%s::date+30),0) AS expiring_30d_units,
               min(expires_on) AS next_expiry
        FROM lot_balances WHERE balance_units>0""",
        user,
        business_date,
        business_date,
    )[0]
    return {
        "available_units": int(row["available_units"]),
        "reserved_units": int(row["reserved_units"]),
        "expiring_30d_units": int(row["expiring_30d_units"]),
        **({"next_expiry": row["next_expiry"]} if row["next_expiry"] else {}),
    }


def available_units(conn, user, business_date):
    return wallet_summary(conn, user, business_date)["available_units"]


def lot_list(conn, user, business_date, limit, cursor, within_days=None):
    query = (
        ACTIVE_LOTS
        + f"""
        SELECT b.*,source.order_number,source.change_kind FROM lot_balances b
        LEFT JOIN LATERAL (
            SELECT {CONTEXT_COLUMNS} FROM loyalty_transactions t {CONTEXT_JOINS}
            WHERE t.lot_id=b.id AND t.kind='GRANT' ORDER BY t.occurred_at,t.id LIMIT 1
        ) source ON true WHERE balance_units>0"""
    )
    args = [user, business_date, user]
    scope = f"loyalty/lots/{user}/{business_date}/{within_days}"
    if within_days is not None:
        last_day = date.fromordinal(
            min(date.max.toordinal(), business_date.toordinal() + within_days)
        )
        query += " AND expires_on<=%s"
        args.append(last_day)
    if cursor:
        query += " AND (expires_on,id)>(%s,%s)"
        args.extend(cursor_position(cursor, scope, date))
    result = rows(conn, query + " ORDER BY expires_on,id LIMIT %s", *args, limit + 1)
    return page(
        [{k: v for k, v in row.items() if v is not None} for row in result],
        limit,
        scope,
        "expires_on",
    )


def transaction_list(conn, user, limit, cursor):
    scope = f"loyalty/transactions/{user}"
    query = f"""SELECT t.id,t.lot_id,t.kind AS type,t.delta_units,t.occurred_at,l.expires_on,
        t.order_id,t.day_id,t.modification_id AS change_id,{CONTEXT_COLUMNS}
        FROM loyalty_wallets w JOIN loyalty_point_lots l ON l.wallet_id=w.id
        JOIN loyalty_transactions t ON t.lot_id=l.id {CONTEXT_JOINS} WHERE w.user_id=%s"""
    args = [user, user]
    if cursor:
        query += " AND (t.occurred_at,t.id)<(%s,%s)"
        args.extend(cursor_position(cursor, scope, datetime))
    result = rows(
        conn,
        query + " ORDER BY t.occurred_at DESC,t.id DESC LIMIT %s",
        *args,
        limit + 1,
    )
    entries = [{k: v for k, v in row.items() if v is not None} for row in result]
    return page(entries, limit, scope, "occurred_at")
