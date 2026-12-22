"""Studio expression AST. Every node carries its source span ``[start, end)`` (character
offsets into the ASCII source), so diagnostics can point at the exact text."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterator, Union

Span = tuple[int, int]


@dataclass(slots=True)
class FieldRef:
    name: str
    aggregation: str | None  # None = not written; resolves to "last"
    span: Span
    name_span: Span
    agg_span: Span | None = None

    @property
    def resolved_aggregation(self) -> str:
        return self.aggregation or "last"


@dataclass(slots=True)
class Number:
    value: float
    is_int: bool
    text: str
    span: Span


@dataclass(slots=True)
class Kwarg:
    name: str
    value: "Expr"
    span: Span
    name_span: Span


@dataclass(slots=True)
class Call:
    name: str
    args: list["Expr"]
    kwargs: list[Kwarg]
    span: Span
    name_span: Span
    # Spans of positional args that appeared after a keyword (reported by the validator).
    misplaced: list[Span] = field(default_factory=list)


Expr = Union[FieldRef, Number, Call]


def walk(node: Expr) -> Iterator[Expr]:
    """Pre-order traversal of operand nodes (keyword values are not operands)."""
    yield node
    if isinstance(node, Call):
        for child in node.args:
            yield from walk(child)


def depth(node: Expr) -> int:
    """Operator depth; leaves are 0 (same convention as the QuantCard ``Node.depth``)."""
    if isinstance(node, Call):
        return 1 + max((depth(c) for c in node.args), default=0)
    return 0
