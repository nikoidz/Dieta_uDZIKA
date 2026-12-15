"""Odczyt skróconych snapshotów fikcyjnego klienta z pierwszej wersji importu."""

from catalog import ALLERGENS, uid

# These are the associations of the original fictional recipes. Later catalogue
# edits must not change the interpretation of a saved demo portion.
SEED_ALLERGEN = {
    str(uid("ingredients", ingredient)): code
    for code, ingredients in {
        "GLUTEN": ("oats", "bread", "pasta", "flour"),
        "EGG": ("egg",),
        "MILK": ("skyr", "curd", "yogurt", "feta", "cream"),
        "FISH": ("salmon", "cod", "tuna"),
        "CRUSTACEANS": ("shrimp",),
        "SOY": ("tofu",),
        "SESAME": ("sesame",),
        "NUTS": ("walnut", "almond"),
    }.items()
    for ingredient in ingredients
}
SEED_DIETS = {
    "Dzika Klasyka": "classic",
    "Leśna Uczta": "forest",
    "Silny Dzik": "strong",
    "Zielony Dzik": "veggie",
    "Morski Dzik": "fish",
    "Roślinny Dzik": "vegan",
    "Dieta Śródziemnomorska": "med",
    "Keto Dzik": "keto",
}


def old_ingredient(item, archived_codes):
    code = SEED_ALLERGEN.get(item["id"])
    return {
        "ingredient_id": item["id"],
        "name": item["name"],
        "grams": item["grams"],
        "allergens": [ALLERGENS[code]] if code in archived_codes else [],
    }


def old_address(snapshot):
    # checkout() originally omitted these two constant fields of its fictional address.
    return {"label": "Adres pokazowy", "postal_code": "00-001", **snapshot}


def old_history_day(snapshot, day, version, earliest):
    name = snapshot["diet"]
    diet_id = uid("diets", SEED_DIETS[name])
    status = snapshot["status"]
    if status == "SCHEDULED" and day["date"] < earliest:
        status = "LOCKED"
    return {
        **day,
        "diet_id": diet_id,
        "diet_name": name,
        "kcal": 2000,
        "status": status,
        "version": version,
        "paid_value_grosz": snapshot["value"],
        "can_modify": status == "SCHEDULED",
        "can_cancel": status == "SCHEDULED",
    }
