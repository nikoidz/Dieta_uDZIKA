"""Rejestracja klienta i jednorazowe potwierdzenie adresu."""

import base64
import hashlib
import hmac
import os
from datetime import timedelta
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID, uuid4

from access import key
from api_common import ServiceError, rows, today, unavailable
from argon2 import PasswordHasher
from argon2.low_level import Type
from delivery_dates import DeliveryDate
from email_validator import EmailNotValidError, validate_email
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    StrictBool,
    StringConstraints,
    field_validator,
)

PASSWORDS = PasswordHasher(type=Type.ID)
NewPassword = Annotated[SecretStr, Field(min_length=12, max_length=1024)]
VERIFY_TEMPLATE = "VERIFY_EMAIL"
Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]


def normalized_email(value):
    try:
        return validate_email(
            value.strip(),
            check_deliverability=False,
            allow_smtputf8=False,
            test_environment=os.getenv("SMTP_MODE", "mailpit").lower() == "mailpit",
        ).normalized.lower()
    except EmailNotValidError as exc:
        raise ValueError("Podaj poprawny adres e-mail.") from exc


NormalizedEmail = Annotated[str, AfterValidator(normalized_email)]


class EmailInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: NormalizedEmail


class Registration(EmailInput):
    first_name: Name
    last_name: Name
    birth_date: DeliveryDate
    password: NewPassword
    accepted_demo_terms: StrictBool

    @field_validator("first_name", "last_name")
    @classmethod
    def printable_name(cls, value):
        if not value.isprintable():
            raise ValueError("Sprawdź dane osobowe.")
        return value

    @field_validator("birth_date")
    @classmethod
    def past_or_today(cls, value):
        if value > today():
            raise ValueError("Data urodzenia nie może być z przyszłości.")
        return value

    @field_validator("accepted_demo_terms")
    @classmethod
    def accepted(cls, value):
        if not value:
            raise ValueError("Potwierdź zapoznanie się z zasadami.")
        return value


class Verification(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: Annotated[SecretStr, Field(min_length=1, max_length=512)]


def limited(database, operation, identifier, maximum, window):
    # Osobna transakcja liczy także próby zakończone niepoprawnym tokenem.
    bucket = hmac.new(
        key().encode(), f"limit/{operation}/{identifier}".encode(), hashlib.sha256
    ).hexdigest()
    with database.begin() as conn:
        conn.exec_driver_sql("DELETE FROM auth_rate_limits WHERE expires_at<=now()")
        allowed = conn.exec_driver_sql(
            """INSERT INTO auth_rate_limits AS r (bucket,hits,expires_at)
            VALUES (%s,1,now()+%s) ON CONFLICT(bucket) DO UPDATE SET hits=r.hits+1
            WHERE r.hits<%s RETURNING hits""",
            (bucket, timedelta(seconds=window), maximum),
        ).scalar_one_or_none()
    if allowed is None:
        raise ServiceError(
            429, "RATE_LIMITED", "Zbyt wiele prób. Spróbuj ponownie później."
        )


def secret_for(record_id, user, email, purpose=b"verify-email/v1"):
    # Losowy identyfikator rekordu + PRF pozwalają workerowi odtworzyć tajny link.
    # Sama kopia bazy ani klucz zdarzenia pocztowego nie wystarczają do aktywacji.
    data = purpose + b"\0" + record_id.bytes + user.bytes + email.encode()
    return (
        base64.urlsafe_b64encode(hmac.digest(key().encode(), data, "sha256"))
        .decode()
        .rstrip("=")
    )


def digest(secret):
    return hashlib.sha256(secret.encode()).hexdigest()


def confirmation_origin():
    configured = os.getenv("PUBLIC_BASE_URL")
    local_mail = os.getenv("SMTP_MODE", "mailpit").lower() == "mailpit"
    origin = (configured or ("http://127.0.0.1:8000" if local_mail else "")).rstrip("/")
    url = urlsplit(origin)
    if (
        not url.hostname
        or url.username
        or url.password
        or url.path
        or url.query
        or url.fragment
    ):
        raise unavailable()
    if url.scheme != "https" and not (
        local_mail
        and url.scheme == "http"
        and url.hostname in ("localhost", "127.0.0.1", "::1")
    ):
        raise unavailable()
    return origin


def issue_verification(conn, user, email):
    confirmation_origin()
    ident = uuid4()
    conn.exec_driver_sql(
        """UPDATE email_verification_tokens SET used_at=now()
        WHERE user_id=%s AND used_at IS NULL""",
        (user,),
    )
    conn.exec_driver_sql(
        """INSERT INTO email_verification_tokens(id,user_id,token_hash,created_at,expires_at)
        VALUES (%s,%s,%s,now(),now()+interval '24 hours')""",
        (ident, user, digest(secret_for(ident, user, email))),
    )
    queue_account_email(conn, user, f"verify-email/{ident}", VERIFY_TEMPLATE)


def queue_account_email(conn, user, event_key, template):
    conn.exec_driver_sql(
        """INSERT INTO notification_outbox
        (id,user_id,event_key,template,encrypted_payload,status,attempts,next_attempt_at,created_at)
        VALUES (%s,%s,%s,%s,'','PENDING',0,now(),now())""",
        (uuid4(), user, event_key, template),
    )


def register(database, form):
    password_hash = PASSWORDS.hash(form.password.get_secret_value())
    with database.begin() as conn:
        user = conn.exec_driver_sql(
            """INSERT INTO users
            (id,first_name,last_name,birth_date,email,password_hash,role,account_status,email_verified,
             created_at,updated_at,demo_terms_accepted_at)
            VALUES (%s,%s,%s,%s,%s,%s,'CUSTOMER','UNVERIFIED',false,now(),now(),now())
            ON CONFLICT (lower(email)) WHERE deleted_at IS NULL DO NOTHING RETURNING id""",
            (
                uuid4(),
                form.first_name,
                form.last_name,
                form.birth_date,
                form.email,
                password_hash,
            ),
        ).scalar_one_or_none()
        if user:
            issue_verification(conn, user, form.email)


def resend(conn, email):
    owners = rows(
        conn,
        """SELECT id,email FROM users WHERE lower(email)=%s AND deleted_at IS NULL
        AND account_status='UNVERIFIED' AND NOT email_verified FOR UPDATE""",
        email,
    )
    if owners:
        issue_verification(conn, owners[0]["id"], owners[0]["email"])


def verify(conn, secret):
    token_hash = digest(secret)
    users = rows(
        conn,
        """SELECT u.id FROM users u JOIN email_verification_tokens t ON t.user_id=u.id
        WHERE t.token_hash=%s AND t.used_at IS NULL AND t.expires_at>clock_timestamp() AND u.deleted_at IS NULL
        AND u.account_status='UNVERIFIED' AND NOT u.email_verified FOR UPDATE OF u""",
        token_hash,
    )
    if users:
        user = users[0]["id"]
        consumed = conn.exec_driver_sql(
            """UPDATE email_verification_tokens SET used_at=clock_timestamp()
            WHERE user_id=%s AND token_hash=%s AND used_at IS NULL AND expires_at>clock_timestamp()""",
            (user, token_hash),
        )
        if consumed.rowcount:
            conn.exec_driver_sql(
                """UPDATE users SET email_verified=true,account_status='ACTIVE',
                updated_at=now() WHERE id=%s""",
                (user,),
            )
            return
    raise ServiceError(
        422,
        "INVALID_VERIFICATION_TOKEN",
        "Link jest nieważny, został już użyty lub wygasł.",
    )


def verification_link(conn, event):
    prefix, _, suffix = event["event_key"].partition("/")
    if prefix != "verify-email":
        raise ValueError("Niepoprawne zdarzenie weryfikacji.")
    ident = UUID(suffix)
    result = rows(
        conn,
        """SELECT u.id,u.first_name,u.email,t.token_hash FROM users u
        JOIN email_verification_tokens t ON t.user_id=u.id WHERE t.id=%s AND u.id=%s
        AND t.used_at IS NULL AND t.expires_at>now() AND u.account_status='UNVERIFIED'
        AND NOT u.email_verified AND u.deleted_at IS NULL""",
        ident,
        event["user_id"],
    )
    if result:
        user = result[0]
        secret = secret_for(ident, user["id"], user["email"])
        if hmac.compare_digest(digest(secret), user["token_hash"]):
            return user, confirmation_origin() + "/potwierdz-email#" + secret
    return None
