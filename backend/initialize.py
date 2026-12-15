"""Transakcyjne przygotowanie schematu i katalogu przed startem backendu."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from catalog import seed
from db import engine


def main():
    database = engine()
    try:
        with database.begin() as conn:
            conn.exec_driver_sql(
                "SELECT pg_advisory_xact_lock(hashtextextended('dieta_udzika.initialize',0))"
            )
            config = Config(str(Path(__file__).with_name("alembic.ini")))
            config.attributes["connection"] = conn
            command.upgrade(config, "head")
            seed(conn.connection.driver_connection)
    finally:
        database.dispose()


if __name__ == "__main__":
    main()
