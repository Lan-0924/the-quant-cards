"""Search-space definition and random expression generation.

The search space is the set of trees the generator may build: which features,
aggregations, operators, windows and depths are permitted. Keeping it explicit and
config-driven is what lets the same engine run a narrow, hypothesis-driven sweep
or a wide exploratory search.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from ..operators.registry import get_operator, list_operator_names
from .ast_nodes import ConstantNode, FeatureNode, Node, OperatorNode

#: Operators excluded from search by default.
#:
#: - ``equal`` needs exact float equality, meaningless on continuous features.
#: - ``power``/``exp``/``square`` explode scale and mostly produce unusable
#:   panels; ``signed_log1p`` and ``signed_sqrt`` cover compression safely.
#: - ``ts_backfill`` is data hygiene, not signal.
#: - ``logical_*`` need boolean operands, which random generation rarely supplies.
DEFAULT_EXCLUDED: frozenset[str] = frozenset(
    {
        "equal",
        "power",
        "exp",
        "square",
        "clip",
        "ts_backfill",
        "logical_and",
        "logical_or",
        "logical_not",
        "where",
        "div",
    }
)


@dataclass(frozen=True, slots=True)
class SearchSpace:
    """Declarative description of the expression space.

    Attributes:
        features: Feature names available as leaves.
        aggregations: Aggregation methods available on feature leaves.
        operators: Operator registry names the search may use.
        windows: Candidate window values for rolling operators.
        constants: Candidate scalar constants; empty disables constant leaves.
        max_depth: Maximum tree depth.
        constant_probability: Chance a leaf slot becomes a constant instead of a
            feature.
    """

    features: tuple[str, ...]
    aggregations: tuple[str, ...] = ("last", "mean")
    operators: tuple[str, ...] = ()
    windows: tuple[int, ...] = (2, 3, 5, 8, 12, 24, 48, 72, 120, 240)
    constants: tuple[float, ...] = ()
    max_depth: int = 3
    constant_probability: float = 0.0

    def __post_init__(self) -> None:
        if not self.features:
            raise ValueError("search space needs at least one feature")
        if self.max_depth < 1:
            raise ValueError(f"max_depth must be >= 1, got {self.max_depth}")
        for name in self.operators:
            get_operator(name)  # raises KeyError if unknown

    @classmethod
    def default(
        cls,
        features: tuple[str, ...],
        *,
        aggregations: tuple[str, ...] = ("last", "mean"),
        max_depth: int = 3,
        excluded: frozenset[str] = DEFAULT_EXCLUDED,
    ) -> "SearchSpace":
        """Build a space over all registered operators minus ``excluded``."""
        operators = tuple(n for n in list_operator_names() if n not in excluded)
        return cls(
            features=features,
            aggregations=aggregations,
            operators=operators,
            max_depth=max_depth,
        )

    def unary_operators(self) -> tuple[str, ...]:
        """Operator names with arity 1."""
        return tuple(n for n in self.operators if get_operator(n).arity == 1)

    def binary_operators(self) -> tuple[str, ...]:
        """Operator names with arity 2."""
        return tuple(n for n in self.operators if get_operator(n).arity == 2)


class ExpressionGenerator:
    """Random expression builder over a :class:`SearchSpace`.

    Deterministic given a seed, so a research run is reproducible.

    Args:
        space: The search space.
        seed: RNG seed.
    """

    def __init__(self, space: SearchSpace, seed: int = 0) -> None:
        self.space = space
        self.rng = random.Random(seed)

    def leaf(self) -> Node:
        """Sample a leaf node."""
        space = self.space
        if space.constants and self.rng.random() < space.constant_probability:
            return ConstantNode(self.rng.choice(space.constants))
        return FeatureNode(
            self.rng.choice(space.features),
            self.rng.choice(space.aggregations),
        )

    def params_for(self, op: str) -> tuple[tuple[str, object], ...]:
        """Sample scalar parameters for ``op``."""
        spec = get_operator(op)
        params: list[tuple[str, object]] = []
        if spec.requires_window:
            params.append(("window", self.rng.choice(self.space.windows)))
        return tuple(params)

    def generate(self, depth: int | None = None) -> Node:
        """Generate a random expression of exactly ``depth`` operator levels.

        Args:
            depth: Target depth; defaults to a uniform draw up to ``max_depth``.

        Returns:
            The generated tree.

        Raises:
            ValueError: If the space has no usable operators.
        """
        if depth is None:
            depth = self.rng.randint(1, self.space.max_depth)
        if depth < 1:
            return self.leaf()

        candidates = self.space.operators
        if not candidates:
            raise ValueError("search space has no operators")

        op = self.rng.choice(candidates)
        spec = get_operator(op)
        operands = tuple(self.generate(depth - 1) for _ in range(spec.arity))
        return OperatorNode(op=op, operands=operands, params=self.params_for(op))

    def generate_from_genes(self, genes: list[Node], depth: int) -> Node:
        """Build a tree of ``depth`` whose root children are drawn from ``genes``.

        This is the hierarchical seeding step from AutoAlpha: to search near
        effective depth-``d`` alphas, attach them directly to a new root operator
        so they become *root genes* of a depth-``d+1`` alpha.

        Args:
            genes: Pool of effective subtrees.
            depth: Target depth of the returned tree.

        Returns:
            A tree whose root operands come from ``genes`` where possible.
        """
        candidates = self.space.operators
        if not candidates:
            raise ValueError("search space has no operators")
        op = self.rng.choice(candidates)
        spec = get_operator(op)

        operands: list[Node] = []
        for _ in range(spec.arity):
            usable = [g for g in genes if g.depth == depth - 1]
            if usable and self.rng.random() < 0.8:
                operands.append(self.rng.choice(usable))
            else:
                operands.append(self.generate(depth - 1))

        return OperatorNode(
            op=op, operands=tuple(operands), params=self.params_for(op)
        )


def enumerate_depth1(space: SearchSpace, *, limit: int | None = None) -> list[Node]:
    """Enumerate depth-1 expressions: one operator over feature leaves.

    AutoAlpha bootstraps from a full enumeration of depth-1 alphas, whose
    effective members become the initial gene pool.

    Every configured aggregation is enumerated: for each operator the search
    sweeps ``features x aggregations x windows`` (unary) or
    ``feature-pairs x aggregations x windows`` (binary).  Binary operators
    use the same aggregation for both operands so the pairing is conceptually
    ``{(f_left, agg), (f_right, agg)} x windows``.

    Args:
        space: The search space.
        limit: Optional cap on the number of returned expressions.

    Returns:
        List of depth-1 trees.
    """
    trees: list[Node] = []

    for op in space.unary_operators():
        spec = get_operator(op)
        windows = space.windows if spec.requires_window else (None,)
        for feature in space.features:
            for aggregation in space.aggregations:
                for window in windows:
                    params = (("window", window),) if window is not None else ()
                    trees.append(
                        OperatorNode(
                            op=op,
                            operands=(FeatureNode(feature, aggregation),),
                            params=params,
                        )
                    )

    for op in space.binary_operators():
        spec = get_operator(op)
        windows = space.windows if spec.requires_window else (None,)
        for aggregation in space.aggregations:
            for i, left in enumerate(space.features):
                for right in space.features[i + 1 :]:
                    for window in windows:
                        params = (("window", window),) if window is not None else ()
                        trees.append(
                            OperatorNode(
                                op=op,
                                operands=(
                                    FeatureNode(left, aggregation),
                                    FeatureNode(right, aggregation),
                                ),
                                params=params,
                            )
                        )

    if limit is not None and len(trees) > limit:
        return trees[:limit]
    return trees
