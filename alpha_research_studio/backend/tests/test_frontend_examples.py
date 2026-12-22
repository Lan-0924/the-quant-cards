"""The starter alphas shown on the overview and in the workspace must be valid expressions."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from studio.expression.validator import ValidationContext, validate
from studio.quantcard.operators import operator_catalog
from studio.registry.service import declared_aggregations

EXAMPLES = Path(__file__).resolve().parents[2] / "frontend" / "src" / "lib" / "examples.json"


def _examples() -> list[dict]:
    return json.loads(EXAMPLES.read_text(encoding="utf-8"))


def test_examples_file_shape():
    items = _examples()
    assert 4 <= len(items) <= 8
    assert len({e["name"] for e in items}) == len(items)
    for e in items:
        assert set(e) == {"name", "idea", "expression"}
        assert e["name"].strip() and e["idea"].strip()


@pytest.mark.parametrize("example", _examples(), ids=lambda e: e["name"])
def test_example_is_valid(example):
    declared = declared_aggregations()
    ctx = ValidationContext(operators=operator_catalog(), fields=declared, declared=declared)
    result = validate(example["expression"], ctx)
    errors = [d for d in result.diagnostics if d.severity == "error"]
    assert not errors, errors
