"""Transport SMTP i trwała kolejka prób wysyłki."""

import os
import smtplib
import ssl
from dataclasses import dataclass, field
from datetime import timedelta
from email import policy
from email.errors import HeaderParseError
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import format_datetime
from uuid import uuid4

from api_common import ServiceError
from mail_messages import render_message
from renewals import TEMPLATE as RENEWAL
from renewals import publish_sent

MAX_ATTEMPTS = 5


@dataclass(frozen=True)
class MailSettings:
    mode: str
    host: str
    port: int
    sender: str
    username: str | None
    password: str | None = field(repr=False)

    @classmethod
    def configured(cls):
        mode = os.getenv("SMTP_MODE", "mailpit").lower()
        if mode not in {"mailpit", "starttls", "ssl"}:
            raise ValueError("SMTP_MODE wymaga mailpit, starttls albo ssl.")
        host = os.getenv("SMTP_HOST", "127.0.0.1" if mode == "mailpit" else "")
        sender = os.getenv(
            "SMTP_FROM", "powiadomienia@dieta-udzika.test" if mode == "mailpit" else ""
        )
        port = int(
            os.getenv(
                "SMTP_PORT", {"mailpit": "1025", "starttls": "587", "ssl": "465"}[mode]
            )
        )
        user, password = os.getenv("SMTP_USERNAME"), os.getenv("SMTP_PASSWORD")
        if not host or not 1 <= port <= 65535 or bool(user) != bool(password):
            raise ValueError("Sprawdź host, port i komplet danych logowania SMTP.")
        if mode == "mailpit" and (
            host not in {"localhost", "127.0.0.1", "::1", "mailpit"} or user
        ):
            raise ValueError("Tryb Mailpit wymaga lokalnej skrzynki bez logowania.")
        mailbox(sender)
        return cls(mode, host, port, sender, user, password)


def mailbox(value):
    address = Address(addr_spec=value)
    if not address.domain or not address.username or any(c in value for c in "\r\n"):
        raise ValueError("Niewłaściwy adres pocztowy.")
    return address


def claim(database):
    with database.begin() as conn:
        event = (
            conn.exec_driver_sql("""SELECT * FROM notification_outbox
            WHERE status IN ('PENDING','PREPARING','SENDING') AND next_attempt_at<=clock_timestamp()
            ORDER BY next_attempt_at,created_at,id LIMIT 1 FOR UPDATE SKIP LOCKED""")
            .mappings()
            .one_or_none()
        )
        if event is None:
            return None
        if event["status"] != "PENDING":
            # Po przerwaniu DATA odpowiedź serwera mogła już nie dotrzeć do workera.
            status = "REVIEW" if event["status"] == "SENDING" else "RETRY"
            save_result(conn, event, status, "WORKER_INTERRUPTED")
            return {}
        attempt = event["attempts"] + 1
        conn.exec_driver_sql(
            """UPDATE notification_outbox SET attempts=%s,status='PREPARING',
            next_attempt_at=clock_timestamp()+interval '5 minutes' WHERE id=%s""",
            (attempt, event["id"]),
        )
        conn.exec_driver_sql(
            """INSERT INTO email_notifications
            (id,outbox_id,attempt,status,attempted_at) VALUES (%s,%s,%s,'PREPARING',clock_timestamp())""",
            (uuid4(), event["id"], attempt),
        )
        return {**event, "attempts": attempt, "status": "PREPARING"}


def save_result(conn, event, status, error=None):
    if status == "RETRY" and event["attempts"] >= MAX_ATTEMPTS:
        status = "FAILED"
    delay = (
        timedelta(minutes=2 ** (event["attempts"] - 1))
        if status == "RETRY"
        else timedelta()
    )
    updated = conn.exec_driver_sql(
        """UPDATE notification_outbox SET status=%s,
        next_attempt_at=clock_timestamp()+%s WHERE id=%s AND attempts=%s AND status=%s""",
        (
            "PENDING" if status == "RETRY" else status,
            delay,
            event["id"],
            event["attempts"],
            event["status"],
        ),
    )
    if updated.rowcount:
        if event["template"] == RENEWAL and status in (
            "ACCEPTED",
            "CAPTURED",
            "REVIEW",
        ):
            publish_sent(conn, event)
        conn.exec_driver_sql(
            """UPDATE email_notifications SET status=%s,error_code=%s
            WHERE outbox_id=%s AND attempt=%s""",
            (status, error, event["id"], event["attempts"]),
        )


def message_bytes(settings, event, content):
    recipient = mailbox(content["to"])
    sender = mailbox(settings.sender)
    utf8 = not (recipient.addr_spec + sender.addr_spec).isascii()
    msg = EmailMessage(policy=policy.SMTPUTF8 if utf8 else policy.SMTP)
    msg["From"] = Address("Dieta Udzika", sender.username, sender.domain)
    msg["To"] = recipient
    msg["Subject"] = content["subject"]
    msg["Message-ID"] = f"<{event['id']}@dieta-udzika.invalid>"
    msg["Date"] = format_datetime(event["created_at"])
    msg.set_content(content["text"], cte="base64")
    msg.add_alternative(content["html"], subtype="html", cte="base64")
    return recipient.addr_spec, utf8, msg


def require_ok(response, accepted):
    code, detail = response
    if code not in accepted:
        raise smtplib.SMTPResponseException(code, detail)


def deliver(database, settings, event):
    smtp = None
    status, error = "RETRY", None
    try:
        with database.connect() as conn:
            content = render_message(conn, event)
        if content is None:
            status = "SKIPPED"
        else:
            recipient, utf8, msg = message_bytes(settings, event, content)
            data = msg.as_bytes()
            if settings.mode == "ssl":
                smtp = smtplib.SMTP_SSL(
                    settings.host,
                    settings.port,
                    timeout=15,
                    context=ssl.create_default_context(),
                )
            else:
                smtp = smtplib.SMTP(settings.host, settings.port, timeout=15)
            smtp.ehlo_or_helo_if_needed()
            if settings.mode == "starttls":
                smtp.starttls(context=ssl.create_default_context())
                smtp.ehlo_or_helo_if_needed()
            if settings.username:
                smtp.login(settings.username, settings.password)
            if utf8 and not smtp.has_extn("SMTPUTF8"):
                raise smtplib.SMTPNotSupportedError("SMTPUTF8")
            require_ok(smtp.mail(settings.sender, ["SMTPUTF8"] if utf8 else []), {250})
            require_ok(smtp.rcpt(recipient), {250, 251})
            with database.begin() as conn:
                # Przed przekazaniem treści sprawdź ponownie adres, saldo i własność próby.
                locked = conn.exec_driver_sql(
                    """SELECT id FROM notification_outbox
                    WHERE id=%s AND status='PREPARING' AND attempts=%s FOR UPDATE""",
                    (event["id"], event["attempts"]),
                ).scalar_one_or_none()
                if locked is None:
                    return
                latest = render_message(conn, event)
                if latest != content:
                    save_result(
                        conn,
                        event,
                        "SKIPPED" if latest is None else "RETRY",
                        "CONTENT_CHANGED",
                    )
                    return
                if event["template"] == RENEWAL:
                    # Zachowujemy tylko skrót dokładnie tego tokena, który trafi do SMTP.
                    conn.exec_driver_sql(
                        "UPDATE notification_outbox SET encrypted_payload=%s WHERE id=%s",
                        (content["renewal_digest"], event["id"]),
                    )
                    conn.exec_driver_sql(
                        "UPDATE email_notifications SET attempted_at=clock_timestamp() WHERE outbox_id=%s AND attempt=%s",
                        (event["id"], event["attempts"]),
                    )
                conn.exec_driver_sql(
                    """UPDATE notification_outbox SET status='SENDING',
                    next_attempt_at=clock_timestamp()+interval '5 minutes' WHERE id=%s""",
                    (event["id"],),
                )
                conn.exec_driver_sql(
                    """UPDATE email_notifications SET status='SENDING',provider_message_id=%s
                    WHERE outbox_id=%s AND attempt=%s""",
                    (str(msg["Message-ID"]), event["id"], event["attempts"]),
                )
            event["status"] = "SENDING"
            require_ok(smtp.data(data), {250})
            status = "CAPTURED" if settings.mode == "mailpit" else "ACCEPTED"
    except ServiceError as exc:
        status, error = "RETRY", exc.code
    except smtplib.SMTPResponseException as exc:
        error = f"SMTP_{exc.smtp_code}"
        if 400 <= exc.smtp_code < 600:
            status = "RETRY" if exc.smtp_code < 500 else "FAILED"
        else:
            status = "REVIEW" if event["status"] == "SENDING" else "RETRY"
    except (ValueError, HeaderParseError, smtplib.SMTPNotSupportedError) as exc:
        status, error = "FAILED", type(exc).__name__
    except OSError as exc:
        status = "REVIEW" if event["status"] == "SENDING" else "RETRY"
        error = type(exc).__name__
    finally:
        if smtp is not None:
            smtp.close()
    with database.begin() as conn:
        save_result(conn, event, status, error)


def dispatch(database, settings, limit=50):
    for _ in range(limit):
        event = claim(database)
        if event is None:
            break
        if event:
            deliver(database, settings, event)
