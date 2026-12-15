"""Osobny proces zadań cyklicznych Diety Udzika."""

import argparse
import logging
import os
import time
from pathlib import Path
from uuid import uuid4

from api_common import WARSAW
from db import engine
from delivery_jobs import complete_deliveries, deliveries_due
from mail_delivery import MailSettings, dispatch
from menu_integrity import check_menu_cycles
from point_jobs import process_wallet, wallets_due
from renewals import enqueue_due
from sqlalchemy.exc import SQLAlchemyError

LOG = logging.getLogger("dieta.worker")
JOB = "loyalty_maintenance"


def claim(conn, job):
    # Blokada obejmuje wybór okresu i przejęcie starej dzierżawy, także na granicy godzin.
    locked = conn.exec_driver_sql(
        "SELECT pg_try_advisory_xact_lock(hashtextextended(%s,0))", (job,)
    ).scalar_one()
    if not locked:
        return None
    now = conn.exec_driver_sql("SELECT clock_timestamp()").scalar_one()
    period = now.astimezone(WARSAW).strftime("%Y-%m-%dT%H%z")
    conn.exec_driver_sql(
        """UPDATE scheduled_job_runs SET status='FAILED',finished_at=%s
        WHERE job_name=%s AND status='RUNNING' AND lease_until<=%s""",
        (now, job, now),
    )
    return conn.exec_driver_sql(
        """INSERT INTO scheduled_job_runs
        (id,job_name,period_key,status,started_at,lease_until)
        SELECT %s,%s,%s,'RUNNING',%s,clock_timestamp()+interval '5 minutes'
        WHERE NOT EXISTS (SELECT 1 FROM scheduled_job_runs WHERE job_name=%s AND status='RUNNING')
        ON CONFLICT (job_name,period_key) DO UPDATE SET status='RUNNING',started_at=excluded.started_at,
        lease_until=excluded.lease_until,finished_at=NULL WHERE scheduled_job_runs.status='FAILED'
        RETURNING id,started_at""",
        (uuid4(), job, period, now, job),
    ).one_or_none()


def run_owner_job(database, job, owners_due, process_owner, summary):
    with database.begin() as conn:
        run = claim(conn, job)
    if run is None:
        return
    try:
        with database.connect() as conn:
            owners = owners_due(conn)
        first_total = second_total = failures = 0
        for owner in owners:
            try:
                with database.begin() as conn:
                    renewed = conn.exec_driver_sql(
                        """UPDATE scheduled_job_runs
                        SET lease_until=clock_timestamp()+interval '5 minutes'
                        WHERE id=%s AND started_at=%s AND status='RUNNING'""",
                        tuple(run),
                    )
                    if not renewed.rowcount:
                        return
                    first, second = process_owner(conn, owner)
                first_total += first
                second_total += second
            except SQLAlchemyError as exc:
                failures += 1
                LOG.error("Błąd zadania %s dla konta (%s).", job, type(exc).__name__)
        if failures:
            raise RuntimeError(
                f"{job}: liczba kont wymagających ponowienia: {failures}"
            )
    except Exception:
        with database.begin() as conn:
            finish(conn, run, "FAILED")
        raise
    with database.begin() as conn:
        finish(conn, run, "COMPLETED")
    LOG.info(summary, first_total, second_total)


def run_once(database):
    run_owner_job(
        database,
        JOB,
        wallets_due,
        process_wallet,
        "Zaksięgowane wygaśnięcia: %d. Przygotowane przypomnienia: %d.",
    )


def run_deliveries(database):
    run_owner_job(
        database,
        "delivery_completion",
        deliveries_due,
        complete_deliveries,
        "Zakończone dni dostaw: %d. Zamknięte zamówienia: %d.",
    )


def finish(conn, run, status):
    conn.exec_driver_sql(
        """UPDATE scheduled_job_runs SET status=%s,finished_at=clock_timestamp(),
        lease_until=clock_timestamp() WHERE id=%s AND started_at=%s AND status='RUNNING'""",
        (status, *run),
    )


def run_menu_check(database, *, diagnostic=False):
    with database.begin() as conn:
        # Katalog, receptury i konfigurację odczytujemy z tej samej wersji bazy.
        conn.exec_driver_sql("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        if diagnostic:
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            run = None
        else:
            run = claim(conn, "menu_cycle_integrity")
            if run is None:
                return True
        try:
            with conn.begin_nested():
                versions, diets = check_menu_cycles(conn)
        except ValueError as exc:
            LOG.error("Kontrola jadłospisu: %s", exc)
            valid = False
        except SQLAlchemyError as exc:
            LOG.error("Błąd odczytu jadłospisu (%s).", type(exc).__name__)
            valid = False
        else:
            LOG.info(
                "Sprawdzone wersje jadłospisu: %d. Aktywne diety: %d.", versions, diets
            )
            valid = True
        if run is not None:
            finish(conn, run, "COMPLETED" if valid else "FAILED")
    return valid


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--once", action="store_true", help="Obsłuż bieżący okres i zakończ."
    )
    mode.add_argument(
        "--check-menu-cycles",
        action="store_true",
        help="Sprawdź teraz wyłącznie jadłospisy w trybie odczytu i zakończ.",
    )
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    database = engine()
    heartbeat = os.getenv("WORKER_HEARTBEAT_FILE")
    try:
        while True:
            failed = False
            try:
                valid = run_menu_check(database, diagnostic=args.check_menu_cycles)
                failed = not valid
            except SQLAlchemyError as exc:
                LOG.error(
                    "Kontrola jadłospisu wymaga ponowienia (%s).", type(exc).__name__
                )
                failed = True
            if args.check_menu_cycles:
                return int(failed)
            try:
                run_deliveries(database)
            except (SQLAlchemyError, RuntimeError) as exc:
                LOG.error(
                    "Zamykanie dostaw wymaga ponowienia (%s).", type(exc).__name__
                )
                failed = True
            try:
                with database.begin() as conn:
                    enqueue_due(conn)
                run_once(database)
            except (SQLAlchemyError, RuntimeError) as exc:
                LOG.error("Cykl wymaga ponowienia (%s).", type(exc).__name__)
                failed = True
            try:
                dispatch(database, MailSettings.configured())
            except (SQLAlchemyError, ValueError) as exc:
                LOG.error(
                    "Nie udało się obsłużyć kolejki SMTP (%s).", type(exc).__name__
                )
                failed = True
            if args.once:
                return int(failed)
            if heartbeat and not failed:
                Path(heartbeat).touch()
            time.sleep(60)
    except KeyboardInterrupt:
        return 0
    finally:
        database.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
