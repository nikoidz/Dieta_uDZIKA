"""Kontrola wersji jadłospisu dostępnych w kalendarzu dostaw."""

from datetime import date

from api_common import ServiceError, policy, rows
from catalog import KCAL_VARIANTS, SLOTS
from delivery_dates import DeliveryLimits, DeliveryWindow
from menu import menu_entries, portioned_menu


class InvalidCycle(ValueError):
    pass


def published_cycles(conn, window):
    cycles = rows(
        conn,
        """SELECT id,version,effective_from,effective_until,reference_date,
        (SELECT reference_date FROM menu_cycles ORDER BY effective_from LIMIT 1) AS anchor
        FROM menu_cycles WHERE effective_from<=%s
        AND (effective_until IS NULL OR effective_until>=%s) ORDER BY effective_from""",
        window.latest,
        window.today,
    )
    next_day = window.today.toordinal()
    for cycle in cycles:
        start = max(window.today, cycle["effective_from"])
        if start.toordinal() != next_day:
            break
        if (cycle["reference_date"] - cycle["anchor"]).days % 28:
            raise InvalidCycle(f"Niezgodna data odniesienia wersji {cycle['version']}.")
        end = min(window.latest, cycle["effective_until"] or window.latest)
        next_day = end.toordinal() + 1
    if next_day <= window.latest.toordinal():
        raise InvalidCycle(f"Brak ciągłości wersji od {date.fromordinal(next_day)}.")
    return cycles


def check_diet(conn, cycle, diet, percentages):
    days = rows(
        conn,
        """SELECT id,cycle_day FROM daily_menus
        WHERE cycle_id=%s AND diet_id=%s ORDER BY cycle_day""",
        cycle["id"],
        diet["id"],
    )
    menus = {day["cycle_day"]: day["id"] for day in days}
    label = f"Wersja {cycle['version']}, dieta {diet['slug']}"
    signatures = []
    for day in range(1, 29):
        if day not in menus:
            raise InvalidCycle(f"{label}, dzień {day}: brak jadłospisu.")
        entries = menu_entries(conn, diet["id"], menus[day])
        signature = frozenset((row["slot"], row["meal_id"]) for row in entries)
        present = {slot for slot, _ in signature}
        missing = [slot for slot in SLOTS if slot not in present]
        if missing:
            raise InvalidCycle(
                f"{label}, dzień {day}: brak dostępnej receptury dla {', '.join(missing)}."
            )
        for kcal in KCAL_VARIANTS:
            try:
                portioned_menu(entries, diet, kcal, str, percentages)
            except (ServiceError, KeyError, TypeError, ArithmeticError) as exc:
                raise InvalidCycle(
                    f"{label}, dzień {day}, {kcal} kcal: niepoprawne posiłki lub porcje."
                ) from exc
        signatures.append(signature)
    for index, signature in enumerate(signatures):
        if signature == signatures[index - 1]:
            raise InvalidCycle(
                f"{label}, dzień {index + 1}: identyczny zestaw jak poprzedniego dnia."
            )


def check_menu_cycles(conn):
    today = conn.exec_driver_sql(
        "SELECT (now() AT TIME ZONE 'Europe/Warsaw')::date"
    ).scalar_one()
    window = DeliveryWindow.starting_today(today, DeliveryLimits.configured())
    cycles = published_cycles(conn, window)
    diets = rows(
        conn,
        """SELECT d.id,d.slug,d.dietary_rules,
        ARRAY(SELECT v.kcal FROM diet_variants v WHERE v.diet_id=d.id ORDER BY v.kcal) AS variants
        FROM diets d WHERE d.is_active ORDER BY d.slug""",
    )
    if not diets:
        raise InvalidCycle("Brak aktywnych diet do ułożenia jadłospisu.")
    try:
        percentages = policy(conn, today)["slot_percent"]
    except (ServiceError, KeyError, TypeError) as exc:
        raise InvalidCycle("Brak obowiązujących proporcji posiłków.") from exc
    for diet in diets:
        if diet["variants"] != list(KCAL_VARIANTS):
            raise InvalidCycle(
                f"Dieta {diet['slug']}: niekompletne warianty kaloryczne."
            )
        for cycle in cycles:
            check_diet(conn, cycle, diet, percentages)
    return len(cycles), len(diets)
