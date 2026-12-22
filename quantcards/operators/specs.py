"""Operator metadata types.

Defines the typed specification attached to every registered operator. The
Alpha Expression Engine inspects these specs to build type-correct expression
trees and to reason about temporal footprint (look-ahead validation).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Final, Literal, get_args

# --------------------------------------------------------------------------
# Enumerations (Literal types keep them checkable without an Enum import
# everywhere, and keep the registry serialisable to plain JSON).
# --------------------------------------------------------------------------

Category = Literal[
    "MATHEMATICAL",
    "CROSS_SECTIONAL",
    "TIME_SERIES",
    "STATISTICAL",
    "LOGICAL",
]

Axis = Literal[
    "ELEMENTWISE",
    "CROSS_SECTION",
    "TIME_SERIES",
    "MIXED",
]

SignBehavior = Literal[
    "PRESERVE",
    "INVERT",
    "DESTROY",
    "INPUT_DEPENDENT",
    "NOT_APPLICABLE",
]

CATEGORIES: Final[tuple[str, ...]] = get_args(Category)
AXES: Final[tuple[str, ...]] = get_args(Axis)
SIGN_BEHAVIORS: Final[tuple[str, ...]] = get_args(SignBehavior)


@dataclass(frozen=True, slots=True)
class OperatorSpec:
    """Immutable description of a single operator.

    Attributes:
        name: Registry name. This is the token used in expression strings and
            is therefore part of an alpha's persistent identity.
        category: Coarse grouping, one of :data:`CATEGORIES`.
        function: The callable implementing the operator.
        arity: Number of *matrix* operands (scalar parameters such as ``window``
            are not counted).
        axis: Which axis the operator moves along, one of :data:`AXES`.
        requires_window: True when the operator takes a ``window`` parameter.
        sign_behavior: How the operator transforms long/short direction. Metadata
            only — never used to auto-reject an expression.
        description: One-line human summary.
        param_names: Names of the scalar (non-matrix) parameters, in positional
            order. Lets the search module know what it must sample.
        returns_boolean: True when the output encodes 1.0/0.0/NaN truth values
            (see spec addendum A1) rather than a continuous score.
    """

    name: str
    category: Category
    function: Callable
    arity: int
    axis: Axis
    requires_window: bool = False
    sign_behavior: SignBehavior = "NOT_APPLICABLE"
    description: str = ""
    param_names: tuple[str, ...] = field(default_factory=tuple)
    returns_boolean: bool = False

    def __post_init__(self) -> None:
        if not self.name or not self.name.isidentifier():
            raise ValueError(f"operator name must be an identifier, got {self.name!r}")
        if self.category not in CATEGORIES:
            raise ValueError(
                f"{self.name}: category must be one of {CATEGORIES}, "
                f"got {self.category!r}"
            )
        if self.axis not in AXES:
            raise ValueError(
                f"{self.name}: axis must be one of {AXES}, got {self.axis!r}"
            )
        if self.sign_behavior not in SIGN_BEHAVIORS:
            raise ValueError(
                f"{self.name}: sign_behavior must be one of {SIGN_BEHAVIORS}, "
                f"got {self.sign_behavior!r}"
            )
        if not isinstance(self.arity, int) or isinstance(self.arity, bool):
            raise TypeError(f"{self.name}: arity must be an int, got {self.arity!r}")
        if self.arity < 1:
            raise ValueError(f"{self.name}: arity must be >= 1, got {self.arity}")
        if not callable(self.function):
            raise TypeError(f"{self.name}: function must be callable")
        if self.requires_window and "window" not in self.param_names:
            raise ValueError(
                f"{self.name}: requires_window=True but 'window' is not in "
                f"param_names={self.param_names}"
            )

    def to_dict(self) -> dict[str, object]:
        """JSON-serialisable view (excludes the callable)."""
        return {
            "name": self.name,
            "category": self.category,
            "arity": self.arity,
            "axis": self.axis,
            "requires_window": self.requires_window,
            "sign_behavior": self.sign_behavior,
            "description": self.description,
            "param_names": list(self.param_names),
            "returns_boolean": self.returns_boolean,
        }
