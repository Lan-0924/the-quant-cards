"""Registry documentation and expression API endpoints."""

from __future__ import annotations

import pytest

from studio.quantcard.operators import operator_catalog
from studio.registry.service import datafield_docs, operator_examples, validation_context

from .conftest import data_available, headers

needs_data = pytest.mark.skipif(not data_available(), reason="QuantCard dataset not available")


def test_operator_list_and_detail(client):
    r = client.get("/api/v1/registry/operators", headers=headers())
    assert r.status_code == 200
    ops = r.json()
    assert len(ops) == 52
    assert {o["category"] for o in ops} == {"CROSS_SECTIONAL", "TIME_SERIES", "STATISTICAL", "MATHEMATICAL", "LOGICAL"}

    d = client.get("/api/v1/registry/operators/ts_mean", headers=headers()).json()
    assert d["syntax"] == "ts_mean(x, window=<int>, [min_periods=window])"
    assert [p["name"] for p in d["parameters"]] == ["window", "min_periods"]
    assert d["parameters"][0]["required"] is True and d["parameters"][1]["required"] is False
    assert d["source"].startswith("quantcards/operators/time_series.py:")
    assert d["examples"]
    # No absolute server paths leak into documentation payloads.
    assert ":\\" not in str(d) and "/home/" not in str(d) and "E:/" not in str(d)

    assert client.get("/api/v1/registry/operators/nope", headers=headers()).status_code == 404


def test_registry_requires_proxy_key(client):
    assert client.get("/api/v1/registry/operators", headers=headers(key="wrong")).status_code == 401


def test_every_operator_has_examples_that_validate():
    ctx = validation_context()
    examples = operator_examples()
    assert set(examples) == set(operator_catalog())
    from studio.expression.validator import validate

    for name, exprs in examples.items():
        for e in exprs:
            r = validate(e, ctx)
            assert r.valid, (name, e, [d.message for d in r.errors])
            assert name in r.operators


def test_datafield_docs_are_complete():
    docs = datafield_docs()
    names = [f["name"] for f in docs["fields"]]
    assert len(names) == len(set(names)) == 34
    for f in docs["fields"]:
        assert f["category"] in docs["categories"]
        assert set(f["aggregations"]) <= set(docs["aggregations"])
        assert f["formula"] and f["description"] and f["unit"]


@needs_data
def test_datafield_endpoints(client):
    fields = client.get("/api/v1/registry/datafields", headers=headers()).json()
    assert len(fields) == 34
    close = next(f for f in fields if f["name"] == "close")
    assert close["available_aggregations"] == ["last", "max", "mean", "min", "std", "sum"]
    d = client.get("/api/v1/registry/datafields/open", headers=headers()).json()
    assert "first" in d["available_aggregations"]
    assert d["aggregation_semantics"]["last"].startswith("Last valid")
    assert client.get("/api/v1/registry/datafields/nope", headers=headers()).status_code == 404


@needs_data
def test_language_bundle(client):
    lang = client.get("/api/v1/registry/language", headers=headers()).json()
    assert len(lang["operators"]) == 52 and len(lang["datafields"]) == 34
    ts_mean = next(o for o in lang["operators"] if o["name"] == "ts_mean")
    assert ts_mean["params"][0] == {"name": "window", "type": "int", "required": True, "default": None}
    assert set(lang["aggregations"]) == {"last", "first", "mean", "min", "max", "std", "sum"}


@needs_data
def test_validate_endpoint(client):
    r = client.post(
        "/api/v1/expressions/validate",
        json={"expression": "sub(signed_sqrt(upper_shadow_ratio), demean(body_ratio:last))"},
        headers=headers(),
    )
    assert r.status_code == 200
    body = r.json()
    assert body["valid"] is True
    assert body["canonical"] == "sub(signed_sqrt(upper_shadow_ratio:last), demean(body_ratio:last))"
    assert len(body["alpha_id"]) == 16
    assert body["datafields"] == ["body_ratio:last", "upper_shadow_ratio:last"]
    assert body["depth"] == 2 and body["lookback"] == 0

    bad = client.post("/api/v1/expressions/validate", json={"expression": "ts_mean(close, 20)"}, headers=headers()).json()
    assert bad["valid"] is False and bad["canonical"] is None
    assert bad["diagnostics"][0]["code"] == "arity_mismatch"
    assert bad["diagnostics"][0]["span"] == [0, 18]


@needs_data
def test_format_endpoint(client):
    r = client.post("/api/v1/expressions/format", json={"expression": "power( close ,exponent=2 )"}, headers=headers())
    assert r.json() == {"canonical": "power(close:last, exponent=2.0)", "pretty": "power(close:last, exponent=2.0)"}
    r = client.post("/api/v1/expressions/format", json={"expression": "rank(close"}, headers=headers())
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "invalid_expression" and err["span"] == [4, 5]


def test_validate_is_rate_limited_per_ip(client, monkeypatch):
    from studio.config import get_settings

    monkeypatch.setattr(get_settings(), "rate_validate_per_min", 3)
    statuses = [
        client.post("/api/v1/expressions/validate", json={"expression": "rank(close)"}, headers=headers(ip="198.51.100.7")).status_code
        for _ in range(5)
    ]
    assert statuses[:3] == [200, 200, 200] and statuses[3] == 429
    # Another client IP has its own bucket.
    other = client.post("/api/v1/expressions/validate", json={"expression": "rank(close)"}, headers=headers(ip="198.51.100.8"))
    assert other.status_code == 200


def test_validate_rejects_oversized_payload(client):
    r = client.post("/api/v1/expressions/validate", json={"expression": "x" * 30_000}, headers=headers())
    assert r.status_code == 422


def test_generated_reference_docs_are_up_to_date():
    import subprocess
    import sys
    from pathlib import Path

    script = Path(__file__).resolve().parents[2] / "scripts" / "generate_docs.py"
    proc = subprocess.run([sys.executable, "-B", str(script), "--check"], capture_output=True, text=True)
    assert proc.returncode == 0, f"run scripts/generate_docs.py: {proc.stdout}{proc.stderr}"
