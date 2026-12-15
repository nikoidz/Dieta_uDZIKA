"""Reguły wyboru terminów wspólne dla kalendarza i przyszłej wyceny końcowej."""

import base64
import hmac
import os
import re
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import islice
from typing import Annotated
from uuid import UUID

from access import key
from api_common import ServiceError
from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StrictBool,
    field_validator,
)


def iso_date(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value
    ):
        raise ValueError("Podaj datę w formacie RRRR-MM-DD.")
    return date.fromisoformat(value)


DeliveryDate = Annotated[date, BeforeValidator(iso_date)]
DayCount = Annotated[int, Field(strict=True, ge=1, le=365)]


class DateOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    day_count: DayCount
    skip_weekends: StrictBool


class GenerateDates(DateOptions):
    start: DeliveryDate
    end: DeliveryDate | None = None

    @field_validator("end", mode="before")
    @classmethod
    def end_if_present(cls, value):
        if value is None:
            raise ValueError("Podaj datę końcową albo pomiń pole.")
        return value


def distinct_dates(values):
    if len(values) != len(set(values)):
        raise ValueError("Daty dostaw muszą być różne.")
    return values


DeliveryDates = Annotated[
    list[DeliveryDate],
    Field(min_length=1, max_length=365),
    AfterValidator(distinct_dates),
]


class DateSelection(DateOptions):
    dates: DeliveryDates


@dataclass(frozen=True)
class DeliveryLimits:
    max_days: int
    horizon: int

    @classmethod
    def configured(cls):
        count = int(os.getenv("MAX_DELIVERY_DAYS", "365"))
        horizon = int(os.getenv("DELIVERY_HORIZON_DAYS", "730"))
        if not 1 <= count <= 365 or horizon < 4:
            raise ValueError(
                "MAX_DELIVERY_DAYS wymaga 1–365, a DELIVERY_HORIZON_DAYS co najmniej 4."
            )
        return cls(count, horizon)

    def check_count(self, count):
        if count > self.max_days:
            raise ServiceError(
                422,
                "INVALID_DAY_COUNT",
                f"Jedno zamówienie może obejmować do {self.max_days} dostaw.",
            )


def ordered_interval(start, end):
    if end < start:
        raise ServiceError(
            422,
            "INVALID_DATES",
            "Data końcowa musi przypadać w dniu początkowym lub później.",
        )


@dataclass(frozen=True)
class DeliveryWindow:
    today: date
    latest: date

    @classmethod
    def starting_today(cls, today, limits):
        last = min(date.max.toordinal(), today.toordinal() + limits.horizon)
        return cls(today, date.fromordinal(last))

    @property
    def earliest(self):
        return self.today + timedelta(days=4)

    def blocked_reason(self, day, skip_weekends):
        if day < self.today:
            return "Termin już minął."
        if day < self.earliest:
            return f"Najwcześniejszy termin po trzech pełnych dniach to {self.earliest.isoformat()}."
        if day > self.latest:
            return f"Ostatni dostępny termin to {self.latest.isoformat()}."
        if skip_weekends and day.weekday() >= 5:
            return "Włączono pomijanie sobót i niedziel."
        return None

    def generate(self, options):
        end = options.end
        if end is not None:
            ordered_interval(options.start, end)
        first = max(options.start, self.earliest)
        last = min(end or self.latest, self.latest)
        candidates = (
            date.fromordinal(n) for n in range(first.toordinal(), last.toordinal() + 1)
        )
        available = (
            d for d in candidates if not self.blocked_reason(d, options.skip_weekends)
        )
        count = options.day_count
        # For a closed range, inspect one additional eligible day to detect excess.
        dates = list(islice(available, count + int(end is not None)))
        if len(dates) != count:
            if len(dates) > count:
                message = f"Przedział zawiera więcej niż {count} dostępnych terminów."
            else:
                message = f"Dostępne terminy: {len(dates)}. Wymagana liczba: {count}."
            raise ServiceError(
                422, "INVALID_DATES", message + " Zmień przedział lub liczbę dostaw."
            )
        return {
            "dates": dates,
            "day_count": count,
            "skip_weekends": options.skip_weekends,
        }

    def validate(self, selection):
        rejected = []
        reasons = []
        for day in selection.dates:
            reason = self.blocked_reason(day, selection.skip_weekends)
            if reason:
                rejected.append(day)
                if reason not in reasons:
                    reasons.append(reason)
        if len(selection.dates) != selection.day_count:
            reasons.append(f"Wybierz dokładnie {selection.day_count} terminów.")
        result = {
            "valid": not reasons,
            "earliest": self.earliest,
            "rejected_dates": rejected,
        }
        if reasons:
            result["reason"] = " ".join(reasons)
        return result

    def page(self, start, end, skip_weekends, user: UUID, limit, cursor):
        ordered_interval(start, end)
        # Bind the next date to its request and Warsaw day. A page read after midnight
        # must start again so that all flags reflect the same lead time.
        context = f"calendar/v1/{user}/{start}/{end}/{skip_weekends}/{self.today}/{self.latest}/".encode()
        first = start.toordinal()
        if cursor is not None:
            try:
                raw = base64.b64decode(cursor, altchars=b"-_", validate=True)
                position, signature = raw[:4], raw[4:]
                expected = hmac.digest(key().encode(), context + position, "sha256")
                first = int.from_bytes(position, "big")
                if (
                    len(position) != 4
                    or not hmac.compare_digest(signature, expected)
                    or not start.toordinal() < first <= end.toordinal()
                ):
                    raise ValueError
            except ValueError as exc:
                raise ServiceError(
                    422,
                    "INVALID_CURSOR",
                    "Pobierz ponownie pierwszą stronę kalendarza.",
                ) from exc
        stop = min(first + limit, end.toordinal() + 1)
        items = []
        for n in range(first, stop):
            day = date.fromordinal(n)
            reason = self.blocked_reason(day, skip_weekends)
            item = {"date": day, "selectable": reason is None}
            if reason:
                item["reason"] = reason
            items.append(item)
        next_cursor = None
        if stop <= end.toordinal():
            position = stop.to_bytes(4, "big")
            signature = hmac.digest(key().encode(), context + position, "sha256")
            next_cursor = base64.urlsafe_b64encode(position + signature).decode()
        return {"items": items, "next_cursor": next_cursor}
