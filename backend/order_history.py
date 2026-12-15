from datetime import date, datetime, timedelta

from api_common import WARSAW, cursor_position, missing, page, rows
from catalog import ALLERGENS, SLOTS
from delivery_dates import ordered_interval
from demo_archive import old_address, old_history_day, old_ingredient
from renewals import OFFERS

ORDER_READ = """SELECT o.id,o.user_id,o.order_number,o.initial_variant_id,o.initial_days_count,o.base_grosz,
    o.discount_percent,o.discount_grosz,o.points_used_units,o.payment_grosz,o.created_at,o.paid_at,
    CASE WHEN o.status='PENDING_PAYMENT' AND o.expires_at<=now() THEN 'EXPIRED' ELSE o.status END AS status,
    q.price_snapshot->>'quantity_percent' AS quantity_percent,
    q.price_snapshot->>'renewal_percent' AS renewal_percent,
    q.price_snapshot->>'applied_discount' AS applied_discount,
    v.diet_id,cat.is_active AS available_in_catalog,
    coalesce(q.price_snapshot->>'diet_name',original.name,cat.name) AS diet_name,
    coalesce((q.price_snapshot->>'kcal')::integer,
             (q.price_snapshot->'menus'->(q.choices->'delivery_menus'->>0)->>'kcal')::integer,
             original.kcal,v.kcal) AS initial_kcal,
    (SELECT p.id FROM payments p WHERE p.order_id=o.id
     ORDER BY (p.status='VERIFIED') DESC,p.created_at DESC,p.id DESC LIMIT 1) AS payment_id
    FROM orders o JOIN order_quotes q ON q.id=o.quote_id
    JOIN diet_variants v ON v.id=o.initial_variant_id JOIN diets cat ON cat.id=v.diet_id
    LEFT JOIN LATERAL (
        SELECT coalesce(first_change.snapshot->'day'->>'diet_name',first_change.snapshot->>'diet',
               d.diet_name_snapshot) AS name,
               (first_change.snapshot->'day'->>'kcal')::integer AS kcal
        FROM order_days d LEFT JOIN LATERAL (SELECT h.before_snapshot AS snapshot FROM order_change_history h
            WHERE h.day_id=d.id ORDER BY h.occurred_at,h.id LIMIT 1) first_change ON true
        WHERE d.order_id=o.id AND q.price_snapshot->>'diet_name' IS NULL ORDER BY d.delivery_date,d.id LIMIT 1
    ) original ON true"""
ORDER_SELECT = ORDER_READ + " WHERE o.user_id=%s"


def order_view(row):
    percent = row["discount_percent"]
    return {
        "id": row["id"],
        "number": row["order_number"],
        "status": row["status"],
        "initial_variant_id": row["initial_variant_id"],
        "diet_id": row["diet_id"],
        "diet_name": row["diet_name"],
        "initial_kcal": row["initial_kcal"],
        "available_in_catalog": row["available_in_catalog"],
        "day_count": row["initial_days_count"],
        "created_at": row["created_at"],
        **{k: row[k] for k in ("paid_at", "payment_id") if row[k] is not None},
        "price": {
            "base_grosz": row["base_grosz"],
            "quantity_percent": int(row["quantity_percent"] or percent),
            "renewal_percent": int(row["renewal_percent"] or 0),
            "applied_percent": percent,
            "applied_discount": row["applied_discount"]
            or ("QUANTITY" if percent else "NONE"),
            "discount_grosz": row["discount_grosz"],
            "net_grosz": row["base_grosz"] - row["discount_grosz"],
            "points_used_units": row["points_used_units"],
            "payable_grosz": row["payment_grosz"],
        },
    }


def order_list(conn, user, active, limit, cursor, pending_only=False):
    query = ORDER_SELECT
    args = [user]
    scope = f"orders/{user}/{'active' if active else 'all'}"
    if active:
        query += " AND " + ACTIVE_ORDER
    elif pending_only:
        scope = f"orders/{user}/pending"
        query += " AND o.status='PENDING_PAYMENT' AND o.expires_at>now()"
    if cursor:
        query += " AND (o.created_at,o.id)<(%s,%s)"
        args.extend(cursor_position(cursor, scope, datetime))
    result = rows(
        conn, query + " ORDER BY o.created_at DESC,o.id DESC LIMIT %s", *args, limit + 1
    )
    return page([order_view(r) for r in result], limit, scope, "created_at")


def order_details(conn, user, order_id):
    result = rows(conn, ORDER_SELECT + " AND o.id=%s", user, order_id)
    if not result:
        raise missing()
    order = order_view(result[0])
    offers = rows(conn, OFFERS + " AND t.source_order_id=%s", user, order_id)
    if offers:
        order["renewal_offer"] = dict(offers[0])
    summary = rows(
        conn,
        """SELECT count(*) FILTER (WHERE status='COMPLETED') AS completed_days,
        count(*) FILTER (WHERE status='CANCELLED') AS cancelled_days FROM order_days WHERE order_id=%s""",
        order_id,
    )[0]
    credited = conn.exec_driver_sql(
        """SELECT coalesce(sum(delta_units),0) FROM loyalty_transactions
        WHERE order_id=%s AND kind IN ('GRANT','RESTORE')""",
        (order_id,),
    ).scalar_one()
    cash = conn.exec_driver_sql(
        """SELECT coalesce(sum(p.amount_grosz),0) FROM payments p
        LEFT JOIN order_modifications m ON m.id=p.modification_id
        WHERE coalesce(p.order_id,m.order_id)=%s AND p.status='VERIFIED' AND p.provider='P24_SANDBOX'""",
        (order_id,),
    ).scalar_one()
    latest = rows(
        conn,
        """SELECT p.provider,CASE WHEN p.status='PENDING' AND o.expires_at<=now() THEN 'EXPIRED'
        ELSE p.status END AS status FROM payments p JOIN orders o ON o.id=p.order_id WHERE p.id=%s""",
        order.get("payment_id"),
    )
    order["history_summary"] = {
        **summary,
        "credited_point_units": int(credited),
        "p24_paid_grosz": int(cash),
    }
    if latest:
        order["history_summary"].update(
            payment_status=latest[0]["status"], payment_provider=latest[0]["provider"]
        )
    return order


ACTIVE_ORDER = "o.status IN ('PAID','ACTIVE')"

# Zakończenie dnia zwiększa wersję bez zmiany diety ani zapisanych porcji.
HISTORY_VERSION = "h.after_snapshot->'day'->>'version'"
MATCH_DAY_VERSION = f"""({HISTORY_VERSION}=d.version::text OR
    (d.status='COMPLETED' AND {HISTORY_VERSION}=(d.version-1)::text))"""
LATEST_DAY_VERSION = f"ORDER BY ({HISTORY_VERSION}=d.version::text) DESC,h.occurred_at DESC,h.id DESC LIMIT 1"

DAY_READ = f"""SELECT d.*,o.user_id AS customer_id,o.order_number,o.created_at AS order_created_at,
    o.status AS order_status,o.paid_at,
    coalesce((last_change.day->>'diet_id')::uuid,(archive.menu->>'diet_id')::uuid,v.diet_id) AS diet_id,
    coalesce((last_change.day->>'kcal')::integer,(archive.menu->>'kcal')::integer,v.kcal) AS kcal,
    (SELECT m.id FROM modification_days md JOIN order_modifications m ON m.id=md.modification_id
        WHERE md.day_id=d.id AND m.order_id=o.id AND m.status='PENDING_PAYMENT' AND m.expires_at>now()
        ORDER BY m.created_at,m.id LIMIT 1) AS pending_change_id
    FROM order_days d JOIN orders o ON o.id=d.order_id JOIN order_quotes q ON q.id=o.quote_id
    JOIN diet_variants v ON v.id=d.variant_id
    LEFT JOIN LATERAL (SELECT h.after_snapshot->'day' AS day FROM order_change_history h
        WHERE h.day_id=d.id AND {MATCH_DAY_VERSION} {LATEST_DAY_VERSION}) last_change ON true
    CROSS JOIN LATERAL (SELECT q.price_snapshot->'menus'->(d.daily_menu_id::text) AS menu) archive"""

DAY_SELECT = DAY_READ + " WHERE o.user_id=%s"


def day_view(row, earliest):
    status = row["status"]
    if status == "SCHEDULED" and row["delivery_date"] < earliest:
        status = "LOCKED"
    editable = (
        status == "SCHEDULED"
        and row["order_status"] == "ACTIVE"
        and row["pending_change_id"] is None
    )
    return {
        "id": row["id"],
        "order_id": row["order_id"],
        "date": row["delivery_date"],
        "diet_id": row["diet_id"],
        "diet_name": row["diet_name_snapshot"],
        "kcal": row["kcal"],
        "status": status,
        "version": row["version"],
        "paid_value_grosz": row["settled_value_grosz"] if row["paid_at"] else 0,
        "can_modify": editable,
        "can_cancel": editable,
    }


def delivery_list(conn, user, order_id, start, end, limit, cursor, earliest):
    if not rows(
        conn, "SELECT id FROM orders WHERE id=%s AND user_id=%s", order_id, user
    ):
        raise missing()
    if start and end:
        ordered_interval(start, end)
    scope = f"order-days/{user}/{order_id}/{start}/{end}"
    args = [user, order_id]
    query = DAY_SELECT + " AND o.id=%s"
    if start:
        query += " AND d.delivery_date>=%s"
        args.append(start)
    if end:
        query += " AND d.delivery_date<=%s"
        args.append(end)
    if cursor:
        query += " AND (d.delivery_date,d.id)>(%s,%s)"
        args.extend(cursor_position(cursor, scope, date))
    result = rows(
        conn, query + " ORDER BY d.delivery_date,d.id LIMIT %s", *args, limit + 1
    )
    return page([day_view(r, earliest) for r in result], limit, scope, "date")


def nutrition(snapshot):
    # Legacy demo records store protein, fat and carbs without the unit suffix.
    return {
        k: snapshot[k] if k in snapshot else snapshot[k.removesuffix("_g")]
        for k in ("kcal", "protein_g", "fat_g", "carbs_g")
    }


def meal_view(row, image_url):
    stored = row["ingredients_snapshot"]
    allergens = row["allergens_snapshot"]
    ingredients = [
        i if "ingredient_id" in i else old_ingredient(i, allergens) for i in stored
    ]
    description = row["description"] or (
        "Skład porcji: " + ", ".join(i["name"] for i in ingredients) + "."
    )
    meal = {
        "meal_id": row["meal_id"],
        "name": row["name"],
        "category": row["slot"],
        "description": description,
        "image_url": image_url(row["image_reference"]),
        "weight_g": float(row["weight_g"]),
        "nutrition": nutrition(row["nutrition_snapshot"]),
        "ingredients": ingredients,
        "allergens": [ALLERGENS.get(a, a) for a in allergens],
    }
    return {
        "id": row["id"],
        "meal": meal,
        "included": row["included"],
        "value_grosz": row["allocated_grosz"],
    }


def history_by_day(conn, days, order_id, image_url):
    by_id = {day["id"]: day for day in days}
    history = {ident: [] for ident in by_id}
    changes = rows(
        conn,
        """SELECT h.*,coalesce(md.proposed_snapshot->'input'->>'kind',m.kind) AS kind,md.expected_version FROM order_change_history h
        JOIN order_modifications m ON m.id=h.modification_id AND m.order_id=%s
        JOIN modification_days md ON md.modification_id=m.id AND md.day_id=h.day_id
        WHERE h.day_id=ANY(%s) ORDER BY h.day_id,h.occurred_at,md.expected_version,h.id""",
        order_id,
        list(by_id),
    )
    for h in changes:
        day = by_id[h["day_id"]]
        event = {
            "id": h["id"],
            "kind": "CANCEL_DAY" if h["kind"] == "CANCEL_DAYS" else h["kind"],
            "at": h["occurred_at"],
            "refund_units": h["refund_units"],
            "surcharge_grosz": h["surcharge_grosz"],
        }
        for side, offset, meals_key in (
            ("before", 0, "previous_meals"),
            ("after", 1, "updated_meals"),
        ):
            snapshot = h[side + "_snapshot"]
            if "day" in snapshot:
                event[side] = snapshot["day"]
                if event["kind"] == "CHANGE_ADDRESS" and "address" in snapshot:
                    event[side + "_address"] = snapshot["address"]
                if "meals" in snapshot:
                    event[meals_key] = snapshot["meals"]
                    for portion in event[meals_key]:
                        meal = portion["meal"]
                        meal["image_url"] = image_url(meal["image_url"])
            else:
                historical_cutoff = h["occurred_at"].astimezone(
                    WARSAW
                ).date() + timedelta(days=4)
                event[side] = old_history_day(
                    snapshot, day, h["expected_version"] + offset, historical_cutoff
                )
        history[h["day_id"]].append(event)
    return history


def included_nutrition(meals):
    return {
        k: round(sum(m["meal"]["nutrition"][k] for m in meals if m["included"]), 2)
        for k in ("kcal", "protein_g", "fat_g", "carbs_g")
    }


def delivery_details(
    conn, user, order_id, day_id, earliest, image_url, *, include_history=True
):
    result = rows(conn, DAY_SELECT + " AND o.id=%s AND d.id=%s", user, order_id, day_id)
    if not result:
        raise missing()
    return delivery_snapshots(
        conn, result, order_id, earliest, image_url, include_history
    )[0]


def delivery_address(row):
    address = row["address_snapshot"]
    return address if "postal_code" in address else old_address(address)


def delivery_snapshots(
    conn, records, order_id, earliest, image_url, include_history=True
):
    if not records:
        return []
    days = [day_view(row, earliest) for row in records]
    meals_by_day = {day["id"]: [] for day in days}
    portions = rows(
        conn,
        f"""SELECT m.*,coalesce(changed_portion.description,recipe.item->>'description') AS description FROM order_day_meals m
        JOIN order_days d ON d.id=m.day_id JOIN orders o ON o.id=d.order_id JOIN order_quotes q ON q.id=o.quote_id
        LEFT JOIN LATERAL (SELECT p->'meal'->>'description' AS description
            FROM order_change_history h CROSS JOIN LATERAL jsonb_array_elements(h.after_snapshot->'meals') p
            WHERE h.day_id=d.id AND {MATCH_DAY_VERSION} AND p->>'id'=m.id::text
            {LATEST_DAY_VERSION}) changed_portion ON true
        LEFT JOIN LATERAL (SELECT item FROM jsonb_array_elements(
            q.price_snapshot->'menus'->(d.daily_menu_id::text)->'meals') AS item
            WHERE item->>'meal_id'=m.meal_id::text AND item->>'category'=m.slot) recipe ON true
        WHERE d.id=ANY(%s) ORDER BY d.id,array_position(%s,m.slot)""",
        list(meals_by_day),
        list(SLOTS),
    )
    for portion in portions:
        meals_by_day[portion["day_id"]].append(meal_view(portion, image_url))
    histories = (
        history_by_day(conn, days, order_id, image_url) if include_history else {}
    )
    result = []
    for row, day in zip(records, days, strict=True):
        meals = meals_by_day[day["id"]]
        result.append(
            {
                "day": day,
                "address": delivery_address(row),
                "actual": included_nutrition(meals),
                "meals": meals,
                "change_history": histories.get(day["id"], []),
                **(
                    {"pending_change_id": row["pending_change_id"]}
                    if row["pending_change_id"]
                    else {}
                ),
            }
        )
    return result
