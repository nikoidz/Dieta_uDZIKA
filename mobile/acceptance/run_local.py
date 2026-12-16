"""Odbiór APK z lokalnym FastAPI i jednorazową bazą. Wymaga działającego emulatora."""

import os
import socket
import subprocess
import sys
from contextlib import ExitStack
from datetime import date, datetime
from pathlib import Path
from secrets import token_urlsafe
from threading import Thread

import uvicorn
from geocoder_fixture import geocoder_fixture
from mail_links import check_mail_account, mailbox, prepare_mail_links
from testcontainers.community.postgres import PostgresContainer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from api_common import WARSAW
from bootstrap_admin import provision
from db import engine
from demo import PRESENTATION, populate_presentation
from initialize import main as initialize
from loyalty import available_units
from registration import PASSWORDS
from renewals import enqueue_due


def renewal_code(database):
    with database.begin() as conn:
        assert enqueue_due(conn, user=PRESENTATION.user) == 1
    with mailbox() as read_link:
        return read_link(database, PRESENTATION.email, "/przedluz-diete").split("#", 1)[
            1
        ]


def main():
    if not os.environ.get("ANDROID_SERIAL", "").startswith("emulator-"):
        raise SystemExit("Ustaw ANDROID_SERIAL na identyfikator testowego emulatora.")
    visual_theme = os.environ.get("DIETA_VISUAL_THEME")
    renewal = os.environ.get("DIETA_RENEWAL") == "1"
    group_changes = os.environ.get("DIETA_GROUP_CHANGES") == "1"
    export_csv = os.environ.get("DIETA_EXPORT_CSV") == "1"
    demo_payment = os.environ.get("DIETA_DEMO_PAYMENT") == "1"
    addresses = os.environ.get("DIETA_ADDRESSES")
    mail_links = os.environ.get("DIETA_MAIL_LINKS") == "1"
    if visual_theme not in (None, "Dzienny", "Nocny"):
        raise SystemExit("DIETA_VISUAL_THEME przyjmuje Dzienny lub Nocny.")
    if addresses not in (None, "1", "GUS"):
        raise SystemExit("DIETA_ADDRESSES przyjmuje 1 lub GUS.")
    if renewal and (group_changes or demo_payment):
        raise SystemExit("Odbiór przedłużenia wymaga osobnego przebiegu.")
    if mail_links and (
        visual_theme
        or renewal
        or group_changes
        or export_csv
        or demo_payment
        or addresses
    ):
        raise SystemExit("Odbiór linków z poczty wymaga osobnego przebiegu.")
    pg = PostgresContainer("postgres:17", driver="psycopg", password=token_urlsafe(32))
    pg.ports["5432"] = ("127.0.0.1", None)
    with ExitStack() as fixtures, socket.socket() as listener, pg:
        listener.bind(("127.0.0.1", 8000))
        os.environ.update(
            DATABASE_URL=pg.get_connection_url(host="127.0.0.1"),
            ACCESS_TOKEN_SECRET=token_urlsafe(48),
            SMTP_MODE="mailpit",
            PUBLIC_BASE_URL="http://127.0.0.1:8000",
            LOCAL_DEMO_PAYMENTS="1" if demo_payment else "0",
        )
        if addresses == "1":
            os.environ["GEOCODER_SEARCH_URL"] = fixtures.enter_context(
                geocoder_fixture()
            )
        elif addresses == "GUS":
            os.environ["GEOCODER_SEARCH_URL"] = ""
            os.environ["GEOCODER_GUS_ENABLED"] = "1"
            os.environ["LOCAL_DEMO_GEOCODER"] = "0"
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
                if demo_payment:
                    env[prefix + "demoPayment"] = "1"
                if addresses:
                    env[prefix + "addresses"] = addresses
                if (
                    visual_theme
                    or renewal
                    or group_changes
                    or export_csv
                    or demo_payment
                    or addresses
                ):
                    env[prefix + "class"] = "pl.dietaudzika.app.LocalApiAcceptanceTest"
                if mail_links:
                    mail_arguments, old_password = prepare_mail_links(
                        database, password
                    )
                    env.update(
                        {prefix + key: value for key, value in mail_arguments.items()}
                    )
                    env[prefix + "class"] = (
                        "pl.dietaudzika.app.LocalMailLinkAcceptanceTest"
                    )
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
                if mail_links:
                    check_mail_account(old_password, mail_arguments["resetPassword"])
                    return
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
                        0 if demo_payment else (4410 if renewal else 4900),
                        4900 if demo_payment else 0,
                        renewal,
                    ), result
                    if addresses:
                        added = conn.exec_driver_sql(
                            """SELECT label,city,building,distance_km,is_default FROM addresses
                            WHERE user_id=%s AND label IN ('Adres testowy','Poza zasięgiem')""",
                            (PRESENTATION.user,),
                        ).all()
                        if addresses == "GUS":
                            (address,) = added
                            assert address[:3] == ("Adres testowy", "Warszawa", "1"), (
                                address
                            )
                            assert 0 < address.distance_km < 50, address
                            assert address.is_default, address
                        else:
                            assert added == [
                                ("Adres testowy", "Warszawa", "2", 0, False)
                            ], added
                    if demo_payment:
                        transaction = conn.exec_driver_sql(
                            """SELECT p.provider,p.status,p.amount_grosz FROM payments p
                            JOIN orders o ON o.id=p.order_id
                            WHERE o.user_id=%s AND o.order_number NOT LIKE 'POKAZ-%%'""",
                            (PRESENTATION.user,),
                        ).one()
                        assert transaction == ("DEMO", "VERIFIED", 4900), transaction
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
