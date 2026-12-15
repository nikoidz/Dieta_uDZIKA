"""Zamykanie opłaconych dostaw po upływie ich lokalnej daty."""

from api_common import WARSAW
from order_history import ACTIVE_ORDER
from orders import lock_wallet

FINISHED_DAYS = """EXISTS (SELECT 1 FROM order_days d
    WHERE d.order_id=o.id AND d.status='COMPLETED')
    AND NOT EXISTS (SELECT 1 FROM order_days d
    WHERE d.order_id=o.id AND d.status='SCHEDULED')"""

DUE_ORDERS = f"""FROM orders o WHERE {ACTIVE_ORDER} AND o.paid_at IS NOT NULL
    AND (EXISTS (SELECT 1 FROM order_days d WHERE d.order_id=o.id
        AND d.status='SCHEDULED' AND d.delivery_date<%s)
        OR ({FINISHED_DAYS}))"""


def deliveries_due(conn):
    today = conn.exec_driver_sql(
        "SELECT (now() AT TIME ZONE 'Europe/Warsaw')::date"
    ).scalar_one()
    return (
        conn.exec_driver_sql(
            "SELECT DISTINCT o.user_id " + DUE_ORDERS + " ORDER BY o.user_id", (today,)
        )
        .scalars()
        .all()
    )


def complete_deliveries(conn, user):
    owner = conn.exec_driver_sql(
        "SELECT id FROM users WHERE id=%s FOR SHARE", (user,)
    ).scalar_one_or_none()
    if owner is None:
        return 0, 0
    lock_wallet(conn, user)
    now = conn.exec_driver_sql("SELECT clock_timestamp()").scalar_one()
    today = now.astimezone(WARSAW).date()
    orders = (
        conn.exec_driver_sql(
            "SELECT o.id "
            + DUE_ORDERS
            + " AND o.user_id=%s ORDER BY o.id FOR UPDATE OF o",
            (today, user),
        )
        .scalars()
        .all()
    )
    if not orders:
        return 0, 0
    days = conn.exec_driver_sql(
        """UPDATE order_days SET status='COMPLETED',version=version+1,updated_at=%s
        WHERE order_id=ANY(%s::uuid[]) AND status='SCHEDULED' AND delivery_date<%s""",
        (now, orders, today),
    )
    closed = conn.exec_driver_sql(
        f"""UPDATE orders o SET status='COMPLETED',completed_at=%s
        WHERE o.id=ANY(%s::uuid[]) AND {FINISHED_DAYS}""",
        (now, orders),
    )
    return days.rowcount, closed.rowcount
