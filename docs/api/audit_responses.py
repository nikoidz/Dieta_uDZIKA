"""Opcjonalna kontrola odpowiedzi TestClient względem OpenAPI podczas testów."""

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator, FormatChecker

SPEC = json.loads(Path(__file__).with_name("openapi.json").read_text(encoding="utf-8"))
ROUTES = [
    (re.compile(re.sub(r"\\\{[^}]+\\\}", "[^/]+", re.escape(path))), methods)
    for path, methods in sorted(
        SPEC["paths"].items(), key=lambda item: item[0].count("{")
    )
]
checked = set()
deviations = set()
original_request = TestClient.request


def audit_request(self, method, url, *args, **kwargs):
    response = original_request(self, method, url, *args, **kwargs)
    if "application/json" not in response.headers.get("content-type", ""):
        return response
    for pattern, methods in ROUTES:
        operation = methods.get(method.lower())
        if operation is None or not pattern.fullmatch(response.request.url.path):
            continue
        status = str(response.status_code)
        key = (operation["operationId"], status)
        checked.add(key)
        declared = operation["responses"].get(
            status, operation["responses"].get("default")
        )
        if declared is None:
            deviations.add((*key, "", "status spoza kontraktu"))
            break
        if "$ref" in declared:
            declared = SPEC["components"]["responses"][declared["$ref"].split("/")[-1]]
        schema = declared.get("content", {}).get("application/json", {}).get("schema")
        if schema:
            validator = Draft202012Validator(
                {**schema, "components": SPEC["components"]},
                format_checker=FormatChecker(),
            )
            for error in validator.iter_errors(response.json()):
                field = "/".join(
                    str(part) if isinstance(part, str) else "*" for part in error.path
                )
                deviations.add((*key, field, str(error.validator)))
        break
    return response


def pytest_configure():
    checked.clear()
    deviations.clear()
    TestClient.request = audit_request


def pytest_unconfigure():
    TestClient.request = original_request


def pytest_sessionfinish(session, exitstatus):
    if exitstatus == pytest.ExitCode.OK and deviations:
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


def pytest_terminal_summary(terminalreporter):
    terminalreporter.write_line(
        f"OpenAPI: {len(checked)} par operacja/status, {len(deviations)} rozbieżności."
    )
    for deviation in sorted(deviations):
        terminalreporter.write_line(" | ".join(deviation))
