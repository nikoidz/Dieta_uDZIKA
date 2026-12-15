"""Statystyki zakupów używane w historii klienta i panelu administratora."""

from api_common import rows


def purchase_statistics(conn, users):
    # Każda agregacja ma własną jednostkę zliczania: zakup, dzień albo wpłatę.
    records = rows(
        conn,
        """
        WITH paid AS (
            SELECT o.id,o.user_id,o.initial_days_count,o.initial_variant_id,o.renewal_token_id,
                   q.choices,o.paid_at
            FROM orders o JOIN order_quotes q ON q.id=o.quote_id
            WHERE o.user_id=ANY(%s) AND o.paid_at IS NOT NULL
        ), purchases AS (
            SELECT user_id,count(*) AS paid_orders,sum(initial_days_count) AS ordered_days,
                   count(renewal_token_id) AS discounted_renewals,
                   count(*) FILTER (WHERE choices->>'renewal_from_link'='true') AS link_renewals,
                   count(*) FILTER (WHERE NOT (choices ? 'renewal_from_link')
                        AND (renewal_token_id IS NOT NULL OR choices->>'promotion_id' IS NOT NULL))
                       AS unknown_source_renewals
            FROM paid GROUP BY user_id
        ), deliveries AS (
            SELECT p.user_id,count(*) FILTER (WHERE d.status='SCHEDULED') AS scheduled_days,
                   count(*) FILTER (WHERE d.status='COMPLETED') AS completed_days,
                   count(*) FILTER (WHERE d.status='CANCELLED') AS cancelled_days
            FROM paid p JOIN order_days d ON d.order_id=p.id GROUP BY p.user_id
        ), receipts AS (
            SELECT o.user_id,
                   sum(p.amount_grosz) FILTER (WHERE p.provider='P24_SANDBOX') AS spent_grosz,
                   sum(p.amount_grosz) FILTER (WHERE p.provider='DEMO') AS demo_grosz
            FROM payments p LEFT JOIN order_modifications m ON m.id=p.modification_id
            JOIN paid o ON o.id=coalesce(p.order_id,m.order_id)
            WHERE p.status='VERIFIED' GROUP BY o.user_id
        ), diet_counts AS (
            SELECT p.user_id,d.id AS diet_id,d.name,count(*) AS orders_count,max(p.paid_at) AS latest
            FROM paid p JOIN diet_variants v ON v.id=p.initial_variant_id JOIN diets d ON d.id=v.diet_id
            GROUP BY p.user_id,d.id,d.name
        ), favorite AS (
            SELECT DISTINCT ON (user_id) user_id,name FROM diet_counts
            ORDER BY user_id,orders_count DESC,latest DESC,diet_id
        )
        SELECT u.id,coalesce(p.paid_orders,0) AS paid_orders,
               greatest(coalesce(p.paid_orders,0)-1,0) AS repeat_orders,
               coalesce(p.ordered_days,0) AS ordered_days,coalesce(p.discounted_renewals,0) AS discounted_renewals,
               coalesce(p.link_renewals,0) AS link_renewals,
               coalesce(p.unknown_source_renewals,0) AS unknown_source_renewals,
               coalesce(d.scheduled_days,0) AS scheduled_days,coalesce(d.completed_days,0) AS completed_days,
               coalesce(d.cancelled_days,0) AS cancelled_days,coalesce(r.spent_grosz,0)::bigint AS spent_grosz,
               coalesce(r.demo_grosz,0)::bigint AS demo_grosz,f.name AS favorite_diet
        FROM users u LEFT JOIN purchases p ON p.user_id=u.id LEFT JOIN deliveries d ON d.user_id=u.id
        LEFT JOIN receipts r ON r.user_id=u.id LEFT JOIN favorite f ON f.user_id=u.id
        WHERE u.id=ANY(%s)""",
        users,
        users,
    )
    return {
        r["id"]: {k: v for k, v in r.items() if k != "id" and v is not None}
        for r in records
    }


def own_statistics(conn, user):
    totals = purchase_statistics(conn, [user])[user]
    return {
        key: totals[key]
        for key in (
            "paid_orders",
            "repeat_orders",
            "scheduled_days",
            "completed_days",
            "spent_grosz",
        )
    }
