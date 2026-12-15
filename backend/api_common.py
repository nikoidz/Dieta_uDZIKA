import base64
import json
from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo

WARSAW = ZoneInfo("Europe/Warsaw")


class ServiceError(Exception):
    def __init__(self, status, code, message):
        self.status, self.code, self.message = status, code, message


def missing():
    return ServiceError(404, "NOT_FOUND", "Nie znaleziono zasobu.")


def unavailable():
    return ServiceError(
        503, "SERVICE_UNAVAILABLE", "Dane usługi są chwilowo niedostępne."
    )


def rows(conn, query, *args):
    return conn.exec_driver_sql(query, args).mappings().all()


def today():
    return datetime.now(WARSAW).date()


def policy(conn, business_date=None):
    result = rows(
        conn,
        """SELECT rules FROM pricing_policy WHERE effective_from <= %s
                           ORDER BY effective_from DESC LIMIT 1""",
        business_date or today(),
    )
    if not result:
        raise unavailable()
    return result[0]["rules"]


def variant_price(base, kcal, rules):
    return base + ((kcal - 1000) // rules["step_kcal"]) * rules["step_grosz"]


def thresholds_for(rules):
    return sorted((int(k), v) for k, v in rules["discount_min_days"].items())


def quantity_tiers(rules, limit):
    thresholds = [(k, v) for k, v in thresholds_for(rules) if k <= limit]
    return [
        {
            "from_days": k,
            "through_days": thresholds[i + 1][0] - 1
            if i + 1 < len(thresholds)
            else None,
            "percent": v,
        }
        for i, (k, v) in enumerate(thresholds)
        if v > 0
    ]


def estimate(daily, days, renewal, rules):
    thresholds = thresholds_for(rules)
    quantity = next(v for k, v in reversed(thresholds) if k <= days)
    percent = max(quantity, renewal)
    base = daily * days
    discount = (base * percent + 50) // 100
    price = {
        "base_grosz": base,
        "quantity_percent": quantity,
        "renewal_percent": renewal,
        "applied_percent": percent,
        "discount_grosz": discount,
        "net_grosz": base - discount,
        "points_used_units": 0,
        "payable_grosz": base - discount,
        "applied_discount": "NONE"
        if not percent
        else "RENEWAL"
        if renewal > quantity
        else "QUANTITY",
    }
    result = {"daily_grosz": daily, "price": price}
    for k, _ in thresholds:
        if k > days:
            result["next_threshold_at_days"] = k
            break
    return result


def split(total, weights):
    denominator = sum(weights)
    if not denominator:
        if total:
            raise ValueError("Brak źródeł finansowania")
        return [0] * len(weights)
    values = [total * w // denominator for w in weights]
    ranked = sorted(
        range(len(weights)), key=lambda i: -(total * weights[i] % denominator)
    )
    for i in ranked[: total - sum(values)]:
        values[i] += 1
    return values


def encode_cursor(query, sort_key, ident):
    payload = json.dumps([query, sort_key, str(ident)], ensure_ascii=False).encode()
    return base64.urlsafe_b64encode(payload).decode()


def decode_cursor(cursor, query):
    try:
        saved, slug, ident = json.loads(
            base64.b64decode(cursor, altchars=b"-_", validate=True)
        )
        if saved != query or not isinstance(slug, str) or not isinstance(ident, str):
            raise ValueError
        return slug, UUID(ident)
    except (ValueError, TypeError) as exc:
        raise ServiceError(
            422, "INVALID_CURSOR", "Kursor nie pasuje do tego wyszukiwania."
        ) from exc


def cursor_position(cursor, scope, temporal_type):
    value, ident = decode_cursor(cursor, scope)
    try:
        position = temporal_type.fromisoformat(value)
        if isinstance(position, datetime) and position.tzinfo is None:
            raise ValueError
        return position, ident
    except ValueError as exc:
        raise ServiceError(
            422, "INVALID_CURSOR", "Niepoprawna pozycja kursora."
        ) from exc


def page(items, limit, scope, sort_key):
    next_cursor = None
    if len(items) > limit:
        last = items[limit - 1]
        next_cursor = encode_cursor(scope, last[sort_key].isoformat(), last["id"])
    return {"items": items[:limit], "next_cursor": next_cursor}
