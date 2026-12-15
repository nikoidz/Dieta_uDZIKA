"""Ograniczony odczyt JSON z geokodera i Przelewy24 Sandbox."""

import json
import logging

import httpx

# Komunikaty INFO klienta zawierają pełny URL, w tym wyszukiwany adres.
logging.getLogger("httpx").setLevel(logging.WARNING)


def request_json(
    method, url, *, limit, timeout, headers=None, params=None, body=None, auth=None
):
    with (
        httpx.Client(
            timeout=timeout,
            follow_redirects=False,
            trust_env=False,
            headers={"Accept": "application/json", "Accept-Encoding": "identity"},
        ) as client,
        client.stream(
            method, url, params=params, headers=headers, json=body, auth=auth
        ) as response,
    ):
        response.raise_for_status()
        if response.headers.get("content-encoding", "identity").lower() != "identity":
            raise ValueError("Nieobsługiwane kodowanie odpowiedzi.")
        payload = bytearray()
        for chunk in response.iter_raw(chunk_size=8192):
            if len(payload) + len(chunk) > limit:
                raise ValueError("Odpowiedź przekracza dozwolony rozmiar.")
            payload.extend(chunk)
        return json.loads(payload)
