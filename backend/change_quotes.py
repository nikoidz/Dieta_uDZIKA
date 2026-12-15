from copy import deepcopy
from datetime import timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

from api_common import WARSAW, ServiceError, missing, policy, rows, split, variant_price
from delivery_dates import DeliveryDate, DeliveryWindow
from fastapi.encoders import jsonable_encoder
from loyalty import available_units
from menu import render_menu, select_menu
from order_history import delivery_details, included_nutrition
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, field_validator


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Annotated[int, Field(strict=True, ge=1)]
    requested_point_units: Annotated[int, Field(strict=True, ge=0, le=2**63 - 1)] = 0


class ChangeDiet(Change):
    kind: Literal["CHANGE_DIET"]
    variant_id: UUID


class ChangeCalories(Change):
    kind: Literal["CHANGE_CALORIES"]
    kcal: Literal[1000, 1250, 1500, 1750, 2000, 2250, 2500]


class ChangeMeal(Change):
    kind: Literal["REMOVE_MEAL", "RESTORE_MEAL"]
    day_meal_id: UUID


class ChangeAddress(Change):
    kind: Literal["CHANGE_ADDRESS"]
    address_id: UUID


class MoveDay(Change):
    kind: Literal["MOVE_DAY"]
    delivery_date: DeliveryDate


class CancelDay(Change):
    kind: Literal["CANCEL_DAY"]


class DayVersion(BaseModel):
    model_config = ConfigDict(extra="forbid")
    day_id: UUID
    version: Annotated[int, Field(strict=True, ge=1)]


class BatchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    days: Annotated[list[DayVersion], Field(min_length=1)]

    @field_validator("days")
    @classmethod
    def distinct_days(cls, days):
        if len({day.day_id for day in days}) != len(days):
            raise ValueError("Każdą dostawę można wskazać tylko raz.")
        return days


ChangeInput = Annotated[
    ChangeDiet | ChangeCalories | ChangeMeal | ChangeAddress | MoveDay | CancelDay,
    Field(discriminator="kind"),
]


class DayEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    day_id: UUID
    change: Annotated[
        ChangeDiet | ChangeCalories | ChangeMeal | ChangeAddress | MoveDay,
        Field(discriminator="kind"),
    ]


class BatchEdits(BaseModel):
    model_config = ConfigDict(extra="forbid")
    days: Annotated[list[DayEdit], Field(min_length=1)]
    requested_point_units: Annotated[int, Field(strict=True, ge=0, le=2**63 - 1)] = 0

    @field_validator("days")
    @classmethod
    def validate_selections(cls, days):
        if len({item.day_id for item in days}) != len(days):
            raise ValueError("Każdą dostawę można wskazać tylko raz.")
        if any(item.change.requested_point_units for item in days):
            raise ValueError("Punkty wybierz dla całej grupy.")
        dates = [
            item.change.delivery_date
            for item in days
            if isinstance(item.change, MoveDay)
        ]
        if len(dates) != len(set(dates)):
            raise ValueError("Wybierz osobny termin dla każdej przenoszonej dostawy.")
        return days


def invalid(message):
    return ServiceError(422, "INVALID_INPUT", message)


def replace_menu(conn, proposed, body, terms, rules, metadata):
    day = proposed["day"]
    if isinstance(body, MoveDay):
        condition, args = "v.id=%s", [terms["variant_id"]]
    elif isinstance(body, ChangeDiet):
        condition, args = "v.id=%s AND v.kcal=%s", [body.variant_id, day["kcal"]]
    else:
        condition, args = "v.diet_id=%s AND v.kcal=%s", [day["diet_id"], body.kcal]
    matches = rows(
        conn,
        """SELECT d.*,v.id AS variant_id,v.kcal FROM diet_variants v
        JOIN diets d ON d.id=v.diet_id WHERE d.is_active AND """
        + condition,
        *args,
    )
    if not matches:
        raise invalid("Wybierz dostępny wariant zgodny z rodzajem zmiany.")
    variant = matches[0]
    moving = isinstance(body, MoveDay)
    if not moving and variant["variant_id"] == terms["variant_id"]:
        raise invalid("Wybrany wariant jest już przypisany do tej dostawy.")
    menu = select_menu(conn, variant["id"], day["date"])
    weights = terms["slot_percent"] or rules["slot_percent"]
    rendered = render_menu(conn, variant, menu, variant["kcal"], str, weights)
    portions = proposed["meals"]
    if moving:
        amounts = [p["value_grosz"] for p in portions]
    else:
        daily = variant_price(variant["base_price_grosz"], variant["kcal"], rules)
        amount = daily - (daily * terms["discount_percent"] + 50) // 100
        amounts = split(amount, weights)
    for portion, meal, amount in zip(portions, rendered["meals"], amounts, strict=True):
        portion.update(meal=meal, value_grosz=amount)
    day.update(diet_id=variant["id"], diet_name=variant["name"], kcal=variant["kcal"])
    metadata.update(variant_id=variant["variant_id"], daily_menu_id=menu["id"])


def change_meal(portions, body):
    portion = next((p for p in portions if p["id"] == body.day_meal_id), None)
    if portion is None:
        raise missing()
    include = body.kind == "RESTORE_MEAL"
    if portion["included"] == include:
        raise invalid("Posiłek ma już wybrany stan.")
    if not include and sum(p["included"] for p in portions) == 1:
        raise invalid("Aby usunąć ostatni posiłek, wybierz anulowanie dostawy.")
    portion["included"] = include


def change_address(conn, user, proposed, body):
    matches = rows(
        conn,
        """SELECT a.*,r.radius_km FROM addresses a
        JOIN delivery_regions r ON r.id=a.region_id
        WHERE a.id=%s AND a.user_id=%s AND a.archived_at IS NULL""",
        body.address_id,
        user,
    )
    if not matches:
        raise missing()
    address = matches[0]
    if not address["verified_at"] or address["distance_km"] > address["radius_km"]:
        raise ServiceError(422, "OUTSIDE_REGION", "Adres jest poza obszarem dostawy.")
    fields = (
        "label",
        "city",
        "postal_code",
        "street",
        "building",
        "apartment",
        "instructions",
    )
    snapshot = {k: address[k] for k in fields if address[k] is not None}
    if snapshot == proposed["address"]:
        raise invalid("Wybrany adres jest już przypisany do dostawy.")
    proposed["address"] = snapshot


def prepare_change(
    conn, user, order_id, day_id, body, limits, now, *, include_history=False
):
    business_date = now.astimezone(WARSAW).date()
    window = DeliveryWindow.starting_today(business_date, limits)
    current = delivery_details(
        conn,
        user,
        order_id,
        day_id,
        window.earliest,
        str,
        include_history=include_history,
    )
    current_day = current["day"]
    if current_day["version"] != body.version:
        raise ServiceError(
            409,
            "DAY_VERSION_CONFLICT",
            "Dostawa została zmieniona. Odśwież jej szczegóły.",
        )
    if not current_day["can_modify"]:
        raise ServiceError(409, "DAY_LOCKED", "Ta dostawa nie jest dostępna do zmiany.")
    terms = rows(
        conn,
        """SELECT d.variant_id,o.discount_percent,
        q.choices->'skip_weekends' AS skip_weekends,q.price_snapshot->'slot_percent' AS slot_percent
        FROM order_days d JOIN orders o ON o.id=d.order_id JOIN order_quotes q ON q.id=o.quote_id
        WHERE d.id=%s AND o.id=%s AND o.user_id=%s""",
        day_id,
        order_id,
        user,
    )[0]
    history = current.pop("change_history")
    proposed = deepcopy(current)
    day = proposed["day"]
    portions = proposed["meals"]
    metadata = {"input": body.model_dump(mode="json")}
    if isinstance(body, MoveDay):
        reason = window.blocked_reason(body.delivery_date, bool(terms["skip_weekends"]))
        if reason:
            raise ServiceError(422, "INVALID_DATES", reason)
        if rows(
            conn,
            "SELECT id FROM order_days WHERE order_id=%s AND delivery_date=%s",
            order_id,
            body.delivery_date,
        ):
            raise invalid("To zamówienie ma już dostawę w wybranym terminie.")
        day["date"] = body.delivery_date
    if isinstance(body, (MoveDay, ChangeDiet, ChangeCalories)):
        replace_menu(conn, proposed, body, terms, policy(conn, business_date), metadata)
    elif isinstance(body, ChangeMeal):
        change_meal(portions, body)
    elif isinstance(body, ChangeAddress):
        change_address(conn, user, proposed, body)
    else:
        day.update(status="CANCELLED", can_modify=False, can_cancel=False)
        for portion in portions:
            portion["included"] = False
    proposed["actual"] = included_nutrition(portions)
    old = current_day["paid_value_grosz"]
    new = sum(p["value_grosz"] for p in portions if p["included"])
    surcharge = max(0, new - old)
    points = body.requested_point_units
    if points > surcharge:
        raise ServiceError(
            422, "POINTS_EXCEED_PRICE", "Liczba punktów przekracza dopłatę."
        )
    if points and points > available_units(conn, user, business_date):
        raise ServiceError(422, "POINTS_UNAVAILABLE", "Za mało dostępnych punktów.")
    day.update(version=body.version + 1, paid_value_grosz=new)
    return current, proposed, metadata, history


def store_change_quote(
    conn, user, order_id, kind, points, refund, surcharge, snapshots, now
):
    quote_id, expires = uuid4(), now + timedelta(minutes=15)
    conn.exec_driver_sql(
        """INSERT INTO order_modifications
        (id,order_id,actor_id,kind,status,requested_points_units,refund_units,surcharge_grosz,
         payable_grosz,created_at,expires_at) VALUES (%s,%s,%s,%s,'QUOTED',%s,%s,%s,%s,%s,%s)""",
        (
            quote_id,
            order_id,
            user,
            kind,
            points,
            refund,
            surcharge,
            surcharge - points,
            now,
            expires,
        ),
    )
    conn.exec_driver_sql(
        """INSERT INTO modification_days
        (id,modification_id,day_id,expected_version,previous_snapshot,proposed_snapshot)
        VALUES (%s,%s,%s,%s,%s,%s)""",
        [
            (
                uuid4(),
                quote_id,
                before["day"]["id"],
                before["day"]["version"],
                Jsonb(jsonable_encoder(before)),
                Jsonb(jsonable_encoder(after)),
            )
            for before, after in snapshots
        ],
    )
    return quote_id, expires


def save_batch_cancel_quote(conn, user, order_id, body, limits):
    now = conn.exec_driver_sql("SELECT now()").scalar_one()
    snapshots = []
    refund = 0
    for selected in body.days:
        before, after, metadata, _ = prepare_change(
            conn,
            user,
            order_id,
            selected.day_id,
            CancelDay(kind="CANCEL_DAY", version=selected.version),
            limits,
            now,
        )
        refund += before["day"]["paid_value_grosz"]
        snapshots.append((before, {**after, **metadata}))
    quote_id, expires = store_change_quote(
        conn, user, order_id, "CANCEL_DAYS", 0, refund, 0, snapshots, now
    )
    return {
        "id": quote_id,
        "days": body.days,
        "refund_units": refund,
        "expires_at": expires,
    }


def save_change_quote(conn, user, order_id, day_id, body, limits, image_url):
    now = conn.exec_driver_sql("SELECT now()").scalar_one()
    current, proposed, metadata, history = prepare_change(
        conn, user, order_id, day_id, body, limits, now, include_history=True
    )
    old = current["day"]["paid_value_grosz"]
    new = proposed["day"]["paid_value_grosz"]
    refund, surcharge = max(0, old - new), max(0, new - old)
    points = body.requested_point_units
    quote_id, expires = store_change_quote(
        conn,
        user,
        order_id,
        body.kind,
        points,
        refund,
        surcharge,
        [(current, {**proposed, **metadata})],
        now,
    )
    for event in history:
        for key in ("previous_meals", "updated_meals"):
            for portion in event.get(key, []):
                portion["meal"]["image_url"] = image_url(portion["meal"]["image_url"])
    for p in proposed["meals"]:
        p["meal"]["image_url"] = image_url(p["meal"]["image_url"])
    proposed["change_history"] = history
    return {
        "id": quote_id,
        "day": {"day_id": day_id, "version": body.version},
        "expires_at": expires,
        "kind": body.kind,
        "old_value_grosz": old,
        "new_value_grosz": new,
        "refund_units": refund,
        "surcharge_grosz": surcharge,
        "reserved_if_confirmed_units": points,
        "payable_grosz": surcharge - points,
        "proposed_day": proposed,
    }


def portion_value(portion):
    return portion["value_grosz"] if portion["included"] else 0


def portion_deltas(previous, proposed):
    old = {p["id"]: portion_value(p) for p in previous["meals"]}
    return [(p["id"], portion_value(p) - old[p["id"]]) for p in proposed["meals"]]


def funding_changes(before, after):
    deltas = portion_deltas(before, after)
    return (
        [(meal, -v) for meal, v in deltas if v < 0],
        [(meal, v) for meal, v in deltas if v > 0],
    )


def save_batch_edits(conn, user, order_id, body, limits):
    now = conn.exec_driver_sql("SELECT now()").scalar_one()
    snapshots, days = [], []
    total_refund = total_surcharge = 0
    for item in body.days:
        before, after, metadata, _ = prepare_change(
            conn, user, order_id, item.day_id, item.change, limits, now
        )
        reductions, increases = funding_changes(before, after)
        refund = sum(v for _, v in reductions)
        surcharge = sum(v for _, v in increases)
        total_refund += refund
        total_surcharge += surcharge
        snapshots.append((before, {**after, **metadata}))
        days.append(
            {
                "day_id": item.day_id,
                "version": item.change.version,
                "kind": item.change.kind,
                "original_date": before["day"]["date"],
                "day": after["day"],
                "actual": after["actual"],
                "address": after["address"],
                "meals": [
                    {"name": p["meal"]["name"], "included": p["included"]}
                    for p in after["meals"]
                ],
                "refund_units": refund,
                "surcharge_grosz": surcharge,
            }
        )
    units = body.requested_point_units
    if units > total_surcharge:
        raise invalid("Liczba punktów przekracza łączną dopłatę.")
    if units and units > available_units(conn, user, now.astimezone(WARSAW).date()):
        raise ServiceError(422, "POINTS_UNAVAILABLE", "Za mało dostępnych punktów.")
    quote, expires = store_change_quote(
        conn,
        user,
        order_id,
        "MODIFY_DAYS",
        units,
        total_refund,
        total_surcharge,
        snapshots,
        now,
    )
    return {
        "id": quote,
        "days": days,
        "expires_at": expires,
        "refund_units": total_refund,
        "surcharge_grosz": total_surcharge,
        "reserved_if_confirmed_units": units,
        "payable_grosz": total_surcharge - units,
    }
