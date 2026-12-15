import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL, create_engine

ROOT = Path(__file__).resolve().parents[1]


def database_url():
    load_dotenv(ROOT / ".env")
    configured = os.getenv("DATABASE_URL")
    if configured:
        scheme, separator, rest = configured.partition("://")
        if separator and scheme in {"postgres", "postgresql"}:
            return "postgresql+psycopg://" + rest
        return configured
    return URL.create(
        "postgresql+psycopg",
        "dieta",
        os.environ["POSTGRES_PASSWORD"],
        os.getenv("POSTGRES_HOST", "127.0.0.1"),
        int(os.getenv("POSTGRES_PORT", "55432")),
        "dieta_udzika",
    )


def engine():
    return create_engine(database_url())
