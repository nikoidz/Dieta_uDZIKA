"""Zmiana loginu po sprawdzeniu hasła i potwierdzeniu nowego adresu."""

import hmac
from uuid import UUID, uuid4

from api_common import ServiceError, rows
from passwords import Reauth, invalidate_links, reauthenticate
from registration import (
    NormalizedEmail,
    confirmation_origin,
    digest,
    queue_account_email,
    secret_for,
)
from sessions import expired, revoke_sessions
from sqlalchemy.exc import IntegrityError


class ChangeEmail(Reauth):
    new_email: NormalizedEmail


def unavailable_email():
    return ServiceError(422, "EMAIL_UNAVAILABLE", "Nie można użyć tego adresu e-mail.")


def change_secret(ident, user, old, new):
    return secret_for(ident, user, old + "\0" + new, b"change-email/v1")


def request_change(conn, user, form):
    old = reauthenticate(conn, user, form.current_password)["email"]
    new = form.new_email
    if conn.exec_driver_sql(
        "SELECT 1 FROM users WHERE lower(email)=%s AND deleted_at IS NULL", (new,)
    ).scalar_one_or_none():
        raise unavailable_email()
    confirmation_origin()
    ident = uuid4()
    secret = change_secret(ident, user, old, new)
    conn.exec_driver_sql(
        "UPDATE email_change_tokens SET used_at=clock_timestamp() WHERE user_id=%s AND used_at IS NULL",
        (user,),
    )
    conn.exec_driver_sql(
        """INSERT INTO email_change_tokens(id,user_id,token_hash,new_email,created_at,expires_at)
        VALUES (%s,%s,%s,%s,clock_timestamp(),clock_timestamp()+interval '24 hours')""",
        (ident, user, digest(secret), new),
    )
    queue_account_email(conn, user, f"email-change/{ident}", "EMAIL_CHANGE_VERIFY")


def confirm_change(conn, user, token):
    old = conn.exec_driver_sql(
        """SELECT email FROM users WHERE id=%s AND account_status<>'DELETED' AND deleted_at IS NULL
        FOR UPDATE""",
        (user,),
    ).scalar_one_or_none()
    if old is None:
        raise expired()
    hashed = digest(token)
    found = rows(
        conn,
        """UPDATE email_change_tokens SET used_at=clock_timestamp(),previous_email=%s
        WHERE user_id=%s AND token_hash=%s AND used_at IS NULL AND expires_at>clock_timestamp()
        RETURNING id,new_email""",
        old,
        user,
        hashed,
    )
    if not found or not hmac.compare_digest(
        digest(change_secret(found[0]["id"], user, old, found[0]["new_email"])), hashed
    ):
        raise ServiceError(
            422, "INVALID_EMAIL_CHANGE", "Link jest nieważny dla tego konta lub wygasł."
        )
    change = found[0]
    try:
        conn.exec_driver_sql(
            """UPDATE users SET email=%s,email_verified=true,account_status='ACTIVE',
            email_changed_at=clock_timestamp(),updated_at=clock_timestamp() WHERE id=%s""",
            (change["new_email"], user),
        )
    except IntegrityError as exc:
        if (
            getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
            == "users_live_email"
        ):
            raise unavailable_email() from exc
        raise
    invalidate_links(conn, user)
    conn.exec_driver_sql(
        "UPDATE email_verification_tokens SET used_at=clock_timestamp() WHERE user_id=%s AND used_at IS NULL",
        (user,),
    )
    revoke_sessions(conn, user)
    queue_account_email(conn, user, f"email-changed/{change['id']}", "EMAIL_CHANGED")


def change_link(conn, event):
    ident = UUID(event["event_key"].removeprefix("email-change/"))
    user = event["user_id"]
    found = rows(
        conn,
        """SELECT t.new_email,t.token_hash,u.email FROM email_change_tokens t
        JOIN users u ON u.id=t.user_id WHERE t.id=%s AND t.user_id=%s
        AND t.used_at IS NULL AND t.expires_at>clock_timestamp() AND u.deleted_at IS NULL
        AND u.account_status<>'DELETED'""",
        ident,
        user,
    )
    if found:
        row = found[0]
        secret = change_secret(ident, user, row["email"], row["new_email"])
        if hmac.compare_digest(digest(secret), row["token_hash"]):
            return row["new_email"], confirmation_origin() + "/zmiana-email#" + secret
    return None


def previous_recipient(conn, event):
    ident = UUID(event["event_key"].removeprefix("email-changed/"))
    return conn.exec_driver_sql(
        """SELECT t.previous_email FROM email_change_tokens t
        JOIN users u ON u.id=t.user_id WHERE t.id=%s AND t.user_id=%s AND t.used_at IS NOT NULL
        AND u.deleted_at IS NULL AND u.account_status<>'DELETED'""",
        (ident, event["user_id"]),
    ).scalar_one_or_none()
