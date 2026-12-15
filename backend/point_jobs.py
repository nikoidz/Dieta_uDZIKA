"""Księgowanie wygaśnięć i przypomnienia dla Leśnej skarbonki."""

from decimal import Decimal
from uuid import uuid4

from api_common import WARSAW, rows
from orders import expire_holds, lock_wallet

REMINDER = "POINTS_EXPIRING"


def wallets_due(conn):
    return (
        conn.exec_driver_sql(
            """SELECT DISTINCT w.user_id FROM loyalty_wallets w
        JOIN loyalty_point_lots l ON l.wallet_id=w.id
        WHERE l.issued_at<=now() AND l.expires_on<=(now() AT TIME ZONE 'Europe/Warsaw')::date+30
        AND (SELECT sum(t.delta_units) FROM loyalty_transactions t WHERE t.lot_id=l.id)>0
        UNION SELECT user_id FROM notification_outbox WHERE template=%s AND status='PENDING'
        UNION SELECT w.user_id FROM loyalty_wallets w JOIN loyalty_reservations r
            ON r.wallet_id=w.id WHERE r.status='HELD' AND r.expires_at<=now()
        UNION SELECT user_id FROM orders WHERE status='PENDING_PAYMENT' AND expires_at<=now()
        UNION SELECT o.user_id FROM orders o JOIN order_modifications m ON m.order_id=o.id
            WHERE m.status='PENDING_PAYMENT' AND m.expires_at<=now()
        ORDER BY user_id""",
            (REMINDER,),
        )
        .scalars()
        .all()
    )


def due_reminders(conn, user, business_date):
    # Klucz identyfikuje próg, niezależnie od daty wznowienia pracy po przerwie.
    lots = rows(
        conn,
        """SELECT l.id,l.expires_on,u.email,
        (SELECT coalesce(sum(t.delta_units),0) FROM loyalty_transactions t WHERE t.lot_id=l.id) AS units
        FROM loyalty_point_lots l JOIN loyalty_wallets w ON w.id=l.wallet_id
        JOIN users u ON u.id=w.user_id WHERE u.id=%s AND u.account_status='ACTIVE'
        AND u.email_verified AND u.deleted_at IS NULL AND l.issued_at<=now()
        AND l.expires_on>%s AND l.expires_on<=%s::date+30""",
        user,
        business_date,
        business_date,
    )
    reminders = {}
    for lot in lots:
        if lot["units"] > 0:
            days = (lot["expires_on"] - business_date).days
            threshold = 7 if days <= 7 else 30
            reminders[f"points-reminder/{lot['id']}/{threshold}"] = lot
    return reminders


def reminder_message(conn, outbox_id):
    """Przygotuj wiadomość według bieżącego salda. None oznacza pominięcie wysyłki."""
    events = rows(
        conn,
        """SELECT user_id,event_key,(now() AT TIME ZONE 'Europe/Warsaw')::date AS today
        FROM notification_outbox WHERE id=%s AND template=%s AND status IN ('PENDING','PREPARING')""",
        outbox_id,
        REMINDER,
    )
    if not events:
        return None
    event = events[0]
    lot = due_reminders(conn, event["user_id"], event["today"]).get(event["event_key"])
    if lot is None:
        return None
    amount = f"{Decimal(lot['units']) / 100:.2f}".replace(".", ",")
    expiry = lot["expires_on"].strftime("%d.%m.%Y")
    subject = "Twoje punkty w Leśnej skarbonce wkrótce wygasną"
    text = (
        f"W Leśnej skarbonce masz partię o wartości {amount} pkt. "
        f"Punkty z tej partii wygasną z początkiem dnia {expiry}. "
        "W aplikacji Dieta Udzika możesz sprawdzić dostępne saldo i użyć punktów przy zamówieniu."
    )
    html = (
        f'<html lang="pl"><body style="font-family:sans-serif;color:#203d2f">'
        f"<h1>Leśna skarbonka</h1><p>Masz partię o wartości <strong>{amount} pkt</strong>.</p>"
        f"<p>Punkty z tej partii wygasną z początkiem dnia <strong>{expiry}</strong>.</p>"
        "<p>W aplikacji Dieta Udzika możesz sprawdzić dostępne saldo i użyć punktów przy zamówieniu.</p>"
        "</body></html>"
    )
    return {"to": lot["email"], "subject": subject, "text": text, "html": html}


def process_wallet(conn, user):
    # Ta sama kolejność blokad co przy zakupie i zamykaniu konta.
    conn.exec_driver_sql("SELECT id FROM users WHERE id=%s FOR SHARE", (user,))
    wallet = lock_wallet(conn, user)
    now = conn.exec_driver_sql("SELECT clock_timestamp()").scalar_one()
    business_date = now.astimezone(WARSAW).date()
    # Rezerwacja kończy się najpóźniej na granicy ważności najstarszej partii.
    expire_holds(conn, wallet, user, now)
    expired = conn.exec_driver_sql(
        """WITH balances AS (
        SELECT l.id,sum(t.delta_units) AS units FROM loyalty_point_lots l
        JOIN loyalty_transactions t ON t.lot_id=l.id
        WHERE l.wallet_id=%s AND l.expires_on<=%s
        GROUP BY l.id HAVING sum(t.delta_units)>0)
        INSERT INTO loyalty_transactions(id,lot_id,kind,delta_units,event_key,occurred_at)
        SELECT gen_random_uuid(),id,'EXPIRE',-units,'points-expired/'||id::text,%s FROM balances""",
        (wallet, business_date, now),
    ).rowcount
    reminders = due_reminders(conn, user, business_date)
    conn.exec_driver_sql(
        """UPDATE notification_outbox SET status='SKIPPED'
        WHERE user_id=%s AND template=%s AND status='PENDING'
        AND NOT (event_key=ANY(%s::text[]))""",
        (user, REMINDER, list(reminders)),
    )
    queued = 0
    for key in reminders:
        queued += conn.exec_driver_sql(
            """INSERT INTO notification_outbox
            (id,user_id,event_key,template,encrypted_payload,status,attempts,next_attempt_at,created_at)
            VALUES (%s,%s,%s,%s,'','PENDING',0,%s,%s)
            ON CONFLICT(event_key) DO UPDATE SET status='PENDING',next_attempt_at=excluded.next_attempt_at
            WHERE notification_outbox.status='SKIPPED' AND notification_outbox.attempts=0""",
            (uuid4(), user, key, REMINDER, now, now),
        ).rowcount
    return expired, queued
