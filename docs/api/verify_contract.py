"""Sprawdza projekt OpenAPI i przykładowy przebieg zakupu bez połączenia z usługami."""

import json
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from openapi_spec_validator import validate

HERE = Path(__file__).resolve().parent


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def verify_examples(spec, steps):
    operations = {
        op["operationId"]: (path, op)
        for path, item in spec["paths"].items()
        for op in item.values()
    }
    for path, op in operations.values():
        if "/admin/" in path:
            assert op["x-required-role"] == "ADMIN"
            assert op.get("security", spec["security"]) == [{"accessToken": []}]

    def validator(schema):
        root = {**schema, "components": spec["components"]}
        return Draft202012Validator(root, format_checker=FormatChecker())

    seen_keys = set()
    for step in steps:
        path, op = operations[step["operationId"]]
        params = [
            spec["components"]["parameters"][p["$ref"].split("/")[-1]] if "$ref" in p else p
            for p in op.get("parameters", [])
        ]
        for param in params:
            values = step["path"] if param["in"] == "path" else step.get("query", {})
            if param["in"] == "header" and param["name"] == "Idempotency-Key":
                key = step["idempotency_key"]
                validator(param["schema"]).validate(key)
                assert key not in seen_keys
                seen_keys.add(key)
            elif param.get("required", False):
                validator(param["schema"]).validate(values[param["name"]])
        if "requestBody" in op:
            validator(op["requestBody"]["content"]["application/json"]["schema"]).validate(step["request"])
        response = op["responses"][str(step["status"])]
        validator(response["content"]["application/json"]["schema"]).validate(step["response"])

    requests = [s for s in steps if s["operationId"] == "quoteOrder"]
    invalid = {**requests[0]["request"], "payable_grosz": 1}
    quote_schema = spec["components"]["schemas"]["QuoteInput"]
    assert not validator(quote_schema).is_valid(invalid)
    invalid = {**requests[0]["request"], "dates": ["2026-12-01", "2026-12-01"]}
    assert not validator(quote_schema).is_valid(invalid)
    assert not validator(spec["components"]["schemas"]["PaymentInput"]).is_valid(
        {"order_id": steps[1]["response"]["id"], "modification_id": steps[1]["response"]["id"]}
    )
    return len(operations)


def verify_settlement(steps):
    quotes, orders, payments, changes, day_versions = {}, {}, {}, {}, {}
    balance = held = 0
    original_day_value = None
    for s in steps:
        operation, result = s["operationId"], s["response"]
        req = s.get("request", {})
        if operation == "quoteOrder":
            price = result["price"]
            count = len(req["dates"])
            assert count == result["day_count"]
            assert price["base_grosz"] == result["daily_grosz"] * count
            assert price["discount_grosz"] * 100 == price["base_grosz"] * price["applied_percent"]
            assert price["net_grosz"] == price["base_grosz"] - price["discount_grosz"]
            assert price["points_used_units"] == req["requested_point_units"] <= balance - held
            assert price["payable_grosz"] == price["net_grosz"] - price["points_used_units"]
            quotes[result["id"]] = price
        elif operation == "createOrder":
            assert result["price"] == quotes[req["quote_id"]]
            assert result["status"] == "PENDING_PAYMENT"
            held += result["price"]["points_used_units"]
            orders[result["id"]] = result["price"]
        elif operation == "createPayment":
            price = orders[req["order_id"]]
            assert result["status"] == "PENDING" and result["amount_grosz"] == price["payable_grosz"]
            payments[result["id"]] = (req["order_id"], False)
        elif operation == "paymentStatus":
            pid = s["path"]["payment_id"]
            oid, verified = payments[pid]
            assert result["id"] == pid and not verified and result["status"] == "VERIFIED"
            assert result["amount_grosz"] == orders[oid]["payable_grosz"]
            spent = orders[oid]["points_used_units"]
            balance -= spent
            held -= spent
            payments[pid] = (oid, True)
        elif operation == "order":
            oid = s["path"]["order_id"]
            assert result["id"] == oid and (oid, True) in payments.values()
            assert result["status"] == "ACTIVE" and result["price"] == orders[oid]
        elif operation == "quoteChange":
            day = result["proposed_day"]["day"]
            day_id = s["path"]["day_id"]
            assert day["id"] == day_id and day["order_id"] == s["path"]["order_id"]
            assert (day["order_id"], True) in payments.values()
            assert result["kind"] == req["kind"]
            assert req["version"] == result["day"]["version"] and result["day"]["day_id"] == day_id
            if day_id in day_versions:
                assert day_versions[day_id] == (req["version"], result["old_value_grosz"])
            else:
                original_day_value = result["old_value_grosz"]
                assert original_day_value * 31 == orders[day["order_id"]]["net_grosz"]
            assert day["version"] == req["version"] + 1
            assert result["refund_units"] == result["old_value_grosz"] - result["new_value_grosz"]
            detail = result["proposed_day"]
            included = [p for p in detail["meals"] if p["included"]]
            assert sum(p["value_grosz"] for p in included) == result["new_value_grosz"] == day["paid_value_grosz"]
            for nutrient, total in detail["actual"].items():
                assert sum(p["meal"]["nutrition"][nutrient] for p in included) == total
            changes[result["id"]] = result
        elif operation in ("applyChange", "cancelDay"):
            quote = changes.pop(req["quote_id"])
            assert result["state"] == "APPLIED" and result["id"] == quote["id"]
            assert result["day_id"] == s["path"]["day_id"] == quote["day"]["day_id"]
            assert result["refund_units"] == quote["refund_units"]
            day_versions[result["day_id"]] = (quote["day"]["version"] + 1, quote["new_value_grosz"])
            balance += result["refund_units"]
        elif operation == "wallet":
            assert result["available_units"] == balance - held
            assert result["reserved_units"] == held
        assert 0 <= held <= balance
    assert not changes and original_day_value == 7225 and (balance, held) == (5525, 0)


if __name__ == "__main__":
    spec = read_json(HERE / "openapi.json")
    steps = read_json(HERE / "examples" / "zakup-i-punkty.json")["steps"]
    validate(spec)
    count = verify_examples(spec, steps)
    verify_settlement(steps)
    print(f"OK: {count} operacji OpenAPI, {len(steps)} kroków scenariusza, saldo końcowe 55,25 pkt.")
