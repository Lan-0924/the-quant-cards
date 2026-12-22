"""Registry service: operator and datafield documentation + the validation context.

* Operators: live QuantCard registry (``studio.quantcard.operators``) + curated examples.
* Datafields: curated ``datafield_docs.json`` (transcribed from
  ``shared/features/price_volume.py``) + availability from the matrix cache.

Consistency is enforced by tests: every registered operator has examples, every example
validates, every documented datafield exists in the cache and vice versa.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from ..config import Settings, get_settings
from ..expression.validator import Limits, ValidationContext
from ..quantcard.data import available_aggregations
from ..quantcard.operators import OperatorInfo, operator_catalog

_HERE = Path(__file__).resolve().parent

CATEGORY_LABELS = {
    "CROSS_SECTIONAL": "Cross-sectional",
    "TIME_SERIES": "Time-series",
    "STATISTICAL": "Statistical (time-series)",
    "MATHEMATICAL": "Mathematical",
    "LOGICAL": "Logical",
}
AXIS_LABELS = {
    "CROSS_SECTION": "Across assets at each timestamp",
    "TIME_SERIES": "Along each asset's own history (right-aligned window, no look-ahead)",
    "ELEMENTWISE": "Element-wise",
}


@lru_cache(maxsize=1)
def datafield_docs() -> dict:
    return json.loads((_HERE / "datafield_docs.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def operator_examples() -> dict[str, list[str]]:
    return json.loads((_HERE / "operator_examples.json").read_text(encoding="utf-8"))


def declared_aggregations() -> dict[str, tuple[str, ...]]:
    return {f["name"]: tuple(f["aggregations"]) for f in datafield_docs()["fields"]}


def limits_from(settings: Settings) -> Limits:
    return Limits(
        max_length=settings.max_expression_length,
        max_depth=settings.max_expression_depth,
        max_nodes=settings.max_expression_nodes,
        max_window=settings.max_window,
    )


def validation_context(settings: Settings | None = None) -> ValidationContext:
    settings = settings or get_settings()
    declared = declared_aggregations()
    # The synthetic provider (tests / demos; refused in production) serves every documented field.
    cached = declared if settings.data_provider == "synthetic" else available_aggregations()
    # A field is usable only if it is documented AND its matrix exists in the cache.
    usable = {name: tuple(a for a in aggs if a in cached.get(name, ())) for name, aggs in declared.items()}
    return ValidationContext(
        operators=operator_catalog(),
        fields={k: v for k, v in usable.items() if v},
        declared=declared,
        limits=limits_from(settings),
    )


# -- API payloads ----------------------------------------------------------------------------


def operator_summary(op: OperatorInfo) -> dict:
    return {
        "name": op.name,
        "category": op.category,
        "category_label": CATEGORY_LABELS.get(op.category, op.category),
        "syntax": op.syntax(),
        "summary": op.summary,
        "arity": op.arity,
        "returns_boolean": op.returns_boolean,
        "params": [p.name for p in op.params],
    }


def operator_detail(op: OperatorInfo) -> dict:
    return {
        **operator_summary(op),
        "axis": op.axis,
        "axis_label": AXIS_LABELS.get(op.axis, op.axis),
        "requires_window": op.requires_window,
        "sign_behavior": op.sign_behavior,
        "details": op.details,
        "operands": [
            {"name": o.name, "accepts_scalar": o.accepts_scalar, "description": o.description} for o in op.operands
        ],
        "parameters": [
            {
                "name": p.name,
                "type": p.type,
                "required": p.required,
                "default": p.default,
                "default_label": p.default_label,
                "description": p.description,
            }
            for p in op.params
        ],
        "sections": [{"title": t, "body": b} for t, b in op.sections],
        "examples": operator_examples().get(op.name, []),
        "source": op.source,
    }


def list_operators() -> list[dict]:
    return [operator_summary(op) for op in operator_catalog().values()]


def get_operator_doc(name: str) -> dict | None:
    op = operator_catalog().get(name)
    return operator_detail(op) if op else None


def list_datafields() -> list[dict]:
    docs = datafield_docs()
    cached = available_aggregations()
    out = []
    for f in docs["fields"]:
        available = [a for a in f["aggregations"] if a in cached.get(f["name"], ())]
        out.append(
            {
                "name": f["name"],
                "category": f["category"],
                "category_label": docs["categories"].get(f["category"], f["category"]),
                "description": f["description"],
                "unit": f["unit"],
                "aggregations": f["aggregations"],
                "available_aggregations": available,
            }
        )
    return out


def get_datafield_doc(name: str) -> dict | None:
    docs = datafield_docs()
    for f in docs["fields"]:
        if f["name"] == name:
            summary = next(x for x in list_datafields() if x["name"] == name)
            return {
                **summary,
                "formula": f["formula"],
                "inputs": f["inputs"],
                "notes": f.get("notes"),
                "aggregation_semantics": {a: docs["aggregations"][a] for a in f["aggregations"]},
                "computation_note": docs["computation_note"],
                "eps": docs["eps"],
                "source": "shared/features/price_volume.py",
                "examples": [f"rank({name}:{'last' if 'last' in f['aggregations'] else f['aggregations'][0]})"],
            }
    return None


def language_payload() -> dict:
    """Everything the editor needs for tokens, completion and hover, in one request."""
    docs = datafield_docs()
    return {
        "operators": [
            {
                **operator_summary(op),
                "params": [
                    {"name": p.name, "type": p.type, "required": p.required, "default": p.default} for p in op.params
                ],
                "operands": [o.name for o in op.operands],
            }
            for op in operator_catalog().values()
        ],
        "datafields": [
            {
                "name": f["name"],
                "category": f["category"],
                "description": f["description"],
                "unit": f["unit"],
                "available_aggregations": f["available_aggregations"],
            }
            for f in list_datafields()
        ],
        "aggregations": docs["aggregations"],
    }
