import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
from api_common import ServiceError, unavailable

ISSUER = "dieta-udzika"
AUDIENCE = "dieta-udzika-api"


def key():
    value = os.getenv("ACCESS_TOKEN_SECRET", "")
    if len(value.encode()) < 32:
        raise unavailable()
    return value


def issue_access(user_id, family_id=None):
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(user_id),
            "iat": now,
            "exp": now + timedelta(minutes=15),
            "iss": ISSUER,
            "aud": AUDIENCE,
            "jti": str(uuid4()),
            "type": "access",
            **({"sid": str(family_id)} if family_id is not None else {}),
        },
        key(),
        algorithm="HS256",
    )


def token_identity(token):
    try:
        claims = jwt.decode(
            token,
            key(),
            algorithms=["HS256"],
            issuer=ISSUER,
            audience=AUDIENCE,
            options={"require": ["exp", "iat", "sub", "jti", "type"]},
        )
        if claims["type"] != "access":
            raise ValueError
        return (
            UUID(claims["sub"]),
            UUID(claims["sid"]) if "sid" in claims else None,
            int(claims["iat"]),
        )
    except (jwt.InvalidTokenError, ValueError, TypeError) as exc:
        raise ServiceError(
            401, "SESSION_EXPIRED", "Wymagane jest ważne logowanie."
        ) from exc
