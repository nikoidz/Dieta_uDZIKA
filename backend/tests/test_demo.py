from datetime import datetime, timedelta
from uuid import uuid4

from demo import (
    WALLET,
    WARSAW,
    apply_demo_change,
    checkout,
    create,
    customer,
    one,
    populate_demo,
    verify_demo_payment,
)


def test_demo_can_be_imported_twice(database):
    now = datetime(2026, 11, 29, 12, tzinfo=WARSAW)
    for instant in (now, now + timedelta(days=2)):
        with database.begin() as connection:
            populate_demo(connection.connection.driver_connection, instant)
    with database.begin() as connection:
        assert dict(
            connection.exec_driver_sql(
                "SELECT status,count(*) FROM orders WHERE left(order_number,5)='DEMO-' GROUP BY status"
            ).all()
        ) == {"ACTIVE": 1, "CANCELLED": 1, "COMPLETED": 1}
        assert (
            connection.exec_driver_sql(
                "SELECT count(*) FROM users WHERE role='CUSTOMER'"
            ).scalar_one()
            == 2
        )
        assert (
            connection.exec_driver_sql("""SELECT count(DISTINCT l.expires_on) FROM loyalty_point_lots l
            JOIN loyalty_transactions t ON t.lot_id=l.id JOIN orders o ON o.id=t.order_id
            WHERE left(o.order_number,5)='DEMO-'""").scalar_one()
            == 2
        )


def test_restore_of_expired_points(database):
    now = datetime(2026, 12, 20, 12, tzinfo=WARSAW)
    lot = uuid4()
    with database.begin() as connection:
        db = connection.connection.driver_connection
        customer(db, now)
        create(
            db,
            "loyalty_point_lots",
            lot,
            wallet_id=WALLET,
            initial_units=1700,
            issued_at=now - timedelta(days=364),
            expires_on=now.date() + timedelta(days=1),
        )
        create(
            db,
            "loyalty_transactions",
            uuid4(),
            lot_id=lot,
            kind="GRANT",
            delta_units=1700,
            event_key=str(lot),
            occurred_at=now - timedelta(days=364),
        )
        purchase = checkout(db, "TEST-EXPIRE", "classic", 1, 1700, now, lot)
        verify_demo_payment(db, purchase, now)
    with database.begin() as connection:
        db = connection.connection.driver_connection
        assert apply_demo_change(db, purchase, None, 1, now + timedelta(days=1))
        assert (
            one(
                db,
                "SELECT sum(delta_units) balance FROM loyalty_transactions WHERE lot_id=%s",
                (lot,),
            )["balance"]
            == 0
        )
        assert (
            one(
                db,
                "SELECT delta_units FROM loyalty_transactions WHERE lot_id=%s AND kind='EXPIRE'",
                (lot,),
            )["delta_units"]
            == -1700
        )
