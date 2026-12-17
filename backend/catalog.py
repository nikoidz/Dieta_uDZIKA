"""Powtarzalny import lokalnego katalogu. Uruchom przez python backend/catalog.py."""

import csv
import random
from collections import Counter, defaultdict
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from db import engine
from psycopg import sql
from psycopg.types.json import Jsonb

DATA = Path(__file__).parent / "data"
SLOTS = ("BREAKFAST", "SECOND_BREAKFAST", "LUNCH", "SNACK", "DINNER")
KCAL_VARIANTS = range(1000, 2501, 250)
DIETS = {
    "classic": (
        "Dzika Klasyka",
        "Zbilansowana",
        49,
        "Kasze, ryby, warzywa i chude mięso.",
    ),
    "strong": (
        "Silny Dzik",
        "Wysokobiałkowa",
        59,
        "Jaja, twaróg i chude mięso w posiłkach bogatych w białko.",
    ),
    "veggie": (
        "Zielony Dzik",
        "Wegetariańska",
        49,
        "Strączki, warzywa, nabiał oraz jajka.",
    ),
    "fish": ("Morski Dzik", "Rybna", 59, "Ryby i owoce morza z dodatkami warzywnymi."),
    "vegan": ("Roślinny Dzik", "Wegańska", 52, "Warzywa, strączki, tofu i zboża."),
    "med": (
        "Dieta Śródziemnomorska",
        "Śródziemnomorska",
        55,
        "Dania z oliwą, rybami, ziołami i warzywami.",
    ),
    "keto": (
        "Keto Dzik",
        "Ketogeniczna",
        62,
        "Jaja, ryby i tłuszcze z warzywami niskowęglowodanowymi.",
    ),
    "forest": (
        "Leśna Uczta",
        "Kuchnia leśna",
        69,
        "Kuchnia sezonowa z dziczyzną, borowikami i owocami lasu.",
    ),
}
MEATS = ["game", "red_meat", "poultry"]
ANIMAL = MEATS + ["fish", "shellfish", "egg", "dairy"]
RULES = {
    "vegan": {"excluded": ANIMAL},
    "veggie": {"excluded": MEATS + ["fish", "shellfish"]},
    "fish": {"excluded": MEATS},
    "strong": {"min_protein_energy_percent": 25},
    "keto": {"max_carb_energy_percent": 10},
}
ALLERGENS = {
    "GLUTEN": "Zboża zawierające gluten",
    "EGG": "Jaja",
    "MILK": "Mleko",
    "FISH": "Ryby",
    "CRUSTACEANS": "Skorupiaki",
    "SOY": "Soja",
    "NUTS": "Orzechy",
    "SESAME": "Sezam",
    "PEANUTS": "Orzeszki ziemne",
    "CELERY": "Seler",
    "MUSTARD": "Gorczyca",
    "SULPHITES": "Siarczyny",
    "LUPIN": "Łubin",
    "MOLLUSCS": "Mięczaki",
}


def uid(*parts):
    return uuid5(NAMESPACE_URL, "pl.dietaudzika/" + "/".join(map(str, parts)))


def rows(name):
    with (DATA / (name + ".csv")).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def insert(conn, table, records):
    if not records:
        return
    cols = list(records[0])
    query = sql.SQL(
        "INSERT INTO {} ({}) VALUES ({}) ON CONFLICT (id) DO NOTHING"
    ).format(
        sql.Identifier(table),
        sql.SQL(", ").join(map(sql.Identifier, cols)),
        sql.SQL(", ").join(sql.Placeholder() for _ in cols),
    )
    with conn.cursor() as cur:
        cur.executemany(query, [tuple(record[k] for k in cols) for record in records])


def grams(text):
    return Counter(
        {key: int(amount) for key, amount in (item.split(":") for item in text.split())}
    )


def seed(conn):
    tables = defaultdict(list)

    def add(table, key, **fields):
        ident = uid(table, key)
        tables[table].append(dict(id=ident, **fields))
        return ident

    for city in rows("regions"):
        add(
            "delivery_regions",
            city["geonames_id"],
            name=city["name"],
            latitude=city["latitude"],
            longitude=city["longitude"],
            radius_km=20,
        )
    for code, name in ALLERGENS.items():
        add("allergens", code, code=code, name=name)
    ingredients = {i["key"]: i for i in rows("ingredients")}
    for key, i in ingredients.items():
        nutrition = {
            f + "_100g": i[f] for f in ("kcal", "protein", "fat", "carbs", "fibre")
        }
        ing = add(
            "ingredients",
            key,
            name=i["name"],
            classifications=Jsonb(
                {
                    "class": i["class"],
                    **({"grams_per_piece": 50} if key == "egg" else {}),
                    "origin": "animal"
                    if i["class"] in ANIMAL
                    else "fungus"
                    if i["class"] == "fungus"
                    else "plant",
                }
            ),
            **nutrition,
        )
        for code in i["allergens"].split():
            add(
                "ingredient_allergens",
                (key, code),
                ingredient_id=ing,
                allergen_id=uid("allergens", code),
            )
    for key, (name, category, price, description) in DIETS.items():
        diet = add(
            "diets",
            key,
            slug=key,
            name=name,
            short_description=category,
            full_description=description,
            base_price_grosz=price * 100,
            image_reference=f"food_{key}.webp",
            dietary_rules=Jsonb(RULES.get(key, {})),
            is_active=True,
        )
        for kcal in KCAL_VARIANTS:
            add("diet_variants", (key, kcal), diet_id=diet, kcal=kcal)
    additions = defaultdict(list)
    for entry in rows("additions"):
        additions[entry["group"]].append(entry)
    recipes = defaultdict(list)
    fingerprints = set()
    for base in rows("recipes"):
        diet, slot = base["diet"], base["slot"]
        for extra in additions[base["additions"]]:
            amounts = grams(base["base"]) + grams(extra["ingredients"])
            fingerprint = frozenset(amounts)
            if fingerprint in fingerprints:
                raise ValueError(f"Powtórzony skład: {base['name']}")
            fingerprints.add(fingerprint)
            name = base["name"] + " " + extra["label"]
            meal = add(
                "meals",
                name,
                name=name,
                category=slot,
                description="Skład porcji bazowej: "
                + ", ".join(ingredients[k]["name"].lower() for k in amounts)
                + ".",
                image_reference=f"food_{diet}.webp",
                is_active=True,
            )
            for key, amount in amounts.items():
                add(
                    "meal_ingredients",
                    (meal, key),
                    meal_id=meal,
                    ingredient_id=uid("ingredients", key),
                    grams=amount,
                    scalable=True,
                )
            add("meal_diets", meal, meal_id=meal, diet_id=uid("diets", diet))
            recipes[diet, slot].append(meal)
    version_seed = 20261129
    cycle = add(
        "menu_cycles",
        1,
        version=1,
        reference_date="2026-01-05",
        seed=version_seed,
        effective_from="2026-01-05",
    )
    for diet in DIETS:
        rng = random.Random(f"{version_seed}/{diet}")
        rotation = {}
        for slot in SLOTS:
            choices = recipes[diet, slot]
            series = []
            while len(series) < 28:
                block = rng.sample(choices, len(choices))
                if series and block[0] == series[-1]:
                    block[0], block[1] = block[1], block[0]
                series.extend(block)
            rotation[slot] = series
        for day in range(1, 29):
            menu = add(
                "daily_menus",
                (diet, day),
                cycle_id=cycle,
                diet_id=uid("diets", diet),
                cycle_day=day,
            )
            for slot in SLOTS:
                add(
                    "daily_menu_meals",
                    (menu, slot),
                    daily_menu_id=menu,
                    slot=slot,
                    meal_id=rotation[slot][day - 1],
                )
    for table, records in tables.items():
        insert(conn, table, records)


if __name__ == "__main__":
    with engine().begin() as connection:
        seed(connection.connection.driver_connection)
    print("Katalog gotowy.")
