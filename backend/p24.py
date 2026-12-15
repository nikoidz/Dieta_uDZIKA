"""Klient REST Przelewy24 ograniczony do środowiska Sandbox."""

import hashlib
import hmac
import json
import re
from dataclasses import dataclass, field
from typing import Annotated, Literal
from urllib.parse import urlsplit

import httpx
from api_common import ServiceError
from external_http import request_json
from integration_settings import PaymentSettings
from pydantic import BaseModel, ConfigDict, Field

SANDBOX = "https://sandbox.przelewy24.pl"
API = SANDBOX + "/api/v1"
PROVIDER = "P24_SANDBOX"
PosInt = Annotated[int, Field(gt=0, le=2**63 - 1)]
Nonnegative = Annotated[int, Field(ge=0, le=2**63 - 1)]


class Notice(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    merchantId: PosInt
    posId: PosInt
    sessionId: Annotated[str, Field(min_length=1, max_length=100)]
    amount: Nonnegative
    originAmount: Nonnegative
    currency: Literal["PLN"]
    orderId: PosInt
    methodId: Nonnegative
    statement: Annotated[str, Field(max_length=1024)]
    sign: Annotated[str, Field(pattern=r"^[a-fA-F0-9]{96}$")]


def unavailable():
    return ServiceError(
        503, "P24_UNAVAILABLE", "Przelewy24 Sandbox jest chwilowo niedostępne."
    )


class RejectedRegistration(Exception):
    pass


def https_url(value):
    url = urlsplit(value)
    return (
        url.scheme == "https"
        and url.hostname
        and not (url.username or url.password or url.fragment or url.query)
    )


def digest(payload, crc):
    encoded = json.dumps(
        {**payload, "crc": crc}, ensure_ascii=False, separators=(",", ":")
    ).encode()
    return hashlib.sha384(encoded).hexdigest()


@dataclass(frozen=True)
class Sandbox:
    merchant: int
    pos: int
    secret: str = field(repr=False)
    crc: str = field(repr=False)
    callback: str
    return_url: str

    @classmethod
    def configured(cls):
        try:
            settings = PaymentSettings()
            root = settings.public_base_url.rstrip("/")
            callback = (
                settings.status_url
                if settings.status_url is not None
                else root + "/api/v1/payments/przelewy24/callback"
            )
            back = (
                settings.return_url
                if settings.return_url is not None
                else root + "/platnosc/powrot"
            )
            if (
                https_url(callback)
                and https_url(back)
                and (settings.api_url is None or settings.api_url.rstrip("/") == API)
            ):
                return cls(
                    settings.merchant_id,
                    settings.pos_id,
                    settings.api_key.get_secret_value(),
                    settings.crc_key.get_secret_value(),
                    callback,
                    back,
                )
        except ValueError:
            pass
        raise unavailable()

    def request(self, method, path, body=None):
        try:
            reply = request_json(
                method,
                API + "/transaction/" + path,
                auth=(str(self.pos), self.secret),
                headers={"Content-Type": "application/json"},
                body=body,
                timeout=6,
                limit=65536,
            )
            if reply.get("responseCode") == 0 and isinstance(reply.get("data"), dict):
                return reply["data"]
        except httpx.HTTPStatusError as exc:
            if path == "register" and exc.response.status_code == 400:
                raise RejectedRegistration from None
            raise unavailable() from None
        except (httpx.HTTPError, httpx.InvalidURL, OSError, ValueError, AttributeError):
            raise unavailable() from None
        raise unavailable()

    def register(self, session, amount, email, minutes):
        signed = {
            "sessionId": session,
            "merchantId": self.merchant,
            "amount": amount,
            "currency": "PLN",
        }
        reply = self.request(
            "POST",
            "register",
            {
                **signed,
                "posId": self.pos,
                "sign": digest(signed, self.crc),
                "description": "Dieta Udzika",
                "email": email,
                "country": "PL",
                "language": "pl",
                "urlReturn": self.return_url,
                "urlStatus": self.callback,
                "timeLimit": minutes,
            },
        )
        token = reply.get("token")
        if not isinstance(token, str) or not re.fullmatch(
            r"[a-zA-Z0-9_-]{1,256}", token
        ):
            raise unavailable()
        return SANDBOX + "/trnRequest/" + token

    def authenticate(self, notice):
        expected = digest(notice.model_dump(exclude={"sign"}), self.crc)
        if not hmac.compare_digest(expected, notice.sign.lower()) or (
            notice.merchantId,
            notice.posId,
        ) != (self.merchant, self.pos):
            raise ServiceError(403, "P24_SIGNATURE", "Niepoprawne dane powiadomienia.")

    def verify(self, notice):
        signed = {
            "sessionId": notice.sessionId,
            "orderId": notice.orderId,
            "amount": notice.amount,
            "currency": notice.currency,
        }
        try:
            reply = self.request(
                "PUT",
                "verify",
                {
                    **signed,
                    "merchantId": self.merchant,
                    "posId": self.pos,
                    "sign": digest(signed, self.crc),
                },
            )
            if reply.get("status") == "success":
                return
        except ServiceError:
            pass
        # A previous verify may have succeeded before our process lost its response.
        current = self.request("GET", "by/sessionId/" + notice.sessionId)
        if current.get("status") != 2 or any(
            current.get(k) != v for k, v in signed.items()
        ):
            raise unavailable()
