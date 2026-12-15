"""Odbiór APK z lokalnym FastAPI i jednorazową bazą. Wymaga działającego emulatora."""

import os
import re
import socket
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path
from secrets import token_urlsafe
from threading import Thread

import httpx
import uvicorn
from testcontainers.community.postgres import PostgresContainer
from testcontainers.core.container import DockerContainer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from api_common import WARSAW
from bootstrap_admin import provision
from db import engine
from demo import PRESENTATION, populate_presentation
from initialize import main as initialize
from loyalty import available_units
from mail_delivery import MailSettings, dispatch
from registration import PASSWORDS
from renewals import enqueue_due


def renewal_code(database):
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
        with database.begin() as conn:
            assert enqueue_due(conn, user=PRESENTATION.user) == 1
        dispatch(database, settings)
        mailbox = f"http://127.0.0.1:{mail.get_exposed_port(8025)}/api/v1"
        with httpx.Client(base_url=mailbox, trust_env=False) as client:
            for item in client.get("messages").raise_for_status().json()["messages"]:
                if not any(to["Address"] == PRESENTATION.email for to in item["To"]):
                    continue
                body = (
                    client.get("message/" + item["ID"])
                    .raise_for_status()
                    .json()["Text"]
                )
                match = re.search(r"/przedluz-diete#([A-Za-z0-9_-]{43})", body)
                if match:
                    return match[1]
    raise RuntimeError("Brak oferty przedłużenia w skrzynce testowej.")


def main():
    if not os.environ.get("ANDROID_SERIAL", "").startswith("emulator-"):
        raise SystemExit("Ustaw ANDROID_SERIAL na identyfikator testowego emulatora.")
    visual_theme = os.environ.get("DIETA_VISUAL_THEME")
    renewal = os.environ.get("DIETA_RENEWAL") == "1"
    group_changes = os.environ.get("DIETA_GROUP_CHANGES") == "1"
    export_csv = os.environ.get("DIETA_EXPORT_CSV") == "1"
    if visual_theme not in (None, "Dzienny", "Nocny"):
        raise SystemExit("DIETA_VISUAL_THEME przyjmuje Dzienny lub Nocny.")
    if group_changes and renewal:
        raise SystemExit("Odbiór zmian grupowych i przedłużenia wymaga osobnych baz.")
    pg = PostgresContainer("postgres:17", driver="psycopg", password=token_urlsafe(32))
    pg.ports["5432"] = ("127.0.0.1", None)
    with socket.socket() as listener, pg:
        listener.bind(("127.0.0.1", 8000))
        os.environ.update(
            DATABASE_URL=pg.get_connection_url(host="127.0.0.1"),
            ACCESS_TOKEN_SECRET=token_urlsafe(48),
            SMTP_MODE="mailpit",
            PUBLIC_BASE_URL="http://127.0.0.1:8000",
        )
        initialize()
        password = token_urlsafe(24)
        database = engine()
        try:
            with database.begin() as conn:
                populate_presentation(conn, datetime.now(WARSAW))
                provision(
                    conn.connection.driver_connection,
                    "odbior-admin@dietaudzika.test",
                    "Admin",
                    "Odbiór",
                    date(1990, 1, 1),
                    password,
                )
                conn.exec_driver_sql(
                    "UPDATE users SET password_hash=%s WHERE id=%s",
                    (PASSWORDS.hash(password), PRESENTATION.user),
                )
            server = uvicorn.Server(uvicorn.Config("api:app", access_log=False))
            listener.listen()
            thread = Thread(target=server.run, kwargs={"sockets": [listener]})
            thread.start()
            try:
                env = {
                    **os.environ,
                    "ORG_GRADLE_PROJECT_android.testInstrumentationRunnerArguments.acceptancePassword": password,
                }
                prefix = (
                    "ORG_GRADLE_PROJECT_android.testInstrumentationRunnerArguments."
                )
                if visual_theme:
                    env[prefix + "visualTheme"] = visual_theme
                if renewal:
                    env[prefix + "renewalCode"] = renewal_code(database)
                if group_changes:
                    env[prefix + "groupChanges"] = "1"
                if export_csv:
                    env[prefix + "exportCsv"] = "1"
                if visual_theme or renewal or group_changes or export_csv:
                    env[prefix + "class"] = "pl.dietaudzika.app.LocalApiAcceptanceTest"
                wrapper = "gradlew.bat" if os.name == "nt" else "gradlew"
                subprocess.run(
                    [
                        str(ROOT / "mobile" / wrapper),
                        ":app:connectedDebugAndroidTest",
                        "--console=plain",
                    ],
                    cwd=ROOT / "mobile",
                    env=env,
                    check=True,
                )
                with database.connect() as conn:
                    result = conn.exec_driver_sql(
                        """SELECT o.status, o.points_used_units, o.payment_grosz,
                            EXISTS(SELECT 1 FROM discount_tokens t
                                   WHERE t.used_order_id=o.id AND t.user_id=o.user_id)
                        FROM orders o WHERE o.user_id=%s AND o.order_number NOT LIKE 'POKAZ-%%'""",
                        (PRESENTATION.user,),
                    ).one()
                    assert result == (
                        "ACTIVE",
                        4410 if renewal else 4900,
                        0,
                        renewal,
                    ), result
                    if renewal:
                        changed = conn.exec_driver_sql(
                            """SELECT v.kcal, d.version FROM order_days d
                            JOIN orders o ON o.id=d.order_id JOIN diet_variants v ON v.id=d.variant_id
                            WHERE o.user_id=%s AND o.order_number='POKAZ-PLAN'
                              AND d.status='SCHEDULED' AND d.version>1""",
                            (PRESENTATION.user,),
                        ).one()
                        assert changed == (1500, 2), changed
                        balance = available_units(
                            conn, PRESENTATION.user, datetime.now(WARSAW).date()
                        )
                        assert balance == 8390, balance
                    if group_changes:
                        changes = conn.exec_driver_sql(
                            """SELECT m.kind,m.status,count(md.day_id),sum((d.status='CANCELLED')::int)
                            FROM order_modifications m
                            JOIN modification_days md ON md.modification_id=m.id
                            JOIN order_days d ON d.id=md.day_id
                            JOIN orders o ON o.id=m.order_id
                            WHERE o.user_id=%s AND o.order_number='POKAZ-PLAN'
                              AND m.kind IN ('MODIFY_DAYS','CANCEL_DAYS') AND m.status<>'QUOTED'
                            GROUP BY m.id,m.kind,m.status ORDER BY m.kind""",
                            (PRESENTATION.user,),
                        ).all()
                        assert changes == [
                            ("CANCEL_DAYS", "APPLIED", 2, 2),
                            ("MODIFY_DAYS", "PENDING_PAYMENT", 2, 0),
                        ], changes
            finally:
                server.should_exit = True
                thread.join()
        finally:
            database.dispose()


if __name__ == "__main__":
    main()
