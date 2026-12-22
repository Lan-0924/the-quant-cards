"""AutoAlpha: hierarchical evolutionary alpha mining.

Implements the algorithm of Zhang et al. (arXiv:2002.08245), adapted to a
long/short crypto panel. Four mechanisms, each answering one failure mode of a
vanilla GA:

======================  =====================================================
Mechanism               Problem it solves
======================  =====================================================
Hierarchical structure  Effective alphas are sparse in a huge discrete space.
                        Build depth-by-depth, seeding level ``d+1`` from the
                        effective genes of level ``d``, because most effective
                        deep alphas contain an effective shallow *root gene*.
Warm start              Random initial populations are mostly worthless.
                        Oversample ``K x`` and keep the best ``1/K`` by fitness.
Replacement method      A dominant gene destroys diversity. Offspring compete
                        only with their own parents, so each gene keeps exactly
                        one copy in the population.
PCA-QD                  Repeated runs rediscover the same alphas. Reject any
                        candidate whose first-PC correlation with an already
                        recorded alpha exceeds the threshold.
======================  =====================================================

Fitness here is the mean cross-sectional rank IC against forward returns, which
is cheap enough to evaluate for every candidate; the expensive backtest runs only
on the survivors.
"""

from __future__ import annotations

import gc
import logging
import random
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from shared.evaluation.metrics import ic_summary, information_coefficient
from .ast_nodes import FeatureNode, Node, OperatorNode
from .executor import Executor, ExecutionError, check_health
from .pca_qd import DEFAULT_PCA_THRESHOLD, DiversityRecord
from .search_space import ExpressionGenerator, SearchSpace, enumerate_depth1

logger = logging.getLogger(__name__)

#: Canonical feature family mapping for diversity-aware search.
DEFAULT_FEATURE_FAMILIES: dict[str, str] = {
    # Price
    "close": "price",
    "open": "price",
    "high": "price",
    "low": "price",
    "mid_price": "price",
    "typical_price": "price",
    "weighted_close": "price",
    "ohlc4": "price",
    "simple_return": "price",
    "log_return": "return",
    # Volume / Liquidity
    "volume": "volume",
    "quote_volume": "liquidity",
    "dollar_volume": "liquidity",
    "adv": "liquidity",
    "quote_per_range": "market_depth",
    "volume_per_range": "market_depth",
    # Trade activity / Size
    "num_trades": "trade_activity",
    "trades_per_volume": "trade_frequency",
    "trades_per_quote": "trade_activity",
    "volume_per_trade": "base_trade_size",
    "average_trade_quote": "dollar_trade_size",
    "average_trade_size": "base_trade_size",
    "quote_per_trade": "dollar_trade_size",
    # Flow / Taker
    "taker_buy_base": "flow",
    "taker_buy_quote": "flow",
    "taker_sell_base": "flow",
    "taker_sell_quote": "flow",
    "taker_buy_ratio": "flow",
    "taker_sell_ratio": "flow",
    "buy_quote_ratio": "flow",
    "sell_quote_ratio": "flow",
    "order_imbalance": "flow",
    "quote_imbalance": "flow",
    "buy_sell_ratio": "flow",
    # Volatility / Range
    "true_range": "volatility",
    "candle_range": "volatility",
    "candle_body": "volatility",
    "intrabar_volatility": "volatility",
    "body_volatility": "volatility",
    # Candlestick Morphology & Shape
    "body_ratio": "candle_body",
    "upper_shadow_ratio": "upper_shadow",
    "lower_shadow_ratio": "lower_shadow",
    # Microstructure
    "vwap": "microstructure",
}


def get_node_family(node: Node, family_map: dict[str, str] | None = None) -> str:
    """Return the primary feature family of a node."""
    mapping = family_map if family_map is not None else DEFAULT_FEATURE_FAMILIES
    feats = node.features()
    if not feats:
        return "other"
    return mapping.get(feats[0], "other")


@dataclass(slots=True)
class Candidate:
    """An evaluated expression.

    Attributes:
        node: The expression tree.
        fitness: Mean rank IC, sign-normalised to be non-negative.
        ic: Raw mean IC before sign normalisation.
        ic_ir: IC information ratio.
        t_stat: IC t-statistic.
        sign: ``+1`` or ``-1``; the multiplier that makes the alpha's IC
            positive. Following the paper, an alpha with negative IC is simply
            negated rather than discarded.
        observations: Number of valid IC timestamps.
    """

    node: Node
    fitness: float
    ic: float = float("nan")
    ic_ir: float = float("nan")
    t_stat: float = float("nan")
    sign: float = 1.0
    observations: int = 0

    @property
    def alpha_id(self) -> str:
        """Identity of the underlying expression."""
        return self.node.alpha_id()

    @property
    def expression(self) -> str:
        """Canonical expression string."""
        return self.node.to_string()


@dataclass(frozen=True, slots=True)
class AutoAlphaConfig:
    """AutoAlpha hyperparameters.

    Attributes:
        max_depth: Deepest tree the hierarchy builds.
        population_size: Individuals per depth level.
        generations: Reproduction rounds per depth level.
        warm_start_k: Oversampling factor ``K``; the initial population keeps the
            top ``1/K`` of ``K x population_size`` draws.
        gene_pool_size: Effective genes carried from one depth to the next.
        min_fitness: Minimum IC for a candidate to enter the gene pool or record.
        pca_threshold: PCA-similarity above which a candidate is redundant.
        min_observations: Minimum valid IC timestamps for a usable candidate.
        depth1_limit: Cap on the depth-1 enumeration.
        seed: RNG seed.
        max_nan_ratio: Health gate on the evaluated panel.
        max_genes_per_family: Maximum genes allowed from any single feature family
            in the gene pool. None leaves selection unconstrained (pure fitness-greedy).
        feature_families: Optional override mapping from feature name to family name.
    """

    max_depth: int = 3
    population_size: int = 40
    generations: int = 12
    warm_start_k: int = 4
    gene_pool_size: int = 30
    min_fitness: float = 0.01
    pca_threshold: float = DEFAULT_PCA_THRESHOLD
    min_observations: int = 200
    depth1_limit: int = 4000
    seed: int = 0
    max_nan_ratio: float = 0.5
    max_genes_per_family: int | None = None
    feature_families: dict[str, str] | None = None

    def __post_init__(self) -> None:
        if self.warm_start_k < 1:
            raise ValueError(f"warm_start_k must be >= 1, got {self.warm_start_k}")
        if self.population_size < 2:
            raise ValueError("population_size must be >= 2 for crossover")
        if self.max_depth < 1:
            raise ValueError(f"max_depth must be >= 1, got {self.max_depth}")
        if self.max_genes_per_family is not None and self.max_genes_per_family < 1:
            raise ValueError(
                f"max_genes_per_family must be >= 1, got {self.max_genes_per_family}"
            )


@dataclass(slots=True)
class SearchReport:
    """Summary of a completed search.

    Attributes:
        proposed: Expressions generated.
        evaluated: Expressions successfully evaluated.
        rejected: Rejection counts by reason — the shape of this dict is what
            tells you whether a search space is badly configured.
        accepted: Alphas admitted to the record.
        by_depth: Accepted count per depth level.
    """

    proposed: int = 0
    evaluated: int = 0
    rejected: dict[str, int] = field(default_factory=dict)
    accepted: int = 0
    by_depth: dict[int, int] = field(default_factory=dict)

    def reject(self, reason: str) -> None:
        """Increment a rejection counter."""
        self.rejected[reason] = self.rejected.get(reason, 0) + 1

    def to_dict(self) -> dict[str, object]:
        """Plain-dict view for persistence."""
        return {
            "proposed": self.proposed,
            "evaluated": self.evaluated,
            "accepted": self.accepted,
            "rejected": dict(self.rejected),
            "by_depth": dict(self.by_depth),
        }


class AutoAlpha:
    """Hierarchical evolutionary alpha miner.

    Args:
        executor: Evaluates expression trees.
        forward_return: Forward-return panel used as the fitness target.
        space: Search space.
        config: Hyperparameters.
    """

    def __init__(
        self,
        executor: Executor,
        forward_return: pd.DataFrame,
        space: SearchSpace,
        config: AutoAlphaConfig | None = None,
        *,
        coverage_reference: pd.DataFrame | None = None,
    ) -> None:
        self.executor = executor
        self.forward_return = forward_return
        self.space = space
        self.config = config or AutoAlphaConfig()
        # Defines which cells could legitimately hold a value, so the NaN health
        # gate measures data the expression destroyed rather than the structural
        # sparsity of a dynamic universe. Defaults to the forward-return panel,
        # which is exactly the set of cells an alpha can be scored on.
        self.coverage_reference = (
            coverage_reference if coverage_reference is not None else forward_return
        )
        self.rng = random.Random(self.config.seed)
        self.generator = ExpressionGenerator(space, seed=self.config.seed)
        self.record = DiversityRecord(threshold=self.config.pca_threshold)
        self.report = SearchReport()

        self.accepted: list[Candidate] = []
        self.gene_pool: list[Node] = []
        self._fitness_cache: dict[str, Candidate | None] = {}
        self._panels: dict[str, pd.DataFrame] = {}

    # -- fitness --------------------------------------------------------

    def evaluate(self, node: Node) -> Candidate | None:
        """Evaluate a tree and score it, or return ``None`` if unusable.

        Results are memoised by canonical string, so the same expression is never
        evaluated twice within a run.
        """
        key = node.to_string()
        if key in self._fitness_cache:
            return self._fitness_cache[key]

        self.report.proposed += 1
        candidate: Candidate | None = None
        try:
            panel = self.executor.evaluate(node)
        except ExecutionError:
            self.report.reject("execution_error")
            self._fitness_cache[key] = None
            return None

        health = check_health(
            panel,
            warmup=min(node.lookback, len(panel) - 1),
            max_nan_ratio=self.config.max_nan_ratio,
            reference=self.coverage_reference,
        )
        if not health.healthy:
            self.report.reject(f"unhealthy:{health.reason}")
            self._fitness_cache[key] = None
            return None

        ic_series = information_coefficient(panel, self.forward_return)
        observations = int(ic_series.notna().sum())
        if observations < self.config.min_observations:
            self.report.reject("insufficient_observations")
            self._fitness_cache[key] = None
            return None

        mean_ic, ir, t_stat = ic_summary(ic_series)
        if not np.isfinite(mean_ic):
            self.report.reject("ic_undefined")
            self._fitness_cache[key] = None
            return None

        # WLOG IC >= 0: negate any alpha with negative IC (paper, footnote 4).
        sign = 1.0 if mean_ic >= 0 else -1.0
        candidate = Candidate(
            node=node,
            fitness=abs(mean_ic),
            ic=mean_ic,
            ic_ir=ir,
            t_stat=t_stat,
            sign=sign,
            observations=observations,
        )
        self.report.evaluated += 1
        self._fitness_cache[key] = candidate
        return candidate

    def _panel_for(self, candidate: Candidate) -> pd.DataFrame:
        key = candidate.node.to_string()
        panel = self._panels.get(key)
        if panel is None:
            panel = self.executor.evaluate(candidate.node)
            self._panels[key] = panel
        return panel

    # -- record ---------------------------------------------------------

    def try_accept(self, candidate: Candidate) -> bool:
        """Admit a candidate to the record if it is good and non-redundant.

        This is the PCA-QD gate: quality first (``fitness >= min_fitness``), then
        diversity against everything already accepted.

        Returns:
            True when the candidate was admitted.
        """
        if candidate.fitness < self.config.min_fitness:
            self.report.reject("low_fitness")
            return False

        panel = self._panel_for(candidate)
        signature = DiversityRecord.signature(panel, seed=self.config.seed)
        redundant, similarity = self.record.is_redundant(signature)
        if redundant:
            self.report.reject("redundant")
            logger.debug(
                "rejected %s (pca_sim=%.3f)", candidate.expression, similarity
            )
            return False

        self.record.add(candidate.alpha_id, signature)
        self.accepted.append(candidate)
        self.report.accepted += 1
        depth = candidate.node.depth
        self.report.by_depth[depth] = self.report.by_depth.get(depth, 0) + 1
        logger.info(
            "accepted depth=%d ic=%.4f ir=%.3f %s",
            depth,
            candidate.ic,
            candidate.ic_ir,
            candidate.expression,
        )
        return True

    # -- GA mechanics ---------------------------------------------------

    def _warm_start(self, depth: int) -> list[Candidate]:
        """Initial population for ``depth`` via the warm-start method.

        Draws ``K x population_size`` individuals and keeps the top ``1/K`` by
        fitness. This raises average initial fitness and filters out genes that
        are useless for building deeper alphas.
        """
        target = self.config.population_size
        draws = target * self.config.warm_start_k
        pool: list[Candidate] = []

        for _ in range(draws):
            if depth > 1 and self.gene_pool:
                node = self.generator.generate_from_genes(self.gene_pool, depth)
            else:
                node = self.generator.generate(depth)
            candidate = self.evaluate(node)
            if candidate is not None:
                pool.append(candidate)

        pool.sort(key=lambda c: c.fitness, reverse=True)
        return pool[:target]

    def _crossover(self, left: Node, right: Node) -> tuple[Node, Node]:
        """Swap one same-depth subtree between two parents.

        Restricting the swap to equal-depth subtrees keeps tree depth constant, so
        depth is controlled solely by the hierarchical outer loop.
        """
        if not isinstance(left, OperatorNode) or not isinstance(right, OperatorNode):
            return left, right

        left_nodes = [n for n in left.walk() if isinstance(n, OperatorNode)]
        right_nodes = [n for n in right.walk() if isinstance(n, OperatorNode)]

        depths = {n.depth for n in left_nodes} & {n.depth for n in right_nodes}
        if not depths:
            return left, right
        depth = self.rng.choice(sorted(depths))

        left_pick = self.rng.choice([n for n in left_nodes if n.depth == depth])
        right_pick = self.rng.choice([n for n in right_nodes if n.depth == depth])

        return (
            _replace_subtree(left, left_pick, right_pick),
            _replace_subtree(right, right_pick, left_pick),
        )

    def _mutate(self, node: Node) -> Node:
        """Randomly perturb a window parameter or a feature leaf.

        The paper does not specify its mutation operators; these two are the
        minimal set that explores the parameter and feature axes without changing
        tree shape (which would break the depth invariant).
        """
        operators = [n for n in node.walk() if isinstance(n, OperatorNode)]
        leaves = [n for n in node.walk() if isinstance(n, FeatureNode)]

        windowed = [n for n in operators if "window" in n.param_dict()]
        if windowed and (not leaves or self.rng.random() < 0.5):
            target = self.rng.choice(windowed)
            params = dict(target.params)
            params["window"] = self.rng.choice(self.space.windows)
            replacement = OperatorNode(
                op=target.op,
                operands=target.operands,
                params=tuple(params.items()),
            )
            return _replace_subtree(node, target, replacement)

        if leaves:
            target = self.rng.choice(leaves)
            replacement = FeatureNode(
                self.rng.choice(self.space.features),
                self.rng.choice(self.space.aggregations),
            )
            return _replace_subtree(node, target, replacement)

        return node

    def _reproduce(self, population: list[Candidate]) -> list[Candidate]:
        """One reproduction round using the replacement method.

        Parents are paired at random; their two offspring replace them only if
        ``max(fitness(children)) > max(fitness(parents))``. Because a pair is
        replaced by its own offspring, no gene can multiply across the population
        and premature convergence is avoided.
        """
        if len(population) < 2:
            return population

        order = list(range(len(population)))
        self.rng.shuffle(order)

        for i in range(0, len(order) - 1, 2):
            a, b = order[i], order[i + 1]
            parent_a, parent_b = population[a], population[b]

            child_a_node, child_b_node = self._crossover(
                parent_a.node, parent_b.node
            )
            if self.rng.random() < 0.3:
                child_a_node = self._mutate(child_a_node)
            if self.rng.random() < 0.3:
                child_b_node = self._mutate(child_b_node)

            children = [
                c
                for c in (self.evaluate(child_a_node), self.evaluate(child_b_node))
                if c is not None
            ]
            if not children:
                continue

            best_child = max(children, key=lambda c: c.fitness)
            best_parent = max(parent_a.fitness, parent_b.fitness)

            if best_child.fitness > best_parent:
                # Offspring beat their parents: try the record, then replace.
                for child in children:
                    if child.fitness > best_parent:
                        self.try_accept(child)
                population[a] = children[0]
                population[b] = children[-1] if len(children) > 1 else children[0]

        return population

    def _update_gene_pool(self, population: list[Candidate]) -> None:
        """Carry the best distinct genes of this level into the next.

        These become the root genes of the next depth — the mechanism that makes
        the search local to already-effective formulas.

        When family-based diversity is configured (max_genes_per_family is set),
        it prevents any single feature family from dominating the gene pool,
        ensuring depth-2+ warm-start explores diverse feature combinations while
        still prioritizing the highest-fitness genes within each family.
        """
        ranked = sorted(
            population,
            key=lambda c: (c.fitness, c.node.to_string()),
            reverse=True,
        )
        seen: set[str] = set()
        valid = [
            c for c in ranked
            if c.fitness >= self.config.min_fitness
        ]
        unique_candidates: list[Candidate] = []
        for c in valid:
            key = c.node.to_string()
            if key not in seen:
                seen.add(key)
                unique_candidates.append(c)

        if self.config.max_genes_per_family is None:
            self.gene_pool = [
                c.node for c in unique_candidates[: self.config.gene_pool_size]
            ]
        else:
            family_map = self.config.feature_families or DEFAULT_FEATURE_FAMILIES
            max_per_family = self.config.max_genes_per_family

            by_family: dict[str, list[Candidate]] = {}
            for c in unique_candidates:
                fam = get_node_family(c.node, family_map)
                by_family.setdefault(fam, []).append(c)

            genes: list[Node] = []
            family_counts: dict[str, int] = {fam: 0 for fam in by_family}
            selected_keys: set[str] = set()

            sorted_families = sorted(
                by_family.keys(),
                key=lambda fam: by_family[fam][0].fitness if by_family[fam] else -1.0,
                reverse=True,
            )

            changed = True
            while changed and len(genes) < self.config.gene_pool_size:
                changed = False
                for fam in sorted_families:
                    if len(genes) >= self.config.gene_pool_size:
                        break
                    if family_counts[fam] >= max_per_family:
                        continue
                    for c in by_family[fam]:
                        ckey = c.node.to_string()
                        if ckey not in selected_keys:
                            selected_keys.add(ckey)
                            genes.append(c.node)
                            family_counts[fam] += 1
                            changed = True
                            break

            # Backfill with remaining highest-fitness candidates if pool has capacity
            if len(genes) < self.config.gene_pool_size:
                for c in unique_candidates:
                    ckey = c.node.to_string()
                    if ckey not in selected_keys:
                        selected_keys.add(ckey)
                        genes.append(c.node)
                        if len(genes) >= self.config.gene_pool_size:
                            break

            self.gene_pool = genes

        # Log gene pool diversity breakdown
        family_map = self.config.feature_families or DEFAULT_FEATURE_FAMILIES
        pool_family_counts: dict[str, int] = {}
        for g in self.gene_pool:
            fam = get_node_family(g, family_map)
            pool_family_counts[fam] = pool_family_counts.get(fam, 0) + 1
        logger.info(
            "gene pool composition (%d genes): %s",
            len(self.gene_pool),
            dict(sorted(pool_family_counts.items())),
        )

    # -- driver ---------------------------------------------------------

    def run(self) -> list[Candidate]:
        """Execute the full hierarchical search.

        Returns:
            Accepted candidates, sorted by fitness descending.
        """
        config = self.config

        # Depth 1: enumerate rather than sample — the space is small enough, and
        # a complete bootstrap gives the hierarchy a reliable gene pool.
        depth1 = enumerate_depth1(self.space, limit=config.depth1_limit)
        logger.info("depth 1: evaluating %d enumerated expressions", len(depth1))
        scored: list[Candidate] = []
        for position, node in enumerate(depth1, 1):
            candidate = self.evaluate(node)
            if candidate is not None:
                scored.append(candidate)
            if position % 200 == 0:
                gc.collect()
                logger.info(
                    "  depth 1 progress %d/%d, %d usable",
                    position,
                    len(depth1),
                    len(scored),
                )
        scored.sort(key=lambda c: c.fitness, reverse=True)

        for candidate in scored[: config.population_size]:
            self.try_accept(candidate)

        # Log candidate diversity across features and families
        family_map = config.feature_families or DEFAULT_FEATURE_FAMILIES
        d1_feat_counts: dict[str, int] = {}
        d1_fam_counts: dict[str, int] = {}
        for c in scored:
            for feat in c.node.features():
                d1_feat_counts[feat] = d1_feat_counts.get(feat, 0) + 1
                fam = family_map.get(feat, "other")
                d1_fam_counts[fam] = d1_fam_counts.get(fam, 0) + 1

        logger.info(
            "depth 1 evaluated feature usage: %s",
            dict(sorted(d1_feat_counts.items())),
        )
        logger.info(
            "depth 1 evaluated family usage: %s",
            dict(sorted(d1_fam_counts.items())),
        )

        self._update_gene_pool(scored)
        logger.info(
            "depth 1 done: %d evaluated, %d accepted, gene pool %d",
            len(scored),
            self.report.accepted,
            len(self.gene_pool),
        )

        self.executor.clear_cache()
        gc.collect()

        # Depth 2..max: evolve, seeded by the previous level's genes.
        for depth in range(2, config.max_depth + 1):
            self.executor.clear_cache()
            gc.collect()
            logger.info("depth %d: warm start", depth)
            population = self._warm_start(depth)
            if len(population) < 2:
                logger.warning("depth %d: population too small, stopping", depth)
                break

            for generation in range(config.generations):
                population = self._reproduce(population)
                gc.collect()
                best = max((c.fitness for c in population), default=float("nan"))
                logger.debug(
                    "depth %d gen %d: best fitness %.4f", depth, generation, best
                )

            # Admit surviving non-redundant candidates at the end of depth evolution.
            # Evolved offspring already accepted during reproduction have priority;
            # any surviving seeds or unadmitted candidates are tested in fitness order.
            recorded_ids = set(self.record.ids())
            for candidate in sorted(population, key=lambda c: c.fitness, reverse=True):
                if candidate.alpha_id not in recorded_ids:
                    if self.try_accept(candidate):
                        recorded_ids.add(candidate.alpha_id)

            self._update_gene_pool(population)
            logger.info(
                "depth %d done: %d accepted total, gene pool %d",
                depth,
                self.report.accepted,
                len(self.gene_pool),
            )

        self.accepted.sort(key=lambda c: c.fitness, reverse=True)
        return self.accepted

    def panel(self, candidate: Candidate) -> pd.DataFrame:
        """Sign-corrected value panel for an accepted candidate.

        The stored expression is scored on ``|IC|``, so the tradeable signal is
        the panel multiplied by :attr:`Candidate.sign`.
        """
        return self._panel_for(candidate) * candidate.sign


def _replace_subtree(root: Node, target: Node, replacement: Node) -> Node:
    """Return a copy of ``root`` with the first occurrence of ``target`` replaced.

    Matching is by canonical string (structural identity), so an equivalent
    subtree anywhere in the tree is a valid match — which is the intended
    semantics for crossover.
    """
    if root is target or root.to_string() == target.to_string():
        return replacement
    if isinstance(root, OperatorNode):
        new_operands = tuple(
            _replace_subtree(child, target, replacement) for child in root.operands
        )
        if new_operands == root.operands:
            return root
        return OperatorNode(op=root.op, operands=new_operands, params=root.params)
    return root
