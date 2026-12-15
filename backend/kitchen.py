"""Zapotrzebowanie kuchni z zapisanych porcji opłaconych dostaw."""

import csv
from datetime import date
from decimal import ROUND_CEILING, Decimal
from io import StringIO
from uuid import UUID

from api_common import ServiceError, decode_cursor, encode_cursor, rows
from delivery_dates import ordered_interval

CATEGORIES = {
    "grain": "Produkty zbożowe",
    "egg": "Jaja",
    "dairy": "Nabiał",
    "game": "Dziczyzna",
    "poultry": "Drób",
    "red_meat": "Mięso czerwone",
    "fish": "Ryby",
    "shellfish": "Owoce morza",
    "legume": "Rośliny strączkowe",
    "plant_fat": "Tłuszcze roślinne",
    "seed": "Nasiona",
    "nut": "Orzechy",
    "fruit": "Owoce",
    "vegetable": "Warzywa",
    "fungus": "Grzyby",
    "herb": "Zioła",
    "spice": "Przyprawy",
}

# Liczniki diet i posiłków powstają przed rozwinięciem listy składników.
REPORT = """
    WITH days AS (
        SELECT d.id,v.diet_id,t.name FROM order_days d JOIN orders o ON o.id=d.order_id
        JOIN diet_variants v ON v.id=d.variant_id JOIN diets t ON t.id=v.diet_id
        WHERE o.paid_at IS NOT NULL AND d.status IN ('SCHEDULED','COMPLETED')
          AND d.delivery_date BETWEEN %s AND %s
    ), portions AS (
        SELECT m.id,m.day_id,m.ingredients_snapshot,d.diet_id FROM days d
        JOIN order_day_meals m ON m.day_id=d.id AND m.included
    ), breakdown AS (
        SELECT d.diet_id,d.name,count(DISTINCT d.id) AS deliveries,count(p.id) AS meals
        FROM days d LEFT JOIN portions p ON p.day_id=d.id GROUP BY d.diet_id,d.name
    ), totals AS (
        SELECT coalesce(i->>'ingredient_id',i->>'id')::uuid AS ingredient_id,
               min(i->>'name') AS archived_name,sum((i->>'grams')::numeric) AS grams
        FROM portions p CROSS JOIN LATERAL jsonb_array_elements(p.ingredients_snapshot) i
        WHERE (%s::uuid IS NULL OR p.diet_id=%s) GROUP BY 1
    ), ingredients_used AS (
        SELECT t.ingredient_id,coalesce(i.name,t.archived_name) AS name,
               i.classifications->>'class' AS class,t.grams::text AS grams,
               i.classifications->>'grams_per_piece' AS grams_per_piece
        FROM totals t LEFT JOIN ingredients i ON i.id=t.ingredient_id
    )
    SELECT coalesce((SELECT jsonb_agg(b ORDER BY b.name,b.diet_id) FROM breakdown b),'[]') AS diets,
           coalesce((SELECT jsonb_agg(i) FROM ingredients_used i),'[]') AS ingredients
"""


def report(conn, start, end, diet_id, category):
    ordered_interval(start, end)
    data = rows(conn, REPORT, start, end, diet_id, diet_id)[0]
    selected = [
        d for d in data["diets"] if diet_id is None or d["diet_id"] == str(diet_id)
    ]
    categories = set()
    items = []
    for line in data["ingredients"]:
        group = CATEGORIES.get(line["class"], "Pozostałe")
        categories.add(group)
        if category and group != category:
            continue
        grams = Decimal(line["grams"])
        item = {
            "ingredient_id": line["ingredient_id"],
            "name": line["name"],
            "category": group,
            "grams": grams,
        }
        if line["grams_per_piece"]:
            factor = Decimal(line["grams_per_piece"])
            item.update(
                quantity=(grams / factor).to_integral_value(rounding=ROUND_CEILING),
                unit="szt.",
                grams_per_piece=factor,
            )
        elif grams >= 1000:
            item.update(quantity=grams / 1000, unit="kg")
        else:
            item.update(quantity=grams, unit="g")
        items.append(item)
    items.sort(key=sort_key)
    return {
        "items": items,
        "categories": sorted(categories),
        "diets": data["diets"],
        "deliveries": sum(d["deliveries"] for d in selected),
        "meals": sum(d["meals"] for d in selected),
    }


def sort_key(item):
    return item["category"] + "\0" + item["name"], item["ingredient_id"]


def demand_page(conn, actor, start, end, diet_id, category, limit, cursor):
    scope = f"kitchen/{actor}/{start}/{end}/{diet_id}/{category or ''}"
    position = decode_cursor(cursor, scope) if cursor else None
    data = report(conn, start, end, diet_id, category)
    items = data["items"]
    if position:
        key, ident = position
        items = [i for i in items if sort_key(i) > (key, str(ident))]
    data["items"] = items[:limit]
    data["next_cursor"] = (
        encode_cursor(scope, *sort_key(items[limit - 1]))
        if len(items) > limit
        else None
    )
    return data


def csv_text(value):
    # Arkusze kalkulacyjne mogą interpretować nazwy katalogowe jako formuły.
    return (
        "'" + value
        if value.lstrip().startswith(("=", "+", "-", "@"))
        or value.startswith(("\r", "\t", "\n"))
        else value
    )


def export_csv(conn, start, end, diet_id, category):
    data = report(conn, start, end, diet_id, category)
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(
        [
            "ingredient_id",
            "name",
            "grams",
            "category",
            "quantity",
            "unit",
            "grams_per_piece",
            "from",
            "to",
            "diet_id",
        ]
    )
    for item in data["items"]:
        writer.writerow(
            [
                item["ingredient_id"],
                csv_text(item["name"]),
                format(item["grams"], "f"),
                item["category"],
                format(item["quantity"], "f"),
                item["unit"],
                item.get("grams_per_piece", ""),
                start,
                end,
                diet_id or "",
            ]
        )
    return output.getvalue()


def production_page(conn, actor, start, end, limit, cursor):
    ordered_interval(start, end)
    scope = f"production/{actor}/{start}/{end}"
    query = """
        SELECT d.delivery_date AS date,v.diet_id,min(d.diet_name_snapshot) AS diet_name,
               v.kcal,m.meal_id,min(m.name) AS meal_name,count(*) AS portions,sum(m.weight_g) AS grams
        FROM order_days d JOIN orders o ON o.id=d.order_id
        JOIN diet_variants v ON v.id=d.variant_id
        JOIN order_day_meals m ON m.day_id=d.id AND m.included
        WHERE o.paid_at IS NOT NULL AND d.status='SCHEDULED'
              AND d.delivery_date BETWEEN %s AND %s"""
    args = [start, end]
    if cursor:
        packed, meal_id = decode_cursor(cursor, scope)
        try:
            day, diet, kcal = packed.split("/")
            position = (date.fromisoformat(day), UUID(diet), int(kcal), meal_id)
            if not 1000 <= position[2] <= 2500:
                raise ValueError
        except ValueError as exc:
            raise ServiceError(
                422, "INVALID_CURSOR", "Niepoprawna pozycja w raporcie produkcyjnym."
            ) from exc
        query += " AND (d.delivery_date,v.diet_id,v.kcal,m.meal_id)>(%s,%s,%s,%s)"
        args.extend(position)
    keys = "d.delivery_date,v.diet_id,v.kcal,m.meal_id"
    found = rows(
        conn, query + f" GROUP BY {keys} ORDER BY {keys} LIMIT %s", *args, limit + 1
    )
    next_cursor = None
    if len(found) > limit:
        last = found[limit - 1]
        packed = f"{last['date'].isoformat()}/{last['diet_id']}/{last['kcal']}"
        next_cursor = encode_cursor(scope, packed, last["meal_id"])
    return {"items": [dict(row) for row in found[:limit]], "next_cursor": next_cursor}
