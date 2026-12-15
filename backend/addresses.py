from typing import Annotated
from uuid import uuid4

from api_common import ServiceError, missing, rows, unavailable
from geocoding import distance_km
from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator

Name = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)
]
Number = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)
]
FIELDS = (
    "label",
    "city",
    "postal_code",
    "street",
    "building",
    "apartment",
    "instructions",
)
ADDRESS_SELECT = """SELECT a.*,r.name AS region_name,r.radius_km FROM addresses a
    JOIN delivery_regions r ON r.id=a.region_id WHERE a.user_id=%s AND a.archived_at IS NULL"""


class AddressInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: Name
    city: Name
    postal_code: Annotated[
        str, StringConstraints(strip_whitespace=True, pattern=r"^[0-9]{2}-[0-9]{3}$")
    ]
    street: Name | None = None
    building: Number
    apartment: Number | None = None
    instructions: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None
    ) = None

    @field_validator("street", "apartment", "instructions", mode="before")
    @classmethod
    def optional_blank(cls, value):
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("*")
    @classmethod
    def printable(cls, value):
        if isinstance(value, str) and not value.isprintable():
            raise ValueError("Pole zawiera niedozwolone znaki.")
        return value


def region_for(conn, point):
    cities = rows(
        conn,
        "SELECT id,name,latitude,longitude,radius_km FROM delivery_regions ORDER BY name",
    )
    if len(cities) != 18:
        raise unavailable()
    distance, city = min(
        ((distance_km(*point, city), city) for city in cities), key=lambda item: item[0]
    )
    return city["id"], {
        "deliverable": distance <= city["radius_km"],
        "nearest_city": city["name"],
        "distance_km": distance,
    }


def view(a):
    return {
        "id": a["id"],
        "is_default": a["is_default"],
        "address": {k: a[k] for k in FIELDS if a[k] is not None},
        "region": {
            "deliverable": a["distance_km"] <= a["radius_km"],
            "nearest_city": a["region_name"],
            "distance_km": float(a["distance_km"]),
        },
    }


def owned(conn, user, ident):
    result = rows(conn, ADDRESS_SELECT + " AND a.id=%s", user, ident)
    if not result:
        raise missing()
    return result[0]


def save(conn, user, ident, form, point):
    region, result = region_for(conn, point)
    if not result["deliverable"]:
        raise ServiceError(
            422, "ADDRESS_OUT_OF_RANGE", "Adres znajduje się poza zasięgiem dostawy."
        )
    values = tuple(getattr(form, k) for k in FIELDS) + (
        region,
        result["distance_km"],
        *point,
    )
    if ident:
        owned(conn, user, ident)
        conn.exec_driver_sql(
            """UPDATE addresses SET label=%s,city=%s,postal_code=%s,street=%s,building=%s,
            apartment=%s,instructions=%s,region_id=%s,distance_km=%s,latitude=%s,longitude=%s,
            verified_at=clock_timestamp(),updated_at=clock_timestamp() WHERE id=%s AND user_id=%s""",
            (*values, ident, user),
        )
    else:
        # Ponowienie zapisu po utraconej odpowiedzi nie powiela identycznej pozycji.
        existing = rows(
            conn,
            ADDRESS_SELECT
            + """ AND (a.label,a.city,a.postal_code,a.street,a.building,a.apartment,a.instructions)
            IS NOT DISTINCT FROM (%s,%s,%s,%s,%s,%s,%s) ORDER BY a.id LIMIT 1""",
            user,
            *values[: len(FIELDS)],
        )
        if existing:
            return view(existing[0])
        ident = uuid4()
        conn.exec_driver_sql(
            """INSERT INTO addresses(id,user_id,label,city,postal_code,street,building,apartment,
            instructions,region_id,distance_km,latitude,longitude,verified_at,updated_at,is_default)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,clock_timestamp(),clock_timestamp(),
            NOT EXISTS(SELECT 1 FROM addresses WHERE user_id=%s AND is_default AND archived_at IS NULL))""",
            (ident, user, *values, user),
        )
    return view(owned(conn, user, ident))


def set_default(conn, user, ident):
    if not owned(conn, user, ident)["is_default"]:
        conn.exec_driver_sql(
            "UPDATE addresses SET is_default=false WHERE user_id=%s AND is_default AND archived_at IS NULL",
            (user,),
        )
        conn.exec_driver_sql(
            "UPDATE addresses SET is_default=true WHERE id=%s AND user_id=%s",
            (ident, user),
        )
    return view(owned(conn, user, ident))


def archive(conn, user, ident):
    previous = owned(conn, user, ident)
    conn.exec_driver_sql(
        """UPDATE addresses SET archived_at=clock_timestamp(),updated_at=clock_timestamp(),
        is_default=false WHERE user_id=%s AND id=%s""",
        (user, ident),
    )
    if previous["is_default"]:
        conn.exec_driver_sql(
            """UPDATE addresses SET is_default=true WHERE id=(
            SELECT id FROM addresses WHERE user_id=%s AND archived_at IS NULL ORDER BY label,id LIMIT 1)""",
            (user,),
        )
