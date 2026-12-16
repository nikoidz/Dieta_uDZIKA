"""Wiadomości odbiorowe i sprawdzenie danych po teście Androida."""

import re
import time
from contextlib import contextmanager
from secrets import token_urlsafe

import httpx
from testcontainers.core.container import DockerContainer

ORIGIN = "http://127.0.0.1:8000"
EMAIL = "linki-odbior@dietaudzika.test"


@contextmanager
def mailbox():
    from mail_delivery import MailSettings, dispatch

    mail = DockerContainer("axllent/mailpit:v1.27.4")
    mail.ports.update({str(port): ("127.0.0.1", None) for port in (1025, 8025)})
    with mail:
        settings = MailSettings(
            "mailpit",
            "127.0.0.1",
            int(mail.get_exposed_port(1025)),
            "powiadomienia@dieta-udzika.test",
            None,
            None,
        )
        url = f"http://127.0.0.1:{mail.get_exposed_port(8025)}/api/v1"
        with httpx.Client(base_url=url, trust_env=False) as client:
            for attempt in range(50):
                try:
                    client.get("messages").raise_for_status()
                    break
                except (httpx.TransportError, httpx.HTTPStatusError):
                    if attempt == 49:
                        raise
                    time.sleep(0.1)

            def read_link(database, recipient, path):
                dispatch(database, settings)
                for item in (
                    client.get("messages").raise_for_status().json()["messages"]
                ):
                    if not any(to["Address"] == recipient for to in item["To"]):
                        continue
                    body = (
                        client.get("message/" + item["ID"])
                        .raise_for_status()
                        .json()["Text"]
                    )
                    match = re.search(
                        re.escape(ORIGIN + path) + r"#[A-Za-z0-9_-]{43}\b", body
                    )
                    if match:
                        return match[0]
                raise RuntimeError(f"Brak wiadomości odbiorowej z odnośnikiem {path}.")

            yield read_link


def prepare_mail_links(database, presentation_password):
    from demo import PRESENTATION
    from renewals import enqueue_due

    old_password = token_urlsafe(24)
    new_password = token_urlsafe(24)
    new_email = "link-zmiany@dietaudzika.test"
    deadline = time.monotonic() + 10
    with httpx.Client(base_url=ORIGIN, trust_env=False) as api:
        while True:
            try:
                api.get("/health/ready").raise_for_status()
                break
            except (httpx.TransportError, httpx.HTTPStatusError):
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.1)
        assert (
            api.post(
                "/api/v1/auth/register",
                json={
                    "first_name": "Ola",
                    "last_name": "Odbiór",
                    "birth_date": "1990-01-01",
                    "email": EMAIL,
                    "password": old_password,
                    "accepted_demo_terms": True,
                },
            ).status_code
            == 202
        )
        assert (
            api.post("/api/v1/auth/forgot-password", json={"email": EMAIL}).status_code
            == 202
        )
        login = (
            api.post(
                "/api/v1/auth/login",
                json={"email": PRESENTATION.email, "password": presentation_password},
            )
            .raise_for_status()
            .json()
        )
        assert (
            api.post(
                "/api/v1/users/me/change-email",
                headers={"Authorization": "Bearer " + login["access_token"]},
                json={
                    "current_password": presentation_password,
                    "new_email": new_email,
                },
            ).status_code
            == 202
        )
    with database.begin() as conn:
        assert enqueue_due(conn, user=PRESENTATION.user) == 1
    with mailbox() as read_link:
        links = {
            "verifyLink": read_link(database, EMAIL, "/potwierdz-email"),
            "resetLink": read_link(database, EMAIL, "/reset-hasla"),
            "emailChangeLink": read_link(database, new_email, "/zmiana-email"),
            "renewalLink": read_link(database, PRESENTATION.email, "/przedluz-diete"),
            "resetPassword": new_password,
        }
    return links, old_password


def check_mail_account(old_password, new_password):
    with httpx.Client(base_url=ORIGIN, trust_env=False) as api:

        def login(password):
            return api.post(
                "/api/v1/auth/login", json={"email": EMAIL, "password": password}
            )

        assert login(old_password).status_code == 401
        session = login(new_password).raise_for_status().json()
        profile = api.get(
            "/api/v1/users/me",
            headers={"Authorization": "Bearer " + session["access_token"]},
        )
        assert profile.raise_for_status().json()["email_verified"]
