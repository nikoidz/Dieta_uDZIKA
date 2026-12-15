"""Geokodowanie budynków w Polsce przez skonfigurowaną instancję Nominatim."""

import hashlib
import hmac
import json
import math
import unicodedata
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from access import key
from api_common import ServiceError
from external_http import request_json
from integration_settings import GeocoderSettings


def offline():
    return ServiceError(
        503, "GEOCODER_UNAVAILABLE", "Weryfikacja adresu jest chwilowo niedostępna."
    )


def unknown():
    return ServiceError(
        422,
        "ADDRESS_NOT_FOUND",
        "Nie udało się jednoznacznie odnaleźć budynku. Sprawdź adres.",
    )


def normalized(value):
    return " ".join(unicodedata.normalize("NFC", value).casefold().split())


def street_name(value):
    return normalized(value).removeprefix("ul. ").removeprefix("ulica ")


def lookup(endpoint, form, user_agent):
    query = {
        "format": "jsonv2",
        "addressdetails": "1",
        "countrycodes": "pl",
        "limit": "5",
        "accept-language": "pl",
    }
    if form.street:
        query.update(
            street=f"{form.building} {form.street}",
            city=form.city,
            postalcode=form.postal_code,
        )
    else:
        query["q"] = f"{form.city} {form.building}, {form.postal_code}, Polska"
    try:
        data = request_json(
            "GET",
            endpoint,
            params=query,
            headers={"User-Agent": user_agent or "DietaUdzika/1.0"},
            timeout=5,
            limit=256 * 1024,
        )
        if not isinstance(data, list):
            raise TypeError
        candidates = set()
        for item in data:
            a = item.get("address", {})
            localities = {
                normalized(a.get(k, ""))
                for k in ("city", "town", "village", "hamlet", "isolated_dwelling")
            }
            if (
                a.get("country_code", "").lower() != "pl"
                or a.get("postcode") != form.postal_code
                or normalized(form.city) not in localities
                or normalized(a.get("house_number", "")) != normalized(form.building)
            ):
                continue
            road = a.get("road") or a.get("pedestrian") or a.get("square") or ""
            if form.street and street_name(road) != street_name(form.street):
                continue
            if not form.street and road and normalized(road) != normalized(form.city):
                continue
            lat, lon = float(item["lat"]), float(item["lon"])
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError
            candidates.add((lat, lon))
    except (
        OSError,
        httpx.HTTPError,
        httpx.InvalidURL,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
    ):
        raise offline() from None
    if len(candidates) != 1:
        raise unknown()
    return candidates.pop()


def coordinates(database, form):
    try:
        settings = GeocoderSettings()
        endpoint = settings.search_url.strip()
        url = urlsplit(endpoint)
        hostname = url.hostname
    except ValueError as exc:
        raise offline() from exc
    if (
        not hostname
        or url.username
        or url.password
        or url.query
        or url.fragment
        or url.hostname.rstrip(".").lower() == "nominatim.openstreetmap.org"
        or not (
            url.scheme == "https"
            or (
                url.scheme == "http"
                and url.hostname in ("localhost", "127.0.0.1", "::1", "nominatim")
            )
        )
    ):
        raise offline()
    provider = "nominatim:" + hashlib.sha256(endpoint.encode()).hexdigest()
    location = [
        normalized(form.city),
        form.postal_code,
        street_name(form.street or ""),
        normalized(form.building),
    ]
    hashed = hmac.new(
        key().encode(), json.dumps(location, ensure_ascii=False).encode(), "sha256"
    ).hexdigest()
    with database.begin() as conn:
        cached = conn.exec_driver_sql(
            """SELECT latitude,longitude FROM geocoding_cache
            WHERE provider=%s AND query_hash=%s AND expires_at>clock_timestamp()""",
            (provider, hashed),
        ).one_or_none()
        if cached:
            return float(cached.latitude), float(cached.longitude)
        # Wspólny limit dla procesów API. Rezerwacja jest zatwierdzana przed połączeniem HTTP.
        slot = conn.exec_driver_sql(
            """INSERT INTO auth_rate_limits AS r(bucket,hits,expires_at)
            VALUES (%s,1,clock_timestamp()+interval '1 second') ON CONFLICT(bucket) DO UPDATE
            SET expires_at=excluded.expires_at WHERE r.expires_at<=clock_timestamp() RETURNING hits""",
            (provider,),
        ).scalar_one_or_none()
    if slot is None:
        raise ServiceError(
            429, "GEOCODER_BUSY", "Geokoder jest zajęty. Spróbuj ponownie za chwilę."
        )
    lat, lon = lookup(endpoint, form, settings.user_agent)
    with database.begin() as conn:
        conn.exec_driver_sql("DELETE FROM geocoding_cache WHERE expires_at<=now()")
        conn.exec_driver_sql(
            """INSERT INTO geocoding_cache(id,provider,query_hash,latitude,longitude,expires_at)
            VALUES (%s,%s,%s,%s,%s,now()+interval '30 days') ON CONFLICT(provider,query_hash)
            DO UPDATE SET latitude=excluded.latitude,longitude=excluded.longitude,expires_at=excluded.expires_at""",
            (uuid4(), provider, hashed, lat, lon),
        )
    return lat, lon


def distance_km(lat, lon, city):
    lat2 = math.radians(float(city["latitude"]))
    delta_lon = math.radians(float(city["longitude"]) - lon)
    lat1 = math.radians(lat)
    arc = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2) ** 2
    )
    return 6371.0088 * 2 * math.asin(math.sqrt(max(0, min(1, arc))))
