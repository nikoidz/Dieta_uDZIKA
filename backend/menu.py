from decimal import Decimal

from api_common import ServiceError, missing, policy, rows
from catalog import SLOTS

NUTRIENTS = {
    "kcal": "kcal_100g",
    "protein_g": "protein_100g",
    "fat_g": "fat_100g",
    "carbs_g": "carbs_100g",
}


def invalid_menu():
    return ServiceError(
        503, "MENU_UNAVAILABLE", "Jadłospis dla wybranego wariantu jest niedostępny."
    )


def select_menu(conn, diet_id, date):
    result = menus_for_dates(conn, diet_id, [date])
    if not result:
        raise missing()
    return result[0]


def menus_for_dates(conn, diet_id, dates):
    return rows(
        conn,
        """SELECT d.delivery_date, m.id, m.cycle_day, m.cycle_id
        FROM unnest(%s::date[]) AS d(delivery_date)
        JOIN menu_cycles c ON d.delivery_date BETWEEN c.effective_from AND coalesce(c.effective_until,'infinity')
        JOIN daily_menus m ON m.cycle_id=c.id AND m.diet_id=%s
        AND m.cycle_day=1+mod(mod(d.delivery_date-c.reference_date,28)+28,28)
        ORDER BY d.delivery_date""",
        dates,
        diet_id,
    )


def portion_weights(ingredients, target):
    # Find the common multiplier after clamping each adjustable ingredient to its own bounds.
    def weights(multiplier):
        values = []
        for i in ingredients:
            value = i["grams"]
            if i["scalable"]:
                value = max(Decimal("0.01"), i["min_grams"] or 0, value * multiplier)
                if i["max_grams"] is not None:
                    value = min(value, i["max_grams"])
            values.append(value)
        return values

    def energy(values):
        return sum(
            g * i["kcal_100g"] / 100 for g, i in zip(values, ingredients, strict=True)
        )

    if not ingredients or energy(weights(1)) <= 0:
        raise invalid_menu()
    if all(
        i["scalable"] and i["min_grams"] is None and i["max_grams"] is None
        for i in ingredients
    ):
        high = target / energy(weights(1))
    else:
        # At this upper bound each adjustable source either provides the whole target
        # or reaches its cap. Bisection keeps the remaining ingredients proportional.
        low = Decimal(0)
        high = max(
            (
                target * 100 / (i["grams"] * i["kcal_100g"])
                for i in ingredients
                if i["scalable"] and i["kcal_100g"] > 0
            ),
            default=Decimal(1),
        )
        for _ in range(48):
            mid = (low + high) / 2
            if energy(weights(mid)) < target:
                low = mid
            else:
                high = mid
    values = [g.quantize(Decimal("0.01")) for g in weights(high)]
    if abs(energy(values) - target) > target * Decimal("0.02"):
        raise invalid_menu()
    return values


def build_menu(conn, diet, date, kcal, image_url):
    if not rows(
        conn,
        "SELECT 1 FROM diet_variants WHERE diet_id=%s AND kcal=%s",
        diet["id"],
        kcal,
    ):
        raise missing()
    menu = select_menu(conn, diet["id"], date)
    return render_menu(conn, diet, menu, kcal, image_url, policy(conn)["slot_percent"])


def menu_entries(conn, diet_id, menu_id):
    return rows(
        conn,
        """SELECT s.slot,m.id AS meal_id,m.name AS meal_name,m.description,m.image_reference,
        i.id AS ingredient_id,i.name,i.classifications,i.kcal_100g,i.protein_100g,i.fat_100g,i.carbs_100g,
        mi.grams,mi.scalable,mi.min_grams,mi.max_grams,
        ARRAY(SELECT a.name FROM ingredient_allergens ia JOIN allergens a ON a.id=ia.allergen_id
              WHERE ia.ingredient_id=i.id ORDER BY a.name) AS allergens
        FROM daily_menu_meals s JOIN meals m ON m.id=s.meal_id AND m.is_active AND m.category=s.slot
        JOIN meal_diets md ON md.meal_id=m.id AND md.diet_id=%s
        JOIN meal_ingredients mi ON mi.meal_id=m.id JOIN ingredients i ON i.id=mi.ingredient_id
        WHERE s.daily_menu_id=%s ORDER BY s.slot,i.name,i.id""",
        diet_id,
        menu_id,
    )


def portioned_menu(entries, diet, kcal, image_url, percentages):
    rules = diet["dietary_rules"]
    if len(percentages) != len(SLOTS) or sum(percentages) != 100:
        raise invalid_menu()
    meals = []
    totals = dict.fromkeys(NUTRIENTS, Decimal(0))
    for slot, percent in zip(SLOTS, percentages, strict=True):
        items = [i for i in entries if i["slot"] == slot]
        if not items or any(
            i["classifications"]["class"] in rules.get("excluded", []) for i in items
        ):
            raise invalid_menu()
        weights = portion_weights(items, Decimal(kcal) * percent / 100)
        nutrition = {
            name: round(
                sum(g * i[col] / 100 for g, i in zip(weights, items, strict=True)), 2
            )
            for name, col in NUTRIENTS.items()
        }
        for name in totals:
            totals[name] += nutrition[name]
        item = items[0]
        meals.append(
            {
                "meal_id": item["meal_id"],
                "category": slot,
                "name": item["meal_name"],
                "description": item["description"],
                "image_url": image_url(item["image_reference"]),
                "weight_g": float(sum(weights)),
                "nutrition": {k: float(v) for k, v in nutrition.items()},
                "ingredients": [
                    {
                        "ingredient_id": i["ingredient_id"],
                        "name": i["name"],
                        "grams": float(g),
                        "allergens": i["allergens"],
                    }
                    for g, i in zip(weights, items, strict=True)
                ],
                "allergens": sorted({a for i in items for a in i["allergens"]}),
            }
        )
    if (
        abs(totals["kcal"] - kcal) > Decimal("0.02") * kcal
        or totals["protein_g"] * 400
        < totals["kcal"] * rules.get("min_protein_energy_percent", 0)
        or totals["carbs_g"] * 400
        > totals["kcal"] * rules.get("max_carb_energy_percent", 100)
        or (diet["slug"] == "keto" and totals["carbs_g"] > 30)
    ):
        raise invalid_menu()
    return meals, {k: float(v) for k, v in totals.items()}


def render_menu(conn, diet, menu, kcal, image_url, percentages):
    entries = menu_entries(conn, diet["id"], menu["id"])
    meals, actual = portioned_menu(entries, diet, kcal, image_url, percentages)
    return {
        "cycle_id": menu["cycle_id"],
        "cycle_day": menu["cycle_day"],
        "date": menu["delivery_date"],
        "diet_id": diet["id"],
        "kcal": kcal,
        "actual": actual,
        "meals": meals,
    }
