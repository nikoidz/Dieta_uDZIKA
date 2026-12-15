import sys
from contextlib import contextmanager
from pathlib import Path
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from catalog import seed
from db import database_url


def pytest_addoption(parser):
    parser.addoption(
        "--postgres-container",
        action="store_true",
        help="Uruchom PostgreSQL 17 i Mailpit w tymczasowych kontenerach",
    )


@pytest.fixture(scope="session", autouse=True)
def test_services(request):
    if not request.config.getoption("--postgres-container"):
        yield
        return
    from testcontainers.community.postgres import PostgresContainer
    from testcontainers.core.container import DockerContainer

    pg = PostgresContainer("postgres:17", driver="psycopg", password=token_urlsafe(32))
    mail = DockerContainer("axllent/mailpit:v1.27.4")
    # Docker SDK accepts (host IP, ephemeral port) for each published port.
    pg.ports["5432"] = ("127.0.0.1", None)
    mail.ports.update({str(port): ("127.0.0.1", None) for port in (1025, 8025)})
    with pg, mail, pytest.MonkeyPatch.context() as settings:
        settings.setenv("DATABASE_URL", pg.get_connection_url(host="127.0.0.1"))
        settings.setenv("SMTP_HOST", "127.0.0.1")
        settings.setenv("SMTP_PORT", str(mail.get_exposed_port(1025)))
        settings.setenv(
            "DIETA_TEST_MAILPIT_HTTP_PORT", str(mail.get_exposed_port(8025))
        )
        yield


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(items):
    for item in items:
        if "database" in item.fixturenames:
            item.add_marker(pytest.mark.integration)


@pytest.fixture
def client(database, monkeypatch):
    import api

    monkeypatch.setenv("ACCESS_TOKEN_SECRET", token_urlsafe(48))
    monkeypatch.setattr(api, "engine", lambda: database)
    with TestClient(api.app) as session:
        yield session


@pytest.fixture(scope="module")
def database():
    with isolated_database() as scoped:
        yield scoped


@contextmanager
def isolated_database():
    url = make_url(database_url())
    if url.host not in ("localhost", "127.0.0.1", "::1"):
        pytest.fail("Test wymaga lokalnego PostgreSQL")
    admin = create_engine(url)
    schema = "test_dieta_" + uuid4().hex
    with admin.begin() as c:
        c.exec_driver_sql(f"CREATE SCHEMA {schema}")
    scoped = create_engine(
        url, connect_args={"options": f"-csearch_path={schema} -clock_timeout=8000"}
    )
    cfg = Config(str(BACKEND / "alembic.ini"))
    try:
        with scoped.begin() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, "head")
            command.downgrade(cfg, "base")
            assert conn.exec_driver_sql("SELECT to_regclass('orders')").scalar() is None
            command.upgrade(cfg, "head")
            seed(conn.connection.driver_connection)
            seed(conn.connection.driver_connection)
        yield scoped
    finally:
        scoped.dispose()
        with admin.begin() as c:
            c.exec_driver_sql(f"DROP SCHEMA {schema} CASCADE")
        admin.dispose()
