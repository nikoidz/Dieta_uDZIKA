"""Oferty przedłużenia powiązane z ostatnią zaplanowaną dostawą."""

from datetime import datetime, timedelta
from uuid import UUID

from api_common import ServiceError, cursor_position, page, rows
from registration import confirmation_origin, digest, secret_for

TEMPLATE = "RENEWAL_OFFER"
# Data ostatniej dostawy wynika z aktualnego planu, także po przeniesieniu i anulowaniu.
DUE = """FROM orders o JOIN users u ON u.id=o.user_id
    WHERE o.status IN ('PAID','ACTIVE') AND o.paid_at IS NOT NULL AND u.role='CUSTOMER'
    AND u.account_status='ACTIVE' AND u.email_verified AND u.deleted_at IS NULL
    AND (SELECT max(d.delivery_date) FROM order_days d WHERE d.order_id=o.id
         AND d.status='SCHEDULED')=(now() AT TIME ZONE 'Europe/Warsaw')::date+3
    AND NOT EXISTS (SELECT 1 FROM discount_tokens t WHERE t.source_order_id=o.id)"""

OFFERS = """SELECT t.id,t.source_order_id,t.percent,t.expires_at,
    (t.reserved_order_id IS NOT NULL AND NOT (r.status='PENDING_PAYMENT' AND r.expires_at<=now())) AS reserved
    FROM discount_tokens t LEFT JOIN orders r ON r.id=t.reserved_order_id
    WHERE t.user_id=%s AND t.used_order_id IS NULL AND t.issued_at<=now() AND t.expires_at>now()"""


def enqueue_due(conn, *, user: UUID | None = None):
    return conn.exec_driver_sql(
        """INSERT INTO notification_outbox
        (id,user_id,event_key,template,encrypted_payload,status,attempts,next_attempt_at,created_at)
        SELECT gen_random_uuid(),o.user_id,'renewal/'||o.id::text,'RENEWAL_OFFER','','PENDING',0,now(),now() """
        + DUE
        + (" AND o.user_id=%s" if user is not None else "")
        + """
        AND NOT EXISTS (SELECT 1 FROM notification_outbox n WHERE n.event_key='renewal/'||o.id::text
                        AND n.status<>'SKIPPED')
        ON CONFLICT(event_key) DO UPDATE SET status='PENDING',next_attempt_at=now()
        WHERE notification_outbox.status='SKIPPED'""",
        (user,) if user is not None else (),
    ).rowcount


def renewal_message(conn, event):
    order = UUID(event["event_key"].removeprefix("renewal/"))
    found = rows(
        conn,
        "SELECT u.email,u.first_name,o.order_number "
        + DUE
        + " AND o.id=%s AND u.id=%s",
        order,
        event["user_id"],
    )
    if not found:
        return None
    token = secret_for(event["id"], event["user_id"], str(order), b"renewal/v1")
    return found[0], confirmation_origin() + "/przedluz-diete#" + token, digest(token)


def publish_sent(conn, event):
    # Wysyłka potwierdzona lub bez jednoznacznego wyniku po DATA. W obu przypadkach
    # ewentualnie doręczony link działa. Ponowienie nie przedłuża ważności.
    conn.exec_driver_sql(
        """
        INSERT INTO discount_tokens(id,user_id,source_order_id,token_hash,percent,issued_at,expires_at)
        SELECT gen_random_uuid(),n.user_id,o.id,n.encrypted_payload,10,e.attempted_at,
               e.attempted_at+interval '168 hours'
        FROM notification_outbox n JOIN email_notifications e ON e.outbox_id=n.id
        JOIN orders o ON n.event_key='renewal/'||o.id::text AND o.user_id=n.user_id
        JOIN users u ON u.id=n.user_id AND u.deleted_at IS NULL AND u.account_status='ACTIVE'
        WHERE n.id=%s AND e.attempt=%s AND length(n.encrypted_payload)=64
        ON CONFLICT(source_order_id) DO NOTHING""",
        (event["id"], event["attempts"]),
    )


def link_receipt(offer_id, user):
    return secret_for(offer_id, user, "", b"renewal-checkout/v1")


def validate_offer(conn, user, secret, window):
    matches = rows(
        conn,
        "SELECT offer.*, (SELECT max(d.delivery_date) FROM order_days d "
        "WHERE d.order_id=offer.source_order_id AND d.status IN ('SCHEDULED','COMPLETED')) AS source_last_delivery "
        "FROM (" + OFFERS + " AND t.token_hash=%s) offer",
        user,
        digest(secret),
    )
    if not matches:
        raise ServiceError(
            422,
            "PROMOTION_UNAVAILABLE",
            "Oferta jest niedostępna na tym koncie lub wygasła.",
        )
    offer = dict(matches[0])
    last = offer.pop("source_last_delivery")
    if last is not None:
        offer["source_last_delivery"] = last
        offer["delivery_gap"] = window.earliest - last > timedelta(days=1)
    return {
        **offer,
        "earliest_delivery_date": window.earliest,
        "link_receipt": link_receipt(offer["id"], user),
    }


def offer_page(conn, user, limit, cursor):
    scope = f"promotions/{user}"
    query = OFFERS
    args = [user]
    if cursor:
        query += " AND (t.expires_at,t.id)>(%s,%s)"
        args.extend(cursor_position(cursor, scope, datetime))
    items = rows(conn, query + " ORDER BY t.expires_at,t.id LIMIT %s", *args, limit + 1)
    return page([dict(item) for item in items], limit, scope, "expires_at")
