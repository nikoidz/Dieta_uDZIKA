"""Rejestracja i idempotentne rozliczanie prób płatności w sandboxie."""

from datetime import datetime, time
from hashlib import sha256
from math import ceil
from os import getenv
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import p24
from api_common import WARSAW, ServiceError, missing, rows
from orders import (
    book_points,
    changed,
    conflict,
    expire_holds,
    lock_wallet,
    select_lots,
)
from payment_settlement import settle
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict

DEMO_ORIGIN = "http://127.0.0.1:8000"
DEMO_PATH = "/platnosc/demo/"


def demo_origin():
    origin = getenv("PUBLIC_BASE_URL", "").rstrip("/")
    if origin == DEMO_ORIGIN:
        if getenv("LOCAL_DEMO_PAYMENTS") == "1" and getenv("SMTP_MODE") == "mailpit":
            return origin
        return None
    if getenv("HOSTED_DEMO_PAYMENTS") != "1" or any(
        getenv(key)
        for key in ("P24_MERCHANT_ID", "P24_POS_ID", "P24_API_KEY", "P24_CRC_KEY")
    ):
        return None
    try:
        url = urlsplit(origin)
        if (
            p24.https_url(origin)
            and origin == f"https://{url.netloc}"
            and "\\" not in origin
            and (url.port is None or url.port > 0)
        ):
            return origin
    except ValueError:
        pass
    return None


class OrderPayment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order_id: UUID


class ChangePayment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    modification_id: UUID


def target_for(conn, user, order, modification):
    if modification:
        result = rows(
            conn,
            """SELECT o.id AS order_id,o.user_id,u.email,m.status,m.expires_at,m.payable_grosz AS amount,
            m.requested_points_units AS points FROM order_modifications m JOIN orders o ON o.id=m.order_id
            JOIN users u ON u.id=o.user_id WHERE m.id=%s AND o.user_id=%s FOR UPDATE OF m,o""",
            modification,
            user,
        )
    else:
        result = rows(
            conn,
            """SELECT o.id AS order_id,o.user_id,u.email,o.status,o.expires_at,o.payment_grosz AS amount,
            o.points_used_units AS points,o.renewal_token_id FROM orders o JOIN users u ON u.id=o.user_id
            WHERE o.id=%s AND o.user_id=%s FOR UPDATE OF o""",
            order,
            user,
        )
    if not result:
        raise missing()
    return result[0]


def owned(conn, user, ident):
    result = rows(
        conn,
        """SELECT p.*, coalesce(m.expires_at,o.expires_at)<=clock_timestamp() AS timed_out
        FROM payments p LEFT JOIN order_modifications m ON m.id=p.modification_id
        JOIN orders o ON o.id=coalesce(p.order_id,m.order_id) WHERE p.id=%s AND o.user_id=%s""",
        ident,
        user,
    )
    if not result:
        raise missing()
    return result[0]


def view(payment):
    result = {k: payment[k] for k in ("id", "status", "amount_grosz", "currency")}
    if payment["status"] == "PENDING" and payment["timed_out"]:
        result["status"] = "EXPIRED"
    elif payment["status"] == "PENDING" and payment["redirect_url"]:
        result["redirect_url"] = payment["redirect_url"]
    return result


def event(conn, ident, key, kind, outcome):
    conn.exec_driver_sql(
        """INSERT INTO payment_events(id,payment_id,event_key,kind,received_at,processed_at,result)
        VALUES (%s,%s,%s,%s,clock_timestamp(),clock_timestamp(),%s) ON CONFLICT(event_key) DO NOTHING""",
        (uuid4(), ident, key, kind, outcome),
    )


def refresh_owner(conn, user):
    wallet = lock_wallet(conn, user)
    now = conn.exec_driver_sql("SELECT clock_timestamp()").scalar_one()
    expire_holds(conn, wallet, user, now)
    return wallet, now


def release_payment_points(conn, order, modification):
    conn.exec_driver_sql(
        """UPDATE loyalty_reservations SET status='RELEASED'
        WHERE status='HELD' AND (order_id=%s OR modification_id=%s)""",
        (order, modification),
    )


def hold_payment_points(conn, wallet, target, order, modification, now):
    expires = target["expires_at"]
    if not target["points"]:
        return expires
    held = conn.exec_driver_sql(
        """SELECT coalesce(sum(a.units),0) FROM loyalty_point_allocations a
        JOIN loyalty_reservations r ON r.id=a.reservation_id
        WHERE r.wallet_id=%s AND r.status='HELD' AND (r.order_id=%s OR r.modification_id=%s)""",
        (wallet, order, modification),
    ).scalar_one()
    if held == target["points"]:
        return expires
    if held:
        raise changed()
    lots = select_lots(conn, wallet, target["points"], now)
    cutoff = min(expires, datetime.combine(lots[0][2], time.min, WARSAW))
    if cutoff < expires:
        if modification:
            conn.exec_driver_sql(
                "UPDATE order_modifications SET expires_at=%s WHERE id=%s",
                (cutoff, modification),
            )
        else:
            conn.exec_driver_sql(
                "UPDATE orders SET expires_at=%s WHERE id=%s", (cutoff, order)
            )
    book_points(
        conn, wallet, target["order_id"], lots, False, [], now, cutoff, modification
    )
    return cutoff


def create(conn, user, body, key):
    origin = demo_origin()
    provider = "DEMO" if origin else p24.PROVIDER
    order = body.order_id if isinstance(body, OrderPayment) else None
    modification = body.modification_id if isinstance(body, ChangePayment) else None
    fingerprint = sha256(body.model_dump_json().encode()).hexdigest()
    wallet, now = refresh_owner(conn, user)
    prior = rows(
        conn,
        """SELECT request_hash,response_snapshot FROM idempotency_keys
        WHERE user_id=%s AND operation='createPayment' AND client_key=%s""",
        user,
        key,
    )
    if prior:
        if prior[0]["request_hash"] != fingerprint:
            raise conflict(
                "IDEMPOTENCY_KEY_REUSED", "Klucz przypisano do innej płatności."
            )
        return view(owned(conn, user, prior[0]["response_snapshot"]["id"]))
    target = target_for(conn, user, order, modification)
    if (
        target["status"] != "PENDING_PAYMENT"
        or target["amount"] <= 0
        or target["expires_at"] <= now
    ):
        raise conflict(
            "PAYMENT_NOT_DUE", "To zamówienie lub ta zmiana nie oczekuje na płatność."
        )
    prior = rows(
        conn,
        """SELECT * FROM payments WHERE (order_id=%s OR modification_id=%s)
        AND provider=%s AND status IN ('PENDING','REVIEW') ORDER BY created_at DESC LIMIT 1""",
        order,
        modification,
        provider,
    )
    if prior:
        ident = prior[0]["id"]
    else:
        expires = hold_payment_points(conn, wallet, target, order, modification, now)
        ident = uuid4()
        status = "PENDING"
        if origin:
            session = str(uuid4())
            url = origin + DEMO_PATH + session
        else:
            session = str(ident)
            minutes = max(1, min(99, ceil((expires - now).total_seconds() / 60)))
            # A token is only exposed after commit. An unused registration can be retried.
            try:
                url = p24.Sandbox.configured().register(
                    session, target["amount"], target["email"], minutes
                )
            except p24.RejectedRegistration:
                release_payment_points(conn, order, modification)
                url, status = None, "FAILED"
        conn.exec_driver_sql(
            """INSERT INTO payments(id,order_id,modification_id,provider,session_id,amount_grosz,
            currency,status,created_at,redirect_url) VALUES (%s,%s,%s,%s,%s,%s,'PLN',%s,%s,%s)""",
            (
                ident,
                order,
                modification,
                provider,
                session,
                target["amount"],
                status,
                now,
                url,
            ),
        )
        event(conn, ident, f"register/{ident}", "REGISTER", status)
    conn.exec_driver_sql(
        """INSERT INTO idempotency_keys(id,user_id,operation,client_key,request_hash,http_status,response_snapshot,created_at)
        VALUES (%s,%s,'createPayment',%s,%s,201,%s,%s)""",
        (uuid4(), user, key, fingerprint, Jsonb({"id": str(ident)}), now),
    )
    return view(owned(conn, user, ident))


def payment_status(conn, user, ident, cancel=False):
    if cancel:
        refresh_owner(conn, user)
    payment = owned(conn, user, ident)
    if (
        cancel
        and payment["provider"] in (p24.PROVIDER, "DEMO")
        and payment["status"] == "PENDING"
    ):
        conn.exec_driver_sql(
            "UPDATE payments SET status='CANCELLED',redirect_url=NULL WHERE id=%s",
            (ident,),
        )
        release_payment_points(conn, payment["order_id"], payment["modification_id"])
        event(conn, ident, f"cancel/{ident}", "CANCEL", "CANCELLED")
        payment = owned(conn, user, ident)
    return view(payment)


def demo_attempt(conn, token, *, confirm=None, limits=None):
    if demo_origin() is None:
        raise missing()
    found = rows(
        conn,
        """SELECT p.id,o.user_id FROM payments p
        LEFT JOIN order_modifications m ON m.id=p.modification_id
        JOIN orders o ON o.id=coalesce(p.order_id,m.order_id)
        WHERE p.provider='DEMO' AND p.session_id=%s""",
        str(token),
    )
    if not found:
        raise missing()
    user, ident = found[0]["user_id"], found[0]["id"]
    if confirm is None:
        return view(owned(conn, user, ident))
    if not confirm:
        return payment_status(conn, user, ident, cancel=True)
    _, now = refresh_owner(conn, user)
    payment = owned(conn, user, ident)
    if payment["status"] != "PENDING":
        return view(payment)
    target = target_for(conn, user, payment["order_id"], payment["modification_id"])
    status = settle_verified(conn, payment, target, limits, now, rejected="FAILED")
    if status == "FAILED":
        release_payment_points(conn, payment["order_id"], payment["modification_id"])
    conn.exec_driver_sql(
        """UPDATE payments SET status=%s,verified_at=%s,redirect_url=NULL WHERE id=%s""",
        (status, now if status == "VERIFIED" else None, ident),
    )
    event(conn, ident, f"demo/{ident}", "VERIFY", status)
    return view(owned(conn, user, ident))


def settle_verified(conn, payment, target, limits, now, *, rejected):
    try:
        with conn.begin_nested():
            settle(conn, payment, target, limits, now)
            end = conn.exec_driver_sql("SELECT clock_timestamp()").scalar_one()
            if (
                end >= target["expires_at"]
                or end.astimezone(WARSAW).date() != now.astimezone(WARSAW).date()
            ):
                raise changed()
        return "VERIFIED"
    except ServiceError as exc:
        if exc.code != "QUOTE_CHANGED":
            raise
        return rejected


def reconcile_return(conn, ident, actor):
    matches = rows(
        conn,
        """SELECT p.*,o.user_id FROM payments p
        LEFT JOIN order_modifications m ON m.id=p.modification_id
        JOIN orders o ON o.id=coalesce(p.order_id,m.order_id)
        WHERE p.id=%s AND p.provider=%s""",
        ident,
        p24.PROVIDER,
    )
    if not matches:
        raise missing()
    user = matches[0]["user_id"]
    lock_wallet(conn, user)
    payment = owned(conn, user, ident)
    if rows(
        conn,
        "SELECT 1 FROM payment_events WHERE payment_id=%s AND kind='RETURN_CONFIRMED'",
        ident,
    ):
        return view(payment)
    if payment["status"] != "REVIEW" or not payment["provider_transaction_id"]:
        raise conflict(
            "PAYMENT_NOT_IN_REVIEW", "Ta wpłata nie oczekuje na rozpatrzenie."
        )
    reported = p24.Sandbox.configured().request(
        "GET", "by/sessionId/" + payment["session_id"]
    )
    expected = {
        "sessionId": payment["session_id"],
        "orderId": payment["provider_transaction_id"],
        "amount": payment["amount_grosz"],
        "currency": payment["currency"],
        "status": 3,
    }
    if any(reported.get(k) != v for k, v in expected.items()):
        raise conflict(
            "RETURN_NOT_CONFIRMED", "Sandbox nie potwierdził zwrotu tej wpłaty."
        )
    conn.exec_driver_sql("UPDATE payments SET status='CANCELLED' WHERE id=%s", (ident,))
    event(conn, ident, f"return/{ident}", "RETURN_CONFIRMED", "RETURNED")
    conn.exec_driver_sql(
        """INSERT INTO audit_logs(id,actor_id,action,entity_type,entity_id,request_id,occurred_at)
        VALUES (%s,%s,'PAYMENT_RETURN_CONFIRMED','PAYMENT',%s,%s,clock_timestamp())""",
        (uuid4(), actor, ident, uuid4()),
    )
    return view(owned(conn, user, ident))


def receive(database, notice, limits):
    gateway = p24.Sandbox.configured()
    gateway.authenticate(notice)
    with database.begin() as conn:
        found = rows(
            conn,
            """SELECT p.*,o.user_id FROM payments p LEFT JOIN order_modifications m ON m.id=p.modification_id
            JOIN orders o ON o.id=coalesce(p.order_id,m.order_id) WHERE p.provider=%s AND p.session_id=%s""",
            p24.PROVIDER,
            notice.sessionId,
        )
        if not found:
            raise missing()
        payment = found[0]
        ident, user = payment["id"], payment["user_id"]
        incorrect = not (
            notice.amount == notice.originAmount == payment["amount_grosz"]
            and notice.currency == payment["currency"]
        )
        if incorrect:
            event(
                conn,
                ident,
                f"amount/{ident}/{notice.orderId}",
                "NOTIFICATION",
                "AMOUNT_MISMATCH",
            )
        elif payment["provider_transaction_id"] == notice.orderId and payment[
            "status"
        ] in ("REVIEW", "VERIFIED"):
            return
    if incorrect:
        raise ServiceError(
            422,
            "P24_AMOUNT_MISMATCH",
            "Kwota powiadomienia jest niezgodna z próbą płatności.",
        )
    gateway.verify(notice)
    with database.begin() as conn:
        _, now = refresh_owner(conn, user)
        payment = owned(conn, user, ident)
        target = target_for(conn, user, payment["order_id"], payment["modification_id"])
        remote = payment["provider_transaction_id"]
        if remote is not None:
            if remote != notice.orderId:
                event(
                    conn,
                    ident,
                    f"extra/{ident}/{notice.orderId}",
                    "ADDITIONAL_TRANSFER",
                    "REVIEW",
                )
            return
        status = settle_verified(conn, payment, target, limits, now, rejected="REVIEW")
        conn.exec_driver_sql(
            """UPDATE payments SET status=%s,provider_transaction_id=%s,verified_at=%s,
            redirect_url=NULL WHERE id=%s""",
            (status, notice.orderId, now, ident),
        )
        event(conn, ident, f"p24/{ident}/{notice.orderId}", "VERIFY", status)
        conn.exec_driver_sql(
            """INSERT INTO audit_logs(id,actor_id,action,entity_type,entity_id,request_id,occurred_at)
            VALUES (%s,%s,%s,'PAYMENT',%s,%s,%s)""",
            (uuid4(), user, "PAYMENT_" + status, ident, uuid4(), now),
        )
