"""Canonical and pretty printing.

The canonical form reproduces ``quantcards.autoalpha.ast_nodes.Node.to_string`` exactly:

* datafield  -> ``name:agg`` (a bare name means ``:last``)
* constant   -> ``f"{value:g}"``
* operator   -> ``op(child, ..., key=value, ...)`` with parameters in signature order and
  values rendered with Python ``str`` after coercion to the declared type
  (``window=20``, ``exponent=2.0``, ``epsilon=1e-12``).

It is therefore the alpha identity used by QuantCard (sha256 prefix = ``alpha_id``).
Only call on validated trees.
"""

from __future__ import annotations

from ..quantcard.operators import OperatorInfo
from .ast import Call, Expr, FieldRef, Number


def format_constant(value: float) -> str:
    return f"{float(value):g}"


def _param_values(node: Call, op: OperatorInfo) -> list[tuple[str, int | float]]:
    given = {kw.name: kw.value for kw in node.kwargs}
    out: list[tuple[str, int | float]] = []
    for spec in op.params:
        if spec.name in given:
            num = given[spec.name]
            assert isinstance(num, Number)
            out.append((spec.name, int(num.value) if spec.type == "int" else float(num.value)))
    return out


def typed_params(node: Call, operators: dict[str, OperatorInfo]) -> list[tuple[str, int | float]]:
    return _param_values(node, operators[node.name])


def canonical(node: Expr, operators: dict[str, OperatorInfo]) -> str:
    if isinstance(node, FieldRef):
        return f"{node.name}:{node.resolved_aggregation}"
    if isinstance(node, Number):
        return format_constant(0.0 if node.value == 0 else node.value)
    parts = [canonical(c, operators) for c in node.args]
    parts.extend(f"{k}={v}" for k, v in _param_values(node, operators[node.name]))
    return f"{node.name}({', '.join(parts)})"


def pretty(node: Expr, operators: dict[str, OperatorInfo], width: int = 72, indent: str = "  ", level: int = 0) -> str:
    """Canonical text, broken over lines (one argument per line) when wider than ``width``."""
    flat = canonical(node, operators)
    if not isinstance(node, Call) or len(flat) + len(indent) * level <= width:
        return flat
    pad = indent * (level + 1)
    items = [pretty(c, operators, width, indent, level + 1) for c in node.args]
    items.extend(f"{k}={v}" for k, v in _param_values(node, operators[node.name]))
    body = ",\n".join(pad + item for item in items)
    return f"{node.name}(\n{body}\n{indent * level})"
