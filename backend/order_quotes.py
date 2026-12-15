from datetime import UTC, timedelta
from hmac import compare_digest
from typing import Annotated
from uuid import UUID, uuid4

from api_common import (
    WARSAW,
    ServiceError,
    estimate,
    missing,
    policy,
    rows,
    variant_price,
)
from delivery_dates import DayCount, DeliveryDates, DeliveryWindow
from fastapi.encoders import jsonable_encoder
from loyalty import available_units
from menu import invalid_menu, menus_for_dates, render_menu
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator
from renewals import link_receipt


class VariantChoice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    variant_id: UUID
    promotion_id: UUID | None = None

    @field_validator("promotion_id", mode="before")
    @classmethod
    def promotion_if_present(cls, value):
        if value is None:
            raise ValueError("Podaj identyfikator promocji lub pomiń pole.")
        return value


class EstimateInput(VariantChoice):
    day_count: DayCount


class QuoteInput(VariantChoice):
    link_receipt: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{43}$")] | None = None
    address_id: UUID
    dates: DeliveryDates
    skip_weekends: StrictBool
    requested_point_units: Annotated[int, Field(strict=True, ge=0, le=2**63 - 1)]


def price_for_order(conn, user, choice, count, business_date):
    variants = rows(
        conn,
        """SELECT d.*, v.kcal FROM diet_variants v JOIN diets d ON d.id=v.diet_id
                             WHERE v.id=%s AND d.is_active""",
        choice.variant_id,
    )
    if not variants:
        raise missing()
    variant = variants[0]
    rules = policy(conn, business_date)
    renewal = 0
    if choice.promotion_id:
        promotion = rows(
            conn,
            """SELECT percent FROM discount_tokens WHERE id=%s AND user_id=%s
            AND issued_at <= now() AND expires_at > now() AND used_order_id IS NULL
            AND (reserved_order_id IS NULL OR EXISTS (SELECT 1 FROM orders o WHERE o.id=reserved_order_id
                 AND o.status='PENDING_PAYMENT' AND o.expires_at<=now()))""",
            choice.promotion_id,
            user,
        )
        if not promotion:
            raise missing()
        renewal = promotion[0]["percent"]
    daily = variant_price(variant["base_price_grosz"], variant["kcal"], rules)
    return estimate(daily, count, renewal, rules), variant, rules


def menu_snapshot(conn, variant, dates, rules):
    days = menus_for_dates(conn, variant["id"], dates)
    if len(days) != len(dates):
        raise invalid_menu()
    menus = {}
    for day in days:
        menu_id = str(day["id"])
        if menu_id not in menus:
            rendered = render_menu(
                conn, variant, day, variant["kcal"], str, rules["slot_percent"]
            )
            for meal in rendered["meals"]:
                meal["image_reference"] = meal.pop("image_url")
            # Dates point to these unique daily menus, also when a cycle repeats.
            menus[menu_id] = {k: v for k, v in rendered.items() if k != "date"}
    return days, jsonable_encoder(menus)


def save_quote(conn, user, body, limits):
    created = conn.exec_driver_sql("SELECT now()").scalar_one().astimezone(UTC)
    business_date = created.astimezone(WARSAW).date()
    dates = sorted(body.dates)
    count = len(dates)
    limits.check_count(count)
    calendar = DeliveryWindow.starting_today(business_date, limits)
    for day in dates:
        reason = calendar.blocked_reason(day, body.skip_weekends)
        if reason:
            raise ServiceError(422, "INVALID_DATES", f"{day.isoformat()} — {reason}")

    addresses = rows(
        conn,
        """SELECT a.updated_at,a.verified_at,a.region_id,a.distance_km,r.radius_km
        FROM addresses a JOIN delivery_regions r ON r.id=a.region_id
        WHERE a.id=%s AND a.user_id=%s AND a.archived_at IS NULL""",
        body.address_id,
        user,
    )
    if not addresses:
        raise missing()
    address = addresses[0]
    if not address["verified_at"] or address["distance_km"] > address["radius_km"]:
        raise ServiceError(
            422, "OUTSIDE_REGION", "Wybierz zweryfikowany adres w zasięgu dostawy."
        )

    preview, variant, rules = price_for_order(conn, user, body, count, business_date)
    price = preview["price"]
    units = body.requested_point_units
    deduction = units * rules["point_unit_grosz"]
    if deduction > price["net_grosz"]:
        raise ServiceError(
            422,
            "POINTS_EXCEED_PRICE",
            "Wartość wybranych punktów przekracza cenę po rabacie.",
        )
    if units and units > available_units(conn, user, business_date):
        raise ServiceError(
            422, "POINTS_UNAVAILABLE", "W portfelu jest za mało dostępnych punktów."
        )
    price.update(points_used_units=units, payable_grosz=price["net_grosz"] - deduction)

    days, menus = menu_snapshot(conn, variant, dates, rules)
    choices = body.model_dump(mode="json", exclude_none=True, exclude={"link_receipt"})
    if body.link_receipt is not None and (
        not body.promotion_id
        or not compare_digest(body.link_receipt, link_receipt(body.promotion_id, user))
    ):
        raise ServiceError(
            422, "INVALID_INPUT", "Potwierdzenie linku nie pasuje do oferty."
        )
    if body.promotion_id:
        choices["renewal_from_link"] = body.link_receipt is not None
    choices.update(
        dates=[d.isoformat() for d in dates],
        address_version=address["updated_at"].isoformat(),
        address_verified_at=address["verified_at"].isoformat(),
        delivery_menus=[str(d["id"]) for d in days],
    )
    promotion = body.promotion_id if price["applied_discount"] == "RENEWAL" else None
    quote = {
        "id": uuid4(),
        "day_count": count,
        "expires_at": created + timedelta(minutes=15),
        "daily_grosz": preview["daily_grosz"],
        "total_savings_grosz": price["base_grosz"] - price["payable_grosz"],
        "max_point_units_by_price": price["net_grosz"] // rules["point_unit_grosz"],
        "price": price,
    }
    if "next_threshold_at_days" in preview:
        quote["next_threshold_days"] = preview["next_threshold_at_days"] - count
    if promotion:
        quote["granted_promotion_id"] = promotion
    snapshot = {
        **price,
        "diet_name": variant["name"],
        "kcal": variant["kcal"],
        "daily_grosz": quote["daily_grosz"],
        "slot_percent": rules["slot_percent"],
        "menus": menus,
    }
    conn.exec_driver_sql(
        """INSERT INTO order_quotes
        (id,user_id,variant_id,address_id,promotion_id,choices,price_snapshot,created_at,expires_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (
            quote["id"],
            user,
            body.variant_id,
            body.address_id,
            promotion,
            Jsonb(choices),
            Jsonb(snapshot),
            created,
            quote["expires_at"],
        ),
    )
    return quote
