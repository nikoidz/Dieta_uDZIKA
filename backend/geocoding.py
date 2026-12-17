"""Geokodowanie budynków w Polsce przez Nominatim lub serwis GUS."""

import hashlib
import hmac
import json
import math
import unicodedata
from os import getenv
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from access import key
from api_common import ServiceError
from external_http import request_json
from integration_settings import GeocoderSettings

GUS_ENDPOINT = "https://geo.stat.gov.pl/api/fts/gc/pkt"
DEMO_LOCATIONS = {
    ("warszawa", "00-001", "przykładowa", "1"): (52.22977, 21.01178),
    ("warszawa", "00-001", "kuby", "1"): (52.23705, 21.01753),
    ("warszawa", "00-001", "testowa", "2"): (52.22977, 21.01178),
    ("suwałki", "16-400", "testowa", "2"): (54.1115, 22.9300),
}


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


def nominatim_lookup(endpoint, form, user_agent):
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


def gus_lookup(endpoint, form, user_agent):
    locality = normalized(form.city)
    street = street_name(form.street or "")
    street_matches = {street}
    if street == locality:
        # W miejscowościach bez ulic nazwa wsi bywa wpisywana w oba pola.
        street_matches.add("")
    query = {
        "miejsc_nazwa": form.city,
        "pkt_kodPocztowy": form.postal_code,
        "pkt_numer": form.building,
    }
    if form.street and street != locality:
        query["ul_pelna"] = form.street
    try:
        data = request_json(
            "POST",
            endpoint,
            body={"epsg": 4326, "reqs": [query], "useExtServiceIfNotFound": False},
            headers={"User-Agent": user_agent or "DietaUdzika/1.0"},
            timeout=5,
            limit=256 * 1024,
        )
        if not isinstance(data, list) or len(data) != 1 or data[0]["source"] != "FTS":
            raise ValueError
        result = data[0]
        points = [result["single"]] if result.get("single") is not None else []
        points.extend(result.get("others") or [])
        matches = set()
        for point in points:
            if (
                normalized(point.get("miejsc_nazwa") or "") != locality
                or point.get("pkt_kodPocztowy") != form.postal_code
                or normalized(point.get("pkt_numer") or "") != normalized(form.building)
                or street_name(point.get("ul_pelna") or "") not in street_matches
            ):
                continue
            geometry = point["geometry"]
            lon, lat = geometry["coordinates"]
            if (
                geometry["type"] != "Point"
                or type(lat) not in (int, float)
                or type(lon) not in (int, float)
                or not (-90 <= lat <= 90 and -180 <= lon <= 180)
            ):
                raise ValueError
            matches.add((lat, lon))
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
    if len(matches) != 1:
        raise unknown()
    return matches.pop()


def coordinates(database, form):
    location = (
        normalized(form.city),
        form.postal_code,
        street_name(form.street or ""),
        normalized(form.building),
    )
    try:
        settings = GeocoderSettings()
        endpoint = settings.search_url.strip()
    except ValueError as exc:
        raise offline() from exc
    if (
        not endpoint
        and getenv("LOCAL_DEMO_GEOCODER") == "1"
        and getenv("PUBLIC_BASE_URL", "").rstrip("/") == "http://127.0.0.1:8000"
        and getenv("SMTP_MODE") == "mailpit"
    ):
        point = DEMO_LOCATIONS.get(location)
        if point is not None:
            return point
        if not settings.gus_enabled:
            raise ServiceError(
                422,
                "ADDRESS_NOT_FOUND",
                "W pokazie użyj adresu Kuby 1 albo Przykładowa 1, 00-001 Warszawa.",
            )
    provider_name, lookup = "nominatim", nominatim_lookup
    if not endpoint and settings.gus_enabled:
        endpoint = GUS_ENDPOINT
        provider_name, lookup = "gus", gus_lookup
    try:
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
        or hostname.rstrip(".").lower() == "nominatim.openstreetmap.org"
        or not (
            url.scheme == "https"
            or (
                url.scheme == "http"
                and url.hostname in ("localhost", "127.0.0.1", "::1", "nominatim")
            )
        )
    ):
        raise offline()
    provider = provider_name + ":" + hashlib.sha256(endpoint.encode()).hexdigest()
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
