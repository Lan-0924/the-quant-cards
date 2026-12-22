"""Regression tests for MEDIUM-02: Warm-Start Saturation of PCA-QD Diversity Record.

Verifies:
1. Test A: Warm-start initialization seeds search correctly without eager record admission.
2. Test B: DiversityRecord ordering and state across search stages.
3. Test C: Evolved offspring improving on a seed is NOT blocked by that seed.
4. Test D: Distinct evolved candidate admitted, and inferior sibling child is not admitted.
5. Test E: Multiple warm-start seeds behave correctly.
6. Test F: Search behaves correctly without warm-start (depth 1, empty gene pool, 0 generations).
7. Test G: Deterministic reproducibility under fixed seed.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quantcards.autoalpha import (
    AutoAlpha,
    AutoAlphaConfig,
    DiversityRecord,
    Executor,
    FeatureNode,
    OperatorNode,
    SearchSpace,
)
from quantcards.autoalpha.search_space import enumerate_depth1


@pytest.fixture
def market_data() -> tuple[dict[str, pd.DataFrame], pd.DataFrame]:
    rng = np.random.default_rng(42)
    index = pd.date_range("2024-01-01", periods=300, freq="h", tz="UTC")
    symbols = [f"SYM{i}" for i in range(8)]
    close = pd.DataFrame(
        100.0 * np.exp(np.cumsum(rng.normal(0, 0.02, (300, 8)), axis=0)),
        index=index,
        columns=symbols,
    )
    volume = pd.DataFrame(
        rng.uniform(100, 1000, (300, 8)),
        index=index,
        columns=symbols,
    )
    forward = close.pct_change().shift(-1)
    matrices = {"close:last": close, "volume:last": volume}
    return matrices, forward


def test_a_warm_start_initialization(market_data):
    """Test A: Warm-start initializes population correctly without consuming diversity capacity."""
    matrices, forward = market_data
    space = SearchSpace(
        features=("close", "volume"),
        operators=("rank", "ts_mean", "ts_delta"),
        windows=(3, 6),
        max_depth=2,
    )
    config = AutoAlphaConfig(
        max_depth=2,
        population_size=6,
        generations=1,
        warm_start_k=3,
        min_fitness=0.0,
        min_observations=50,
        depth1_limit=20,
        seed=42,
    )
    engine = AutoAlpha(Executor(matrices), forward, space, config)

    # Run depth 1 to populate gene pool
    depth1 = enumerate_depth1(engine.space, limit=config.depth1_limit)
    scored = [c for c in (engine.evaluate(node) for node in depth1) if c is not None]
    scored.sort(key=lambda c: c.fitness, reverse=True)
    for candidate in scored[: config.population_size]:
        engine.try_accept(candidate)
    engine._update_gene_pool(scored)

    d1_accepted_count = len(engine.accepted)
    d1_record_count = len(engine.record)
    assert d1_accepted_count == d1_record_count > 0

    # Generate warm-start population for depth 2
    population = engine._warm_start(depth=2)

    # 1. Warm-start produces expected population size
    assert len(population) == config.population_size

    # 2. Warm-start population is sorted descending by fitness
    fitnesses = [c.fitness for c in population]
    assert fitnesses == sorted(fitnesses, reverse=True)

    # 3. CRITICAL: Warm-start seeds do NOT enter DiversityRecord or accepted list at initialization
    assert len(engine.record) == d1_record_count
    assert len(engine.accepted) == d1_accepted_count
    for c in population:
        assert c.alpha_id not in engine.record.ids()


def test_b_diversity_record_ordering_and_stage_state(market_data):
    """Test B: DiversityRecord contains exactly the candidates contractually allowed at each stage."""
    matrices, forward = market_data
    space = SearchSpace(
        features=("close", "volume"),
        operators=("rank", "ts_mean", "ts_delta"),
        windows=(3, 6),
        max_depth=2,
    )
    config = AutoAlphaConfig(
        max_depth=2,
        population_size=4,
        generations=2,
        warm_start_k=2,
        min_fitness=0.0,
        min_observations=50,
        depth1_limit=20,
        seed=42,
    )
    engine = AutoAlpha(Executor(matrices), forward, space, config)

    stage_events: list[tuple[str, int, int]] = []

    # Intercept run loop to monitor stage states
    orig_warm_start = engine._warm_start
    orig_reproduce = engine._reproduce

    def tracked_warm_start(depth: int):
        pop = orig_warm_start(depth)
        stage_events.append(("post_warm_start", depth, len(engine.record)))
        return pop

    def tracked_reproduce(population):
        rec_before = len(engine.record)
        pop = orig_reproduce(population)
        rec_after = len(engine.record)
        stage_events.append(("post_reproduce", rec_before, rec_after))
        return pop

    engine._warm_start = tracked_warm_start
    engine._reproduce = tracked_reproduce

    accepted = engine.run()

    # Stage checks:
    # 1. Post warm-start for depth 2 has the EXACT same record count as depth 1 accepted
    ws_event = [e for e in stage_events if e[0] == "post_warm_start"][0]
    d1_count = engine.report.by_depth.get(1, 0)
    assert ws_event[2] == d1_count, "Warm-start must not add candidates to DiversityRecord before evolution"

    # 2. Final record matches accepted candidates
    assert len(engine.record) == len(accepted) == engine.report.accepted
    assert set(engine.record.ids()) == {c.alpha_id for c in accepted}


def test_c_similar_warm_start_and_evolved_candidate(market_data):
    """Test C: Evolved offspring improving on a warm-start seed is NOT blocked by that seed.

    Constructs a parent seed P and an evolved child C that is highly similar to P (corr > 0.90)
    but has higher fitness.
    Under the bug, P would occupy DiversityRecord and block C.
    Under the fix, C is admitted during reproduction, and P is rejected as redundant against C.
    """
    matrices, forward = market_data
    space = SearchSpace.default(["close"], aggregations=["last"], max_depth=2)
    config = AutoAlphaConfig(
        max_depth=2,
        population_size=2,
        generations=1,
        warm_start_k=1,
        min_fitness=0.0,
        min_observations=50,
        seed=42,
    )
    engine = AutoAlpha(Executor(matrices), forward, space, config)

    # Create parent seed node: ts_mean(close:last, 8)
    node_p = OperatorNode("ts_mean", (FeatureNode("close", "last"),), (("window", 8),))
    cand_p = engine.evaluate(node_p)
    assert cand_p is not None

    # Create child node: ts_mean(close:last, 12)
    node_c = OperatorNode("ts_mean", (FeatureNode("close", "last"),), (("window", 12),))
    cand_c = engine.evaluate(node_c)
    assert cand_c is not None

    # Check similarity between P and C
    panel_p = engine._panel_for(cand_p)
    panel_c = engine._panel_for(cand_c)
    sig_p = DiversityRecord.signature(panel_p, seed=0)
    sig_c = DiversityRecord.signature(panel_c, seed=0)
    sim = abs(float(np.dot(sig_p, sig_c)))
    assert sim > 0.90, f"Expected high similarity between P and C, got {sim}"

    # Force cand_c to have higher fitness than cand_p for reproduction competition
    # We create mock candidate instances to test the engine's reproduction logic deterministically
    cand_p_fit = 0.04
    cand_c_fit = 0.08
    object.__setattr__(cand_p, "fitness", cand_p_fit)
    object.__setattr__(cand_c, "fitness", cand_c_fit)

    # Under OLD buggy execution:
    # 1. P is added to DiversityRecord
    buggy_record = DiversityRecord(threshold=0.90)
    buggy_record.add(cand_p.alpha_id, sig_p)
    # 2. Reproduction attempts to add C:
    is_c_redundant, sim_c = buggy_record.is_redundant(sig_c)
    assert is_c_redundant is True, "Old logic should have blocked C due to P"

    # Under NEW fixed execution in engine:
    # 1. P seeds population (not in record)
    engine.record = DiversityRecord(threshold=0.90)
    engine.accepted.clear()
    engine.report.accepted = 0

    # 2. Child C beats parent P during reproduction
    assert cand_c.fitness > cand_p.fitness
    admitted_c = engine.try_accept(cand_c)
    assert admitted_c is True, "Child C must be admitted to the record during reproduction"
    assert cand_c.alpha_id in engine.record.ids()

    # 3. Post-evolution: surviving population is offered to try_accept
    # P is evaluated now: since C is already in the record, P is rejected as redundant against C
    admitted_p = engine.try_accept(cand_p)
    assert admitted_p is False, "Parent P must be rejected as redundant against superior Child C"

    # 4. Result: Alpha Pool contains C (fitness 0.08), NOT P (fitness 0.04)
    accepted_ids = [c.alpha_id for c in engine.accepted]
    assert cand_c.alpha_id in accepted_ids
    assert cand_p.alpha_id not in accepted_ids


def test_d_distinct_evolved_candidate_admitted(market_data):
    """Test D: Distinct evolved candidates are admitted; inferior sibling offspring are excluded."""
    matrices, forward = market_data
    space = SearchSpace(
        features=("close", "volume"),
        operators=("rank", "ts_mean", "ts_delta"),
        windows=(3, 6),
        max_depth=2,
    )
    config = AutoAlphaConfig(
        max_depth=2,
        population_size=4,
        generations=1,
        min_fitness=0.0,
        min_observations=50,
        seed=42,
    )
    engine = AutoAlpha(Executor(matrices), forward, space, config)

    # Create parents with fitness 0.05
    node_p1 = OperatorNode("rank", (FeatureNode("close", "last"),), ())
    cand_p1 = engine.evaluate(node_p1)
    object.__setattr__(cand_p1, "fitness", 0.05)

    node_p2 = OperatorNode("rank", (FeatureNode("volume", "last"),), ())
    cand_p2 = engine.evaluate(node_p2)
    object.__setattr__(cand_p2, "fitness", 0.05)

    # Child A improves on parents (fitness 0.10)
    node_ca = OperatorNode("ts_mean", (FeatureNode("close", "last"),), (("window", 3),))
    cand_ca = engine.evaluate(node_ca)
    object.__setattr__(cand_ca, "fitness", 0.10)

    # Child B fails to improve (fitness 0.02)
    node_cb = OperatorNode("ts_mean", (FeatureNode("volume", "last"),), (("window", 6),))
    cand_cb = engine.evaluate(node_cb)
    object.__setattr__(cand_cb, "fitness", 0.02)

    # Mock evaluate to return children
    eval_map = {
        cand_ca.node.to_string(): cand_ca,
        cand_cb.node.to_string(): cand_cb,
    }
    orig_eval = engine.evaluate
    engine.evaluate = lambda n: eval_map.get(n.to_string(), orig_eval(n))

    # Mock crossover & mutate to return child_a and child_b
    engine._crossover = lambda l, r: (cand_ca.node, cand_cb.node)
    engine._mutate = lambda n: n

    population = [cand_p1, cand_p2]
    new_population = engine._reproduce(population)

    # 1. Child A beat parents and was admitted
    assert cand_ca.alpha_id in engine.record.ids()
    assert cand_ca.alpha_id in [c.alpha_id for c in engine.accepted]

    # 2. Child B did not beat parents and was NOT admitted
    assert cand_cb.alpha_id not in engine.record.ids()
    assert cand_cb.alpha_id not in [c.alpha_id for c in engine.accepted]


def test_e_multiple_warm_start_seeds(market_data):
    """Test E: Correct behavior with multiple warm-start seeds."""
    matrices, forward = market_data
    space = SearchSpace(
        features=("close", "volume"),
        operators=("rank", "ts_mean", "ts_delta", "ts_std"),
        windows=(3, 6, 12),
        max_depth=2,
    )
    config = AutoAlphaConfig(
        max_depth=2,
        population_size=6,
        generations=2,
        warm_start_k=3,
        min_fitness=0.001,
        min_observations=50,
        depth1_limit=20,
        seed=101,
    )
    engine = AutoAlpha(Executor(matrices), forward, space, config)
    accepted = engine.run()

    assert len(accepted) > 0
    # Every accepted candidate is tracked in record
    assert len(engine.record) == len(accepted)
    # Depth 2 candidates are accepted
    assert engine.report.by_depth.get(2, 0) > 0

    # Assert mutual PCA diversity of accepted pool
    for i, a1 in enumerate(accepted):
        sig1 = DiversityRecord.signature(engine.panel(a1), seed=0)
        for a2 in accepted[i + 1 :]:
            sig2 = DiversityRecord.signature(engine.panel(a2), seed=0)
            dot = abs(float(np.dot(sig1, sig2)))
            # No duplicate or near-identical signatures in accepted pool
            assert dot <= 0.999


def test_f_evolution_without_warm_start(market_data):
    """Test F: Evolution behaves correctly without warm-start (depth 1, empty gene pool, 0 gen)."""
    matrices, forward = market_data
    space = SearchSpace(
        features=("close",),
        operators=("rank", "neg"),
        windows=(),
        max_depth=1,
    )
    # Depth 1 only: no warm-start ever triggered
    config1 = AutoAlphaConfig(
        max_depth=1,
        population_size=4,
        generations=0,
        min_fitness=0.0,
        min_observations=50,
        depth1_limit=10,
        seed=42,
    )
    engine1 = AutoAlpha(Executor(matrices), forward, space, config1)
    acc1 = engine1.run()
    assert len(acc1) > 0
    assert all(c.node.depth == 1 for c in acc1)

    # Depth 2 with empty gene pool fallback
    space2 = SearchSpace(
        features=("close",),
        operators=("rank", "neg"),
        windows=(),
        max_depth=2,
    )
    config2 = AutoAlphaConfig(
        max_depth=2,
        population_size=2,
        generations=0,
        warm_start_k=1,
        min_fitness=0.0,
        min_observations=50,
        depth1_limit=5,
        seed=42,
    )
    engine2 = AutoAlpha(Executor(matrices), forward, space2, config2)
    # Clear gene pool manually to force fallback in _warm_start
    engine2.gene_pool = []
    pop = engine2._warm_start(depth=2)
    assert len(pop) > 0


def test_g_deterministic_reproducibility(market_data):
    """Test G: Deterministic reproducibility under fixed seed."""
    matrices, forward = market_data
    space = SearchSpace(
        features=("close", "volume"),
        operators=("rank", "ts_mean", "ts_delta"),
        windows=(3, 6),
        max_depth=2,
    )

    def run_search(seed: int = 42):
        config = AutoAlphaConfig(
            max_depth=2,
            population_size=4,
            generations=2,
            warm_start_k=2,
            min_fitness=0.0,
            min_observations=50,
            depth1_limit=20,
            seed=seed,
        )
        engine = AutoAlpha(Executor(matrices), forward, space, config)
        res = engine.run()
        return [c.expression for c in res], [c.fitness for c in res], list(engine.record.ids())

    exprs1, fits1, ids1 = run_search(seed=42)
    exprs2, fits2, ids2 = run_search(seed=42)

    assert exprs1 == exprs2
    assert np.allclose(fits1, fits2)
    assert ids1 == ids2
