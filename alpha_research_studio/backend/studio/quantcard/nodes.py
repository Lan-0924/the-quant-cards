"""Convert a validated studio AST into QuantCard expression nodes.

The resulting ``quantcards.autoalpha.ast_nodes.Node`` is what the QuantCard ``Executor``
evaluates; its ``to_string()`` equals the studio canonical form (asserted here and in the
equivalence tests), so studio alpha ids are QuantCard alpha ids.
"""

from __future__ import annotations

from ..expression.ast import Call, Expr, FieldRef, Number
from ..expression.formatter import canonical, typed_params
from .bootstrap import ensure_repo_importable
from .operators import operator_catalog


def to_quantcard(node: Expr):
    ensure_repo_importable()
    from quantcards.autoalpha.ast_nodes import ConstantNode, FeatureNode, OperatorNode  # noqa: PLC0415

    ops = operator_catalog()

    def build(n: Expr):
        if isinstance(n, FieldRef):
            return FeatureNode(n.name, n.resolved_aggregation)
        if isinstance(n, Number):
            return ConstantNode(0.0 if n.value == 0 else float(n.value))
        assert isinstance(n, Call)
        return OperatorNode(
            op=n.name,
            operands=tuple(build(c) for c in n.args),
            params=tuple(typed_params(n, ops)),
        )

    qc = build(node)
    expected = canonical(node, ops)
    if qc.to_string() != expected:  # pragma: no cover - guarded by equivalence tests
        raise RuntimeError(f"canonical mismatch: studio {expected!r} vs QuantCard {qc.to_string()!r}")
    return qc


def from_quantcard_dict(data: dict) -> str:
    """Render a serialised QuantCard node (``Node.to_dict``) as an expression string."""
    kind = data.get("type")
    if kind == "feature":
        return f"{data['name']}:{data.get('aggregation', 'last')}"
    if kind == "constant":
        return f"{float(data['value']):g}"
    if kind == "operator":
        parts = [from_quantcard_dict(c) for c in data["operands"]]
        parts.extend(f"{k}={v}" for k, v in data.get("params", {}).items())
        return f"{data['op']}({', '.join(parts)})"
    raise ValueError(f"unknown node type {kind!r}")
