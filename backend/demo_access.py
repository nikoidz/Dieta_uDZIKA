"""Token ważny 15 minut dla lokalnego klienta demonstracyjnego."""

from access import issue_access
from db import database_url, engine
from demo import CUSTOMER
from sqlalchemy.engine import make_url

if __name__ == "__main__":
    if make_url(database_url()).host not in ("127.0.0.1", "localhost", "::1"):
        raise SystemExit("Wybierz lokalną bazę demonstracyjną.")
    with engine().connect() as conn:
        user = conn.exec_driver_sql(
            """SELECT id FROM users WHERE id=%s AND email='klient@example.invalid'
            AND role='CUSTOMER' AND email_verified AND account_status='ACTIVE' AND deleted_at IS NULL""",
            (CUSTOMER,),
        ).scalar_one_or_none()
    if not user:
        raise SystemExit("Najpierw zainicjalizuj lokalne dane demonstracyjne.")
    print(issue_access(user))
