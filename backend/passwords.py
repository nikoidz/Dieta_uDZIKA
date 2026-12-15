"""Odzyskiwanie dostępu do konta i zmiana hasła."""

import hmac
from typing import Annotated
from uuid import UUID, uuid4

from api_common import ServiceError, rows
from argon2.exceptions import InvalidHashError, VerificationError
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from registration import (
    PASSWORDS,
    NewPassword,
    Verification,
    confirmation_origin,
    digest,
    queue_account_email,
    secret_for,
)
from sessions import expired, revoke_sessions


class ResetPassword(Verification):
    new_password: NewPassword


class Reauth(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: Annotated[SecretStr, Field(min_length=1, max_length=1024)]


class ChangePassword(Reauth):
    new_password: NewPassword


def reset_secret(ident, user):
    return secret_for(ident, user["id"], user["email"], b"password-reset/v1")


def invalidate_links(conn, user):
    conn.exec_driver_sql(
        "UPDATE password_reset_tokens SET used_at=clock_timestamp() WHERE user_id=%s AND used_at IS NULL",
        (user,),
    )


def request_reset(conn, email):
    confirmation_origin()
    owners = rows(
        conn,
        """SELECT id,email FROM users WHERE lower(email)=%s AND deleted_at IS NULL
        AND account_status<>'DELETED' FOR UPDATE""",
        email,
    )
    if not owners:
        return
    user = owners[0]
    ident = uuid4()
    invalidate_links(conn, user["id"])
    conn.exec_driver_sql(
        """INSERT INTO password_reset_tokens(id,user_id,token_hash,created_at,expires_at)
        VALUES (%s,%s,%s,clock_timestamp(),clock_timestamp()+interval '30 minutes')""",
        (ident, user["id"], digest(reset_secret(ident, user))),
    )
    queue_account_email(conn, user["id"], f"password-reset/{ident}", "PASSWORD_RESET")


def reset_link(conn, event):
    prefix, _, suffix = event["event_key"].partition("/")
    if prefix != "password-reset":
        raise ValueError("Niepoprawne zdarzenie resetowania hasła.")
    ident = UUID(suffix)
    owners = rows(
        conn,
        """SELECT u.id,u.email,t.token_hash FROM users u JOIN password_reset_tokens t
        ON t.user_id=u.id WHERE t.id=%s AND u.id=%s AND u.deleted_at IS NULL AND u.account_status<>'DELETED'
        AND t.used_at IS NULL AND t.expires_at>clock_timestamp()""",
        ident,
        event["user_id"],
    )
    if owners:
        secret = reset_secret(ident, owners[0])
        if hmac.compare_digest(digest(secret), owners[0]["token_hash"]):
            return owners[0]["email"], confirmation_origin() + "/reset-hasla#" + secret
    return None


def replace_password(conn, user, new_password):
    conn.exec_driver_sql(
        """UPDATE users SET password_hash=%s,password_changed_at=clock_timestamp(),updated_at=clock_timestamp()
        WHERE id=%s""",
        (PASSWORDS.hash(new_password.get_secret_value()), user),
    )
    invalidate_links(conn, user)
    conn.exec_driver_sql(
        "UPDATE email_change_tokens SET used_at=clock_timestamp() WHERE user_id=%s AND used_at IS NULL",
        (user,),
    )
    revoke_sessions(conn, user)
    queue_account_email(conn, user, f"password-changed/{uuid4()}", "PASSWORD_CHANGED")


def reset_password(conn, form):
    hashed = digest(form.token.get_secret_value())
    owners = rows(
        conn,
        """SELECT u.id,u.email,t.id AS token_id FROM users u JOIN password_reset_tokens t
        ON t.user_id=u.id WHERE t.token_hash=%s AND t.used_at IS NULL AND t.expires_at>clock_timestamp()
        AND u.deleted_at IS NULL AND u.account_status<>'DELETED' FOR UPDATE OF u""",
        hashed,
    )
    if owners:
        user = owners[0]
        # Ponowna kontrola po uzyskaniu blokady uwzględnia równoległą zmianę hasła lub adresu.
        if hmac.compare_digest(digest(reset_secret(user["token_id"], user)), hashed):
            used = conn.exec_driver_sql(
                """UPDATE password_reset_tokens SET used_at=clock_timestamp()
                WHERE id=%s AND used_at IS NULL AND expires_at>clock_timestamp()""",
                (user["token_id"],),
            )
            if used.rowcount:
                replace_password(conn, user["id"], form.new_password)
                return
    raise ServiceError(
        422, "INVALID_RESET_TOKEN", "Link jest nieważny, został już użyty lub wygasł."
    )


def reauthenticate(conn, user, password):
    account = (
        conn.exec_driver_sql(
            """SELECT password_hash,email FROM users WHERE id=%s AND
        deleted_at IS NULL AND account_status<>'DELETED' FOR UPDATE""",
            (user,),
        )
        .mappings()
        .one_or_none()
    )
    if account is None:
        raise expired()
    try:
        PASSWORDS.verify(account["password_hash"], password.get_secret_value())
    except (InvalidHashError, VerificationError) as exc:
        raise ServiceError(
            403, "WRONG_PASSWORD", "Aktualne hasło jest niepoprawne."
        ) from exc
    return account


def change_password(conn, user, form):
    reauthenticate(conn, user, form.current_password)
    replace_password(conn, user, form.new_password)
