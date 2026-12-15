"""Jawne utworzenie administratora z lokalnej konsoli."""

from datetime import UTC, date, datetime
from getpass import getpass
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.low_level import Type
from db import engine


def provision(conn, email, first, last, birth, password):
    email = email.strip().lower()
    if (
        len(password) < 12
        or "@" not in email
        or not first.strip()
        or not last.strip()
        or birth >= date.today()
    ):
        raise ValueError(
            "Sprawdź dane profilu i podaj hasło o długości co najmniej 12 znaków."
        )
    conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (email,))
    existing = conn.execute(
        "SELECT role FROM users WHERE lower(email)=%s AND deleted_at IS NULL", (email,)
    ).fetchone()
    if existing:
        if existing[0] != "ADMIN":
            raise ValueError("Adres należy do klienta.")
        return False
    now = datetime.now(UTC)
    ident = uuid4()
    conn.execute(
        """INSERT INTO users (id,email,first_name,last_name,birth_date,password_hash,role,
        account_status,email_verified,created_at,updated_at) VALUES (%s,%s,%s,%s,%s,%s,'ADMIN','ACTIVE',true,%s,%s)""",
        (
            ident,
            email,
            first.strip(),
            last.strip(),
            birth,
            PasswordHasher(type=Type.ID).hash(password),
            now,
            now,
        ),
    )
    conn.execute("INSERT INTO loyalty_wallets VALUES (%s,%s,%s)", (uuid4(), ident, now))
    return True


if __name__ == "__main__":
    email = input("E-mail administratora: ")
    first = input("Imię: ")
    last = input("Nazwisko: ")
    birth = date.fromisoformat(input("Data urodzenia (RRRR-MM-DD): "))
    password = getpass("Hasło administratora: ")
    with engine().begin() as connection:
        created = provision(
            connection.connection.driver_connection, email, first, last, birth, password
        )
    print("Utworzono konto." if created else "Administrator już istnieje.")
