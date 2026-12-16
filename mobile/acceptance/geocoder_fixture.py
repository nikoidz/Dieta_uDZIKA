"""Serwer z fikcyjnymi odpowiedziami Nominatim, tylko na potrzeby odbioru."""

import json
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import parse_qs, urlsplit


class FixtureHandler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path != "/search":
            self.send_error(404)
            return
        query = parse_qs(url.query)
        location = (query.get("city"), query.get("postalcode"), query.get("street"))
        match location:
            case (["Warszawa"], ["00-001"], ["2 Testowa"]):
                point = ("52.22977", "21.01178")
            case (["Suwałki"], ["16-400"], ["2 Testowa"]):
                point = ("54.1115", "22.9300")
            case (["Suwałki"], ["16-400"], ["9 Testowa"]):
                self.send_error(503)
                return
            case _:
                point = None
        results = []
        if point is not None:
            city, postal, street = (value[0] for value in location)
            number, road = street.split(" ", 1)
            results.append(
                {
                    "lat": point[0],
                    "lon": point[1],
                    "address": {
                        "country_code": "pl",
                        "city": city,
                        "postcode": postal,
                        "house_number": number,
                        "road": road,
                    },
                }
            )
        body = json.dumps(results).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@contextmanager
def geocoder_fixture():
    with ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/search"
        finally:
            server.shutdown()
            thread.join()
