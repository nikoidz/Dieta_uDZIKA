"""Zamknięcie konta z zachowaniem rozliczonej historii zamówień."""

from uuid import uuid4

from api_common import ServiceError
from orders import expire_holds
from passwords import reauthenticate


def require_settled(conn, user):
    wallet = conn.exec_driver_sql(
        "SELECT id FROM loyalty_wallets WHERE user_id=%s FOR UPDATE", (user,)
    ).scalar_one_or_none()
    now = conn.exec_driver_sql("SELECT clock_timestamp()").scalar_one()
    if conn.exec_driver_sql(
        """SELECT EXISTS(SELECT 1 FROM orders WHERE user_id=%s AND status IN ('PAID','ACTIVE'))""",
        (user,),
    ).scalar_one():
        raise ServiceError(
            409, "ACTIVE_ORDERS", "Zakończ aktywne zamówienia przed usunięciem konta."
        )
    unsettled = conn.exec_driver_sql(
        """WITH mine AS (SELECT id,status,expires_at FROM orders WHERE user_id=%s),
        changes AS (SELECT m.id,m.status,m.expires_at FROM order_modifications m JOIN mine o ON o.id=m.order_id),
        charges AS (SELECT p.id,p.status,p.provider_transaction_id,coalesce(o.status,m.status) AS parent_status
            FROM payments p LEFT JOIN mine o ON o.id=p.order_id LEFT JOIN changes m ON m.id=p.modification_id
            WHERE o.id IS NOT NULL OR m.id IS NOT NULL)
        SELECT EXISTS(SELECT 1 FROM mine WHERE status='PENDING_PAYMENT' AND expires_at>%s
            UNION ALL SELECT 1 FROM changes WHERE status='PENDING_PAYMENT' AND expires_at>%s
            UNION ALL SELECT 1 FROM charges WHERE status='REVIEW'
                OR (status='PENDING' AND (provider_transaction_id IS NOT NULL OR parent_status<>'PENDING_PAYMENT'))
                OR (status='VERIFIED' AND parent_status IN ('EXPIRED','PENDING_PAYMENT','FAILED'))
            UNION ALL SELECT 1 FROM payment_events e JOIN charges c ON c.id=e.payment_id WHERE e.processed_at IS NULL
            UNION ALL SELECT 1 FROM loyalty_reservations WHERE wallet_id=%s AND status='HELD' AND expires_at>%s)""",
        (user, now, now, wallet, now),
    ).scalar_one()
    if unsettled:
        raise ServiceError(
            409,
            "UNSETTLED_TRANSACTIONS",
            "Rozlicz oczekujące transakcje przed usunięciem konta.",
        )
    expire_holds(conn, wallet, user, now)


def remove_account(conn, user, form):
    # Blokada konta w reauthenticate jest utrzymywana do końca transakcji.
    reauthenticate(conn, user, form.current_password)
    require_settled(conn, user)
    conn.exec_driver_sql(
        """UPDATE users SET first_name='Usunięty',last_name='użytkownik',birth_date=DATE '1900-01-01',
        email=%s,password_hash='!',role='CUSTOMER',account_status='DELETED',email_verified=false,
        last_login_at=NULL,demo_terms_accepted_at=NULL,password_changed_at=NULL,email_changed_at=NULL,
        updated_at=clock_timestamp(),deleted_at=clock_timestamp() WHERE id=%s""",
        (f"{user}@deleted.invalid", user),
    )
    for table in (
        "refresh_tokens",
        "email_verification_tokens",
        "email_change_tokens",
        "password_reset_tokens",
        "idempotency_keys",
    ):
        conn.exec_driver_sql(f"DELETE FROM {table} WHERE user_id=%s", (user,))
    conn.exec_driver_sql(
        """DELETE FROM order_quotes q WHERE q.user_id=%s
        AND NOT EXISTS(SELECT 1 FROM orders o WHERE o.quote_id=q.id)""",
        (user,),
    )
    conn.exec_driver_sql(
        """DELETE FROM addresses a WHERE a.user_id=%s
        AND NOT EXISTS(SELECT 1 FROM order_quotes q WHERE q.address_id=a.id)""",
        (user,),
    )
    conn.exec_driver_sql(
        """UPDATE addresses SET label='Usunięty adres',city='—',postal_code='00-000',street=NULL,
        building='—',apartment=NULL,instructions=NULL,is_default=false,latitude=0,longitude=0,
        distance_km=0,archived_at=clock_timestamp(),updated_at=clock_timestamp() WHERE user_id=%s""",
        (user,),
    )
    conn.exec_driver_sql(
        """UPDATE order_days d SET address_snapshot=
        '{"label":"Usunięty adres","city":"—","postal_code":"00-000","building":"—"}'
        FROM orders o WHERE d.order_id=o.id AND o.user_id=%s""",
        (user,),
    )
    conn.exec_driver_sql(
        """UPDATE modification_days md SET previous_snapshot=md.previous_snapshot-'address',
        proposed_snapshot=md.proposed_snapshot-'address' FROM order_days d JOIN orders o ON o.id=d.order_id
        WHERE md.day_id=d.id AND o.user_id=%s""",
        (user,),
    )
    conn.exec_driver_sql(
        """UPDATE order_change_history h SET before_snapshot=h.before_snapshot-'address',
        after_snapshot=h.after_snapshot-'address' FROM order_days d JOIN orders o ON o.id=d.order_id
        WHERE h.day_id=d.id AND o.user_id=%s AND (h.before_snapshot ? 'address' OR h.after_snapshot ? 'address')""",
        (user,),
    )
    conn.exec_driver_sql(
        "UPDATE discount_tokens SET expires_at=least(expires_at,clock_timestamp()) WHERE user_id=%s",
        (user,),
    )
    conn.exec_driver_sql(
        """UPDATE notification_outbox SET encrypted_payload='',status=CASE WHEN status IN
        ('PENDING','PREPARING') THEN 'SKIPPED' ELSE status END WHERE user_id=%s""",
        (user,),
    )
    conn.exec_driver_sql(
        """UPDATE email_notifications n SET status='SKIPPED',error_code='ACCOUNT_DELETED'
        FROM notification_outbox o WHERE n.outbox_id=o.id AND o.user_id=%s
        AND o.status='SKIPPED' AND n.status='PREPARING'""",
        (user,),
    )
    conn.exec_driver_sql(
        """INSERT INTO audit_logs(id,actor_id,action,entity_type,entity_id,request_id,occurred_at)
        VALUES (%s,%s,'ACCOUNT_DELETED','user',%s,%s,clock_timestamp())""",
        (uuid4(), user, user, uuid4()),
    )
