"""Sesje urządzeń i jednorazowa wymiana tokenów odświeżania."""

import secrets
from typing import Annotated
from uuid import uuid4

from access import issue_access
from api_common import ServiceError
from argon2.exceptions import InvalidHashError, VerificationError
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from registration import PASSWORDS, EmailInput, digest

DUMMY_HASH = PASSWORDS.hash(secrets.token_urlsafe(32))


class Login(EmailInput):
    password: Annotated[SecretStr, Field(min_length=1, max_length=1024)]


class Refresh(BaseModel):
    model_config = ConfigDict(extra="forbid")
    refresh_token: Annotated[SecretStr, Field(min_length=1, max_length=512)]


def expired():
    return ServiceError(401, "SESSION_EXPIRED", "Sesja wygasła. Zaloguj się ponownie.")


def pair(conn, user, family, expires_at):
    refresh = secrets.token_urlsafe(48)
    conn.exec_driver_sql(
        """INSERT INTO refresh_tokens
        (id,user_id,family_id,token_hash,created_at,expires_at)
        VALUES (%s,%s,%s,%s,now(),%s)""",
        (uuid4(), user, family, digest(refresh), expires_at),
    )
    return {
        "access_token": issue_access(user, family),
        "token_type": "Bearer",
        "expires_in": 900,
        "refresh_token": refresh,
    }


def login(conn, form):
    row = (
        conn.exec_driver_sql(
            """SELECT id,password_hash FROM users WHERE lower(email)=%s
        AND deleted_at IS NULL AND account_status<>'DELETED'""",
            (form.email,),
        )
        .mappings()
        .one_or_none()
    )
    try:
        PASSWORDS.verify(
            row["password_hash"] if row else DUMMY_HASH,
            form.password.get_secret_value(),
        )
    except (VerificationError, InvalidHashError):
        row = None
    if row:
        expiry = conn.exec_driver_sql(
            """UPDATE users SET last_login_at=now() WHERE id=%s AND password_hash=%s
            AND lower(email)=%s AND deleted_at IS NULL AND account_status<>'DELETED'
            RETURNING now()+interval '30 days'""",
            (row["id"], row["password_hash"], form.email),
        ).scalar_one_or_none()
        if expiry:
            return pair(conn, row["id"], uuid4(), expiry)
    raise ServiceError(
        401, "INVALID_CREDENTIALS", "Niepoprawny adres e-mail lub hasło."
    )


def exchange(conn, secret, *, logout=False):
    hashed = digest(secret)
    # Wszystkie wymiany i wylogowania użytkownika stosują tę samą blokadę.
    # Osobny SELECT po jej uzyskaniu widzi poprzednią zatwierdzoną rotację.
    user = conn.exec_driver_sql(
        """SELECT u.id FROM users u JOIN refresh_tokens t ON t.user_id=u.id
        WHERE t.token_hash=%s AND u.deleted_at IS NULL AND u.account_status<>'DELETED'
        FOR UPDATE OF u""",
        (hashed,),
    ).scalar_one_or_none()
    if user is None:
        return None
    token = (
        conn.exec_driver_sql(
            """SELECT family_id,expires_at,revoked_at IS NULL AND expires_at>clock_timestamp() AS valid
        FROM refresh_tokens WHERE token_hash=%s""",
            (hashed,),
        )
        .mappings()
        .one()
    )
    if logout or not token["valid"]:
        conn.exec_driver_sql(
            "UPDATE refresh_tokens SET revoked_at=now() WHERE family_id=%s AND revoked_at IS NULL",
            (token["family_id"],),
        )
        return None
    conn.exec_driver_sql(
        "UPDATE refresh_tokens SET revoked_at=now() WHERE token_hash=%s", (hashed,)
    )
    return pair(conn, user, token["family_id"], token["expires_at"])


def revoke_sessions(conn, user):
    conn.exec_driver_sql(
        "UPDATE refresh_tokens SET revoked_at=clock_timestamp() WHERE user_id=%s AND revoked_at IS NULL",
        (user,),
    )


def require_session(database, user, family):
    with database.connect() as conn:
        active = conn.exec_driver_sql(
            """SELECT 1 FROM refresh_tokens t JOIN users u ON u.id=t.user_id
            WHERE t.user_id=%s AND t.family_id=%s AND t.revoked_at IS NULL
            AND t.expires_at>now() AND u.deleted_at IS NULL AND u.account_status<>'DELETED' LIMIT 1""",
            (user, family),
        ).scalar_one_or_none()
    if not active:
        raise expired()
