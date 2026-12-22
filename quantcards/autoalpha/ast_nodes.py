"""Typed expression trees for alpha formulas.

An alpha is a tree: leaves are features or constants, inner nodes are operators.
Representing alphas as ASTs rather than free-form code is what makes them
statically checkable for look-ahead, hashable for deduplication, serialisable for
the alpha pool, and enumerable by automated search (SAD section 4.5).

Node shapes::

    FeatureNode(name, aggregation)   leaf, reads the feature store
    ConstantNode(value)              leaf, a scalar
    OperatorNode(op, children, params)

Every node exposes:
    ``to_string()``  canonical text form — this string *is* the alpha's identity
    ``depth``        tree depth; depth-1 means one operator over leaves
    ``lookback``     bars of history required, used by look-ahead validation
"""

from __future__ import annotations

import hashlib
import json
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Iterator

from ..operators.registry import get_operator


class Node(ABC):
    """Base class for expression-tree nodes."""

    @abstractmethod
    def to_string(self) -> str:
        """Canonical text form."""

    @property
    @abstractmethod
    def depth(self) -> int:
        """Tree depth; leaves are depth 0."""

    @property
    @abstractmethod
    def lookback(self) -> int:
        """Bars of history the node consumes."""

    @abstractmethod
    def children(self) -> tuple["Node", ...]:
        """Direct children, empty for leaves."""

    @abstractmethod
    def to_dict(self) -> dict[str, Any]:
        """JSON-serialisable form."""

    def walk(self) -> Iterator["Node"]:
        """Yield this node and all descendants, pre-order."""
        yield self
        for child in self.children():
            yield from child.walk()

    def features(self) -> tuple[str, ...]:
        """Distinct feature names referenced anywhere in the tree."""
        names = {n.name for n in self.walk() if isinstance(n, FeatureNode)}
        return tuple(sorted(names))

    def alpha_id(self) -> str:
        """Stable 16-hex-char identity derived from the canonical string.

        Two structurally identical expressions always produce the same id, which
        is what lets the search deduplicate without evaluating.
        """
        digest = hashlib.sha256(self.to_string().encode("utf-8")).hexdigest()
        return digest[:16]

    def __str__(self) -> str:
        return self.to_string()

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.to_string()})"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Node) and self.to_string() == other.to_string()

    def __hash__(self) -> int:
        return hash(self.to_string())


@dataclass(frozen=True, eq=False)
class FeatureNode(Node):
    """A feature read from the feature store, with its aggregation.

    The aggregation is part of the node — and therefore part of the alpha's
    serialised identity — because ``agg(close, last, 1h)`` and
    ``agg(close, mean, 1h)`` express genuinely different hypotheses
    (SAD section 12).

    Attributes:
        name: Feature column name.
        aggregation: How 5m bars are collapsed to the research frequency.
    """

    name: str
    aggregation: str = "last"

    def to_string(self) -> str:
        return f"{self.name}:{self.aggregation}"

    @property
    def depth(self) -> int:
        return 0

    @property
    def lookback(self) -> int:
        return 0

    def children(self) -> tuple[Node, ...]:
        return ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "feature",
            "name": self.name,
            "aggregation": self.aggregation,
        }


@dataclass(frozen=True, eq=False)
class ConstantNode(Node):
    """A scalar constant operand.

    Attributes:
        value: The scalar.
    """

    value: float

    def to_string(self) -> str:
        # Normalised formatting so 2 and 2.0 hash identically.
        return f"{float(self.value):g}"

    @property
    def depth(self) -> int:
        return 0

    @property
    def lookback(self) -> int:
        return 0

    def children(self) -> tuple[Node, ...]:
        return ()

    def to_dict(self) -> dict[str, Any]:
        return {"type": "constant", "value": float(self.value)}


@dataclass(frozen=True, eq=False)
class OperatorNode(Node):
    """An operator applied to child expressions.

    Attributes:
        op: Registry name of the operator.
        operands: Child nodes; length must equal the operator's arity.
        params: Scalar parameters such as ``window``.
    """

    op: str
    operands: tuple[Node, ...]
    params: tuple[tuple[str, Any], ...] = ()

    def __post_init__(self) -> None:
        spec = get_operator(self.op)
        if len(self.operands) != spec.arity:
            raise ValueError(
                f"{self.op} expects {spec.arity} operand(s), "
                f"got {len(self.operands)}"
            )
        if spec.requires_window and "window" not in dict(self.params):
            raise ValueError(f"{self.op} requires a 'window' parameter")

    @property
    def spec(self):
        """The registered :class:`OperatorSpec`."""
        return get_operator(self.op)

    def param_dict(self) -> dict[str, Any]:
        """Parameters as a plain dict."""
        return dict(self.params)

    def to_string(self) -> str:
        parts = [child.to_string() for child in self.operands]
        parts.extend(f"{k}={v!r}" if isinstance(v, str) else f"{k}={v}"
                     for k, v in self.params)
        return f"{self.op}({', '.join(parts)})"

    @property
    def depth(self) -> int:
        return 1 + max((child.depth for child in self.operands), default=0)

    @property
    def lookback(self) -> int:
        """Total history consumed: this node's window plus the deepest child's.

        Windows compose additively — ``ts_mean(ts_delta(x, 5), 10)`` needs 15
        bars — so this is the conservative bound the validator needs.
        """
        own = 0
        params = self.param_dict()
        window = params.get("window")
        if isinstance(window, int):
            own = window
        return own + max((child.lookback for child in self.operands), default=0)

    def children(self) -> tuple[Node, ...]:
        return self.operands

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": "operator",
            "op": self.op,
            "operands": [child.to_dict() for child in self.operands],
            "params": dict(self.params),
        }


def node_from_dict(data: dict[str, Any]) -> Node:
    """Rebuild a node from :meth:`Node.to_dict` output.

    Args:
        data: Serialised node.

    Returns:
        The reconstructed node.

    Raises:
        ValueError: If the ``type`` field is unknown.
    """
    kind = data.get("type")
    if kind == "feature":
        return FeatureNode(data["name"], data.get("aggregation", "last"))
    if kind == "constant":
        return ConstantNode(float(data["value"]))
    if kind == "operator":
        return OperatorNode(
            op=data["op"],
            operands=tuple(node_from_dict(child) for child in data["operands"]),
            params=tuple(data.get("params", {}).items()),
        )
    raise ValueError(f"unknown node type: {kind!r}")


def to_json(node: Node) -> str:
    """Serialise a tree to JSON."""
    return json.dumps(node.to_dict(), sort_keys=True)


def from_json(payload: str) -> Node:
    """Deserialise a tree from JSON."""
    return node_from_dict(json.loads(payload))
