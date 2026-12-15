from api_common import policy, quantity_tiers, rows
from delivery_dates import ordered_interval
from loyalty import wallet_summary
from order_history import ACTIVE_ORDER, DAY_SELECT, ORDER_SELECT, day_view, order_view
from renewals import OFFERS


def customer_dashboard(conn, user, window, max_days):
    orders = rows(
        conn,
        ORDER_SELECT + " AND " + ACTIVE_ORDER + " ORDER BY o.created_at DESC,o.id",
        user,
    )
    days = rows(
        conn,
        DAY_SELECT
        + " AND "
        + ACTIVE_ORDER
        + """
        AND d.status='SCHEDULED' AND d.delivery_date>=%s ORDER BY d.delivery_date,d.order_id,d.id""",
        user,
        window.today,
    )
    offers = rows(
        conn,
        OFFERS + " ORDER BY t.expires_at,t.id",
        user,
    )
    rules = policy(conn, window.today)
    wallet = wallet_summary(conn, user, window.today)
    wallet["available_value_grosz"] = (
        wallet["available_units"] * rules["point_unit_grosz"]
    )
    return {
        "quantity_discount_tiers": quantity_tiers(rules, max_days),
        "active_orders": [order_view(row) for row in orders],
        "next_deliveries": [day_view(row, window.earliest) for row in days],
        "wallet": wallet,
        "promotions": [dict(row) for row in offers],
    }


# Numer zakupu ustalamy w całej historii, zanim ograniczymy raport do okresu.
SALES = """
    WITH bounds AS (
        SELECT coalesce(%s::date::timestamp AT TIME ZONE 'Europe/Warsaw','-infinity') AS lo,
               coalesce((%s::date+1)::timestamp AT TIME ZONE 'Europe/Warsaw','infinity') AS hi
    ), numbered AS (
        SELECT o.user_id,o.initial_variant_id,o.paid_at,o.renewal_token_id,
               q.choices->>'renewal_from_link' AS renewal_from_link,
               row_number() OVER (PARTITION BY o.user_id ORDER BY o.paid_at,o.id) AS purchase_no
        FROM orders o LEFT JOIN order_quotes q ON q.id=o.quote_id
        CROSS JOIN bounds b WHERE o.paid_at<b.hi
    ), purchases AS (
        SELECT n.* FROM numbered n CROSS JOIN bounds b WHERE n.paid_at>=b.lo
    ), diet_counts AS (
        SELECT d.id AS diet_id,d.name,count(*) AS orders FROM purchases p
        JOIN diet_variants v ON v.id=p.initial_variant_id JOIN diets d ON d.id=v.diet_id
        GROUP BY d.id,d.name
    ), receipts AS (
        SELECT coalesce(sum(amount_grosz),0)::bigint AS verified_payments_grosz,
               coalesce(sum(amount_grosz) FILTER (WHERE provider='P24_SANDBOX'),0)::bigint AS sandbox_grosz,
               coalesce(sum(amount_grosz) FILTER (WHERE provider='DEMO'),0)::bigint AS demo_grosz,
               coalesce(sum(amount_grosz) FILTER (WHERE provider='P24_SANDBOX' AND modification_id IS NOT NULL),0)::bigint AS surcharge_grosz
        FROM payments CROSS JOIN bounds b WHERE status='VERIFIED'
            AND (verified_at IS NULL AND b.lo='-infinity' AND b.hi='infinity'
                 OR verified_at>=b.lo AND verified_at<b.hi)
    ), points AS (
        SELECT coalesce(-sum(delta_units),0)::bigint AS spent_point_units
        FROM loyalty_transactions CROSS JOIN bounds b
        WHERE kind='SPEND' AND occurred_at>=b.lo AND occurred_at<b.hi
    ), sales AS (
        SELECT count(*) AS paid_orders,count(*) FILTER (WHERE purchase_no>1) AS repeat_orders,
               count(DISTINCT user_id) FILTER (WHERE purchase_no>1) AS returning_customers,
               count(*) FILTER (WHERE renewal_from_link='true') AS link_renewals,
               count(renewal_token_id) AS discounted_renewals
        FROM purchases
    )
    SELECT sales.*,receipts.*,points.*,
           coalesce((SELECT jsonb_agg(to_jsonb(d) ORDER BY orders DESC,name,diet_id)
                     FROM diet_counts d),'[]'::jsonb) AS popular_diets
    FROM sales CROSS JOIN receipts CROSS JOIN points
"""


def admin_statistics(conn, start, end):
    ordered_interval(start, end)
    return {"from": start, "to": end, **rows(conn, SALES, start, end)[0]}


def admin_dashboard(conn):
    # Jeden odczyt PostgreSQL zapewnia wspólną datę i obraz danych dla wszystkich kart.
    return dict(
        rows(
            conn,
            f"""
        WITH report AS ({SALES}), clock AS (
            SELECT (now() AT TIME ZONE 'Europe/Warsaw')::date AS business_date
        ), accounts AS (
            SELECT count(*) AS registered_users,count(*) FILTER (WHERE email_verified) AS verified_users,
                   count(*) FILTER (WHERE role='CUSTOMER') AS customers
            FROM users WHERE deleted_at IS NULL AND account_status<>'DELETED'
        ), active AS (
            SELECT o.id,o.user_id FROM orders o WHERE {ACTIVE_ORDER}
        ), clients AS (
            SELECT count(*) AS active_orders,count(DISTINCT a.user_id) FILTER (
                WHERE u.role='CUSTOMER' AND u.deleted_at IS NULL AND u.account_status<>'DELETED'
            ) AS active_customers FROM active a JOIN users u ON u.id=a.user_id
        ), deliveries AS (
            SELECT count(*) FILTER (WHERE d.status='SCHEDULED' AND {ACTIVE_ORDER} AND d.delivery_date>=business_date) AS scheduled_deliveries,
                   count(*) FILTER (WHERE d.status='SCHEDULED' AND {ACTIVE_ORDER} AND d.delivery_date>business_date) AS future_deliveries,
                   count(*) FILTER (WHERE d.status IN ('SCHEDULED','COMPLETED') AND o.paid_at IS NOT NULL AND d.delivery_date=business_date) AS deliveries_today,
                   count(*) FILTER (WHERE d.status IN ('SCHEDULED','COMPLETED') AND o.paid_at IS NOT NULL AND d.delivery_date=business_date+1) AS deliveries_tomorrow,
                   count(*) FILTER (WHERE d.status='CANCELLED' AND o.paid_at IS NOT NULL) AS cancelled_deliveries
            FROM order_days d JOIN orders o ON o.id=d.order_id CROSS JOIN clock
        )
        SELECT * FROM clock CROSS JOIN accounts CROSS JOIN clients CROSS JOIN deliveries CROSS JOIN report
        """,
            None,
            None,
        )[0]
    )
