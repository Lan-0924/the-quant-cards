"""AutoAlpha AST, executor, PCA-QD and engine tests."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from quantcards.autoalpha import (
    AutoAlpha,
    AutoAlphaConfig,
    ConstantNode,
    DiversityRecord,
    ExecutionError,
    Executor,
    ExpressionGenerator,
    FeatureNode,
    OperatorNode,
    SearchSpace,
    check_health,
    enumerate_depth1,
    first_principal_component,
    from_json,
    is_diverse_group,
    to_json,
    true_similarity,
    validate_no_lookahead,
)


@pytest.fixture
def features() -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(17)
    index = pd.date_range("2024-01-01", periods=400, freq="h", tz="UTC")
    columns = ["A", "B", "C", "D", "E"]
    close = pd.DataFrame(
        100.0 * np.exp((rng.standard_normal((400, 5)) * 0.01).cumsum(axis=0)),
        index=index,
        columns=columns,
    )
    volume = pd.DataFrame(
        rng.lognormal(10.0, 1.0, size=(400, 5)), index=index, columns=columns
    )
    return {"close": close, "volume": volume}


@pytest.fixture
def forward(features) -> pd.DataFrame:
    close = features["close"]
    return close.shift(-1) / close - 1.0


# -- AST ----------------------------------------------------------------

def test_feature_node_string():
    assert FeatureNode("close", "last").to_string() == "close:last"


def test_constant_node_normalizes_format():
    assert ConstantNode(2).to_string() == ConstantNode(2.0).to_string()


def test_operator_node_string():
    node = OperatorNode(
        "ts_mean", (FeatureNode("close"),), (("window", 20),)
    )
    assert node.to_string() == "ts_mean(close:last, window=20)"


def test_depth_counting():
    leaf = FeatureNode("close")
    assert leaf.depth == 0
    d1 = OperatorNode("rank", (leaf,))
    assert d1.depth == 1
    d2 = OperatorNode("ts_mean", (d1,), (("window", 5),))
    assert d2.depth == 2


def test_lookback_composes_additively():
    inner = OperatorNode("ts_delta", (FeatureNode("close"),), (("window", 5),))
    outer = OperatorNode("ts_mean", (inner,), (("window", 10),))
    assert outer.lookback == 15


def test_arity_validation():
    with pytest.raises(ValueError, match="expects"):
        OperatorNode("add", (FeatureNode("close"),))


def test_window_requirement_validated():
    with pytest.raises(ValueError, match="window"):
        OperatorNode("ts_mean", (FeatureNode("close"),))


def test_alpha_id_is_stable_and_structural():
    a = OperatorNode("rank", (FeatureNode("close"),))
    b = OperatorNode("rank", (FeatureNode("close"),))
    c = OperatorNode("rank", (FeatureNode("volume"),))
    assert a.alpha_id() == b.alpha_id()
    assert a.alpha_id() != c.alpha_id()


def test_features_listed():
    node = OperatorNode(
        "add", (FeatureNode("close"), OperatorNode("rank", (FeatureNode("volume"),)))
    )
    assert node.features() == ("close", "volume")


def test_json_round_trip():
    node = OperatorNode(
        "ts_corr",
        (FeatureNode("close", "mean"), FeatureNode("volume", "sum")),
        (("window", 24),),
    )
    restored = from_json(to_json(node))
    assert restored.to_string() == node.to_string()


def test_walk_visits_all_nodes():
    node = OperatorNode("rank", (OperatorNode("neg", (FeatureNode("close"),)),))
    assert len(list(node.walk())) == 3


# -- executor -----------------------------------------------------------

def test_executor_evaluates_feature(features):
    executor = Executor(features)
    out = executor.evaluate(FeatureNode("close"))
    pd.testing.assert_frame_equal(out, features["close"])


def test_executor_evaluates_constant(features):
    executor = Executor(features)
    out = executor.evaluate(ConstantNode(3.0))
    assert (out == 3.0).all().all()


def test_executor_evaluates_operator(features):
    executor = Executor(features)
    node = OperatorNode("ts_mean", (FeatureNode("close"),), (("window", 5),))
    out = executor.evaluate(node)
    expected = features["close"].rolling(5, min_periods=5).mean()
    np.testing.assert_allclose(
        out.to_numpy(), expected.to_numpy(), equal_nan=True
    )


def test_executor_missing_feature_raises(features):
    executor = Executor(features)
    with pytest.raises(ExecutionError, match="not loaded"):
        executor.evaluate(FeatureNode("nonexistent"))


def test_executor_caches_subexpressions(features):
    executor = Executor(features)
    node = OperatorNode("ts_mean", (FeatureNode("close"),), (("window", 5),))
    executor.evaluate(node)
    misses_after_first = executor.misses
    executor.evaluate(node)
    assert executor.hits >= 1
    assert executor.misses == misses_after_first


def test_executor_shares_cache_across_expressions(features):
    """The shared subtree must be computed once."""
    executor = Executor(features)
    shared = OperatorNode("ts_mean", (FeatureNode("close"),), (("window", 5),))
    executor.evaluate(OperatorNode("rank", (shared,)))
    before = executor.misses
    executor.evaluate(OperatorNode("neg", (shared,)))
    # Only the new outer node is a miss; the shared subtree hits.
    assert executor.misses == before + 1


def test_executor_rejects_unsorted_input():
    index = pd.to_datetime(["2024-01-02", "2024-01-01"], utc=True)
    bad = pd.DataFrame({"A": [1.0, 2.0]}, index=index)
    with pytest.raises(ValueError):
        Executor({"close": bad})


def test_executor_requires_features():
    with pytest.raises(ValueError):
        Executor({})


# -- health checks ------------------------------------------------------

def test_health_rejects_all_nan(features):
    panel = features["close"] * np.nan
    assert not check_health(panel).healthy


def test_health_rejects_constant_cross_section(features):
    index = features["close"].index
    constant = pd.DataFrame(
        1.0, index=index, columns=features["close"].columns
    )
    report = check_health(constant)
    assert not report.healthy
    assert report.reason == "constant_cross_section"


def test_health_accepts_normal_panel(features):
    assert check_health(features["close"]).healthy


def test_health_reference_ignores_structural_universe_nan():
    """Regression: a sparse dynamic universe must not fail the NaN gate.

    A Top50 universe spanning years has far more distinct symbols than are ever
    active at once, so an *absolute* NaN ratio rejects every alpha regardless of
    quality. Measuring against a reference counts only destroyed data.
    """
    index = pd.date_range("2024-01-01", periods=50, freq="h", tz="UTC")
    columns = [f"S{i}" for i in range(10)]
    rng = np.random.default_rng(0)
    full = pd.DataFrame(
        rng.standard_normal((50, 10)), index=index, columns=columns
    )

    # Only 3 of 10 symbols are ever in the universe -> 70% structural NaN.
    mask = pd.DataFrame(False, index=index, columns=columns)
    mask.iloc[:, :3] = True
    sparse = full.where(mask)

    assert not check_health(sparse, max_nan_ratio=0.5).healthy
    assert check_health(sparse, max_nan_ratio=0.5, reference=sparse).healthy


def test_health_reference_still_catches_destroyed_data():
    """The reference gate must not become a rubber stamp."""
    index = pd.date_range("2024-01-01", periods=50, freq="h", tz="UTC")
    columns = [f"S{i}" for i in range(4)]
    rng = np.random.default_rng(1)
    reference = pd.DataFrame(
        rng.standard_normal((50, 4)), index=index, columns=columns
    )

    # An expression that wipes out 80% of the cells it was given.
    damaged = reference.copy()
    damaged.iloc[:40] = np.nan

    report = check_health(damaged, max_nan_ratio=0.5, reference=reference)
    assert not report.healthy
    assert report.reason == "too_many_nan"


def test_health_respects_warmup(features):
    panel = features["close"].copy()
    panel.iloc[:100] = np.nan
    assert check_health(panel, warmup=100).healthy


# -- look-ahead validation ---------------------------------------------

def test_validate_no_lookahead_rejects_excessive_history():
    node = OperatorNode("ts_mean", (FeatureNode("close"),), (("window", 500),))
    with pytest.raises(ValueError, match="history"):
        validate_no_lookahead(node, n_rows=100)


def test_validate_no_lookahead_accepts_reasonable_window():
    node = OperatorNode("ts_mean", (FeatureNode("close"),), (("window", 10),))
    validate_no_lookahead(node, n_rows=100)


# -- search space -------------------------------------------------------

def test_search_space_requires_features():
    with pytest.raises(ValueError):
        SearchSpace(features=())


def test_search_space_rejects_unknown_operator():
    with pytest.raises(KeyError):
        SearchSpace(features=("close",), operators=("no_such_op",))


def test_generator_is_deterministic():
    space = SearchSpace.default(("close", "volume"), max_depth=3)
    a = ExpressionGenerator(space, seed=1)
    b = ExpressionGenerator(space, seed=1)
    for _ in range(20):
        assert a.generate().to_string() == b.generate().to_string()


def test_generator_respects_depth():
    space = SearchSpace.default(("close", "volume"), max_depth=3)
    generator = ExpressionGenerator(space, seed=2)
    for depth in (1, 2, 3):
        for _ in range(10):
            assert generator.generate(depth).depth == depth


def test_enumerate_depth1_produces_depth1_only():
    space = SearchSpace(
        features=("close", "volume"),
        operators=("rank", "ts_mean", "add"),
        windows=(5, 10),
    )
    trees = enumerate_depth1(space)
    assert trees
    assert all(t.depth == 1 for t in trees)


def test_enumerate_depth1_respects_limit():
    space = SearchSpace.default(("close", "volume"), max_depth=2)
    assert len(enumerate_depth1(space, limit=7)) == 7


# -- PCA-QD -------------------------------------------------------------

def test_first_pc_shape(features):
    scores = first_principal_component(features["close"])
    assert scores.shape == (len(features["close"]),)


def test_first_pc_is_deterministic(features):
    a = first_principal_component(features["close"], seed=3)
    b = first_principal_component(features["close"], seed=3)
    np.testing.assert_allclose(a, b)


def test_identical_alphas_are_redundant(features):
    record = DiversityRecord(threshold=0.9)
    signature = DiversityRecord.signature(features["close"])
    record.add("first", signature)

    redundant, similarity = record.is_redundant(signature)
    assert redundant
    assert similarity == pytest.approx(1.0)


def test_negated_alpha_is_detected_as_redundant(features):
    """A sign flip carries no new information and must be rejected."""
    record = DiversityRecord(threshold=0.9)
    record.add("first", DiversityRecord.signature(features["close"]))

    redundant, _ = record.is_redundant(
        DiversityRecord.signature(-features["close"])
    )
    assert redundant


def test_empty_record_is_never_redundant(features):
    record = DiversityRecord()
    redundant, similarity = record.is_redundant(
        DiversityRecord.signature(features["close"])
    )
    assert not redundant
    assert similarity == 0.0


def test_record_threshold_validated():
    with pytest.raises(ValueError):
        DiversityRecord(threshold=0.0)
    with pytest.raises(ValueError):
        DiversityRecord(threshold=1.5)


def test_true_similarity_of_identical_is_one(features):
    close = features["close"]
    assert true_similarity(close, close) == pytest.approx(1.0)


def test_true_similarity_of_negated_is_minus_one(features):
    close = features["close"]
    assert true_similarity(close, -close) == pytest.approx(-1.0)


def test_is_diverse_group_detects_duplicates(features):
    close = features["close"]
    diverse, worst = is_diverse_group({"a": close, "b": close})
    assert not diverse
    assert worst == pytest.approx(1.0)


# -- engine -------------------------------------------------------------

def test_engine_runs_and_accepts_alphas(features, forward):
    space = SearchSpace(
        features=("close", "volume"),
        operators=("rank", "neg", "ts_mean", "ts_delta", "ts_zscore", "zscore"),
        windows=(3, 6, 12),
        max_depth=2,
    )
    config = AutoAlphaConfig(
        max_depth=2,
        population_size=6,
        generations=2,
        warm_start_k=2,
        gene_pool_size=5,
        min_fitness=0.0,
        min_observations=50,
        depth1_limit=40,
        seed=0,
    )
    engine = AutoAlpha(Executor(features), forward, space, config)

    accepted = engine.run()

    assert engine.report.proposed > 0
    assert engine.report.evaluated > 0
    assert accepted, "expected at least one accepted alpha"
    # Fitness is |IC|, so it must be non-negative and sorted descending.
    assert all(c.fitness >= 0 for c in accepted)
    assert accepted == sorted(accepted, key=lambda c: c.fitness, reverse=True)


def test_engine_is_deterministic(features, forward):
    space = SearchSpace(
        features=("close", "volume"),
        operators=("rank", "ts_mean", "ts_delta"),
        windows=(3, 6),
        max_depth=2,
    )

    def run_once():
        config = AutoAlphaConfig(
            max_depth=2, population_size=4, generations=1, warm_start_k=2,
            min_fitness=0.0, min_observations=50, depth1_limit=20, seed=42,
        )
        engine = AutoAlpha(Executor(features), forward, space, config)
        return [c.expression for c in engine.run()]

    assert run_once() == run_once()


def test_engine_rejects_redundant_alphas(features, forward):
    """The record must suppress duplicates: accepted <= evaluated."""
    space = SearchSpace(
        features=("close",),
        operators=("rank", "neg", "ts_mean"),
        windows=(3, 6),
        max_depth=2,
    )
    config = AutoAlphaConfig(
        max_depth=2, population_size=4, generations=2, warm_start_k=2,
        min_fitness=0.0, min_observations=50, depth1_limit=30, seed=1,
    )
    engine = AutoAlpha(Executor(features), forward, space, config)
    engine.run()

    assert engine.report.accepted <= engine.report.evaluated
    assert len(engine.record) == engine.report.accepted


def test_engine_accepted_alphas_are_mutually_diverse(features, forward):
    space = SearchSpace(
        features=("close", "volume"),
        operators=("rank", "ts_mean", "ts_delta", "zscore"),
        windows=(3, 12),
        max_depth=2,
    )
    config = AutoAlphaConfig(
        max_depth=2, population_size=6, generations=2, warm_start_k=2,
        min_fitness=0.0, min_observations=50, depth1_limit=40, seed=7,
        pca_threshold=0.9,
    )
    engine = AutoAlpha(Executor(features), forward, space, config)
    accepted = engine.run()

    if len(accepted) >= 2:
        panels = {c.alpha_id: engine.panel(c) for c in accepted[:5]}
        _, worst = is_diverse_group(panels, threshold=0.99)
        assert worst < 0.999  # no exact duplicates survived


def test_engine_sign_normalizes_negative_ic(features, forward):
    """Candidates are scored on |IC|; the sign records the needed flip."""
    space = SearchSpace(
        features=("close",), operators=("rank",), windows=(3,), max_depth=1
    )
    config = AutoAlphaConfig(
        max_depth=1, population_size=2, generations=0, warm_start_k=1,
        min_fitness=0.0, min_observations=50, depth1_limit=10, seed=0,
    )
    engine = AutoAlpha(Executor(features), forward, space, config)
    accepted = engine.run()

    for candidate in accepted:
        assert candidate.sign in (1.0, -1.0)
        assert candidate.fitness == pytest.approx(abs(candidate.ic))
        if candidate.ic < 0:
            assert candidate.sign == -1.0


def test_config_validation():
    with pytest.raises(ValueError):
        AutoAlphaConfig(warm_start_k=0)
    with pytest.raises(ValueError):
        AutoAlphaConfig(population_size=1)
    with pytest.raises(ValueError):
        AutoAlphaConfig(max_depth=0)


def test_report_records_rejection_reasons(features, forward):
    space = SearchSpace(
        features=("close", "volume"),
        operators=("rank", "log", "sqrt", "ts_mean"),
        windows=(3,),
        max_depth=2,
    )
    config = AutoAlphaConfig(
        max_depth=2, population_size=4, generations=1, warm_start_k=2,
        min_fitness=0.5,  # deliberately unreachable, forcing rejections
        min_observations=50, depth1_limit=20, seed=3,
    )
    engine = AutoAlpha(Executor(features), forward, space, config)
    engine.run()

    assert engine.report.rejected
    assert isinstance(engine.report.to_dict()["rejected"], dict)


# -- regression tests for alpha mining pipeline fixes ------------------

def test_regression_feature_vocabulary_reaches_generator():
    """TEST 1: Selected FEATURES actually reach the generator and depth-1 enumeration."""
    vocab = ("close", "volume", "dollar_volume", "num_trades", "taker_buy_ratio", "true_range")
    space = SearchSpace(
        features=vocab,
        aggregations=("last",),
        operators=("rank", "ts_mean"),
        windows=(5,),
        max_depth=2,
    )
    generator = ExpressionGenerator(space, seed=42)
    sampled_features = {generator.leaf().features()[0] for _ in range(200)}
    assert sampled_features == set(vocab), f"Missing features in random generation: {set(vocab) - sampled_features}"

    depth1 = enumerate_depth1(space)
    enumerated_features = {node.features()[0] for node in depth1}
    assert enumerated_features == set(vocab), f"Missing features in depth-1: {set(vocab) - enumerated_features}"


def test_regression_aggregation_enumeration():
    """TEST 2: Both aggregation variants ('last', 'mean') are generated at depth 1."""
    space = SearchSpace(
        features=("close",),
        aggregations=("last", "mean"),
        operators=("rank", "ts_mean"),
        windows=(5,),
        max_depth=1,
    )
    trees = enumerate_depth1(space)
    expr_strings = [t.to_string() for t in trees]
    assert any(":last" in s for s in expr_strings), "No :last aggregation generated"
    assert any(":mean" in s for s in expr_strings), "No :mean aggregation generated"
    assert "rank(close:last)" in expr_strings
    assert "rank(close:mean)" in expr_strings
    assert "ts_mean(close:last, window=5)" in expr_strings
    assert "ts_mean(close:mean, window=5)" in expr_strings


def test_regression_no_silent_aggregation_fallback():
    """TEST 3: Requesting close:mean when only close:last exists fails explicitly."""
    index = pd.date_range("2024-01-01", periods=10, freq="h", tz="UTC")
    df_last = pd.DataFrame({"A": [1.0] * 10}, index=index)
    # Only close:last is provided in features mapping
    executor = Executor({"close:last": df_last})

    # close:last must succeed
    out_last = executor.evaluate(FeatureNode("close", "last"))
    pd.testing.assert_frame_equal(out_last, df_last)

    # close:mean MUST NOT silently return close:last; it must fail explicitly
    with pytest.raises(ExecutionError, match="feature 'close:mean' not loaded"):
        executor.evaluate(FeatureNode("close", "mean"))


def test_regression_aggregation_distinction():
    """TEST 4: Evaluator preserves distinction between genuinely different last and mean matrices."""
    index = pd.date_range("2024-01-01", periods=10, freq="h", tz="UTC")
    df_last = pd.DataFrame({"A": np.arange(10, dtype="float64")}, index=index)
    df_mean = pd.DataFrame({"A": np.arange(10, dtype="float64") * 2.0}, index=index)
    assert not df_last.equals(df_mean)

    executor = Executor({"close:last": df_last, "close:mean": df_mean})
    out_last = executor.evaluate(FeatureNode("close", "last"))
    out_mean = executor.evaluate(FeatureNode("close", "mean"))

    pd.testing.assert_frame_equal(out_last, df_last)
    pd.testing.assert_frame_equal(out_mean, df_mean)
    assert not out_last.equals(out_mean)


def test_regression_candidate_count_accounting():
    """TEST 5: Enumeration count equals the exact combinatorial derivation."""
    features = ("close", "volume", "num_trades")  # 3 features
    aggregations = ("last", "mean")               # 2 aggregations
    operators = ("rank", "ts_mean", "add", "ts_corr")
    # Operator breakdown:
    # rank: unary, no window (1)
    # ts_mean: unary, requires window (10)
    # add: binary, no window (1)
    # ts_corr: binary, requires window (10)
    windows = (3, 5)  # 2 windows
    space = SearchSpace(
        features=features,
        aggregations=aggregations,
        operators=operators,
        windows=windows,
    )
    # Combinatorial breakdown:
    # rank: 3 feats * 2 aggs * 1 no-window = 6
    # ts_mean: 3 feats * 2 aggs * 2 windows = 12
    # add: C(3,2)=3 pairs * 2 aggs * 1 no-window = 6
    # ts_corr: 3 pairs * 2 aggs * 2 windows = 12
    expected_total = 6 + 12 + 6 + 12  # = 36

    trees = enumerate_depth1(space)
    assert len(trees) == expected_total == 36


def test_regression_feature_family_diversity_in_gene_pool(forward):
    """TEST 6: Gene pool selection retains multi-family diversity and does not collapse onto a single family."""
    from quantcards.autoalpha.engine import Candidate

    # Construct synthetic candidates across 3 families:
    # 15 high-fitness 'price' candidates (fitness 0.05..0.04)
    # 5 medium-fitness 'volume' candidates (fitness 0.03..0.025)
    # 5 lower-fitness 'volatility' candidates (fitness 0.02..0.015)
    # All are above min_fitness = 0.01
    candidates: list[Candidate] = []
    for i in range(15):
        node = OperatorNode("ts_delta", (FeatureNode("close", "last"),), (("window", i + 2),))
        fit = 0.05 - i * 0.0005
        candidates.append(Candidate(node=node, fitness=fit, ic=fit, ic_ir=0.1, t_stat=2.0, observations=100))
    for i in range(5):
        node = OperatorNode("ts_mean", (FeatureNode("volume", "last"),), (("window", i + 2),))
        fit = 0.03 - i * 0.001
        candidates.append(Candidate(node=node, fitness=fit, ic=fit, ic_ir=0.1, t_stat=2.0, observations=100))
    for i in range(5):
        node = OperatorNode("ts_std", (FeatureNode("true_range", "last"),), (("window", i + 2),))
        fit = 0.02 - i * 0.001
        candidates.append(Candidate(node=node, fitness=fit, ic=fit, ic_ir=0.1, t_stat=2.0, observations=100))

    # Without diversity constraint (greedy): gene pool (size 10) takes only top-10 price candidates!
    config_greedy = AutoAlphaConfig(
        gene_pool_size=10,
        min_fitness=0.01,
        max_genes_per_family=None,
    )
    space = SearchSpace.default(("close", "volume", "true_range"))
    engine_greedy = AutoAlpha(Executor({"close": forward, "volume": forward, "true_range": forward}), forward, space, config_greedy)
    engine_greedy._update_gene_pool(candidates)
    greedy_feats = {g.features()[0] for g in engine_greedy.gene_pool}
    assert greedy_feats == {"close"}, "Greedy pool should have collapsed to price"

    # With diversity constraint (max 4 per family): gene pool must contain all 3 families
    config_diverse = AutoAlphaConfig(
        gene_pool_size=10,
        min_fitness=0.01,
        max_genes_per_family=4,
    )
    engine_diverse = AutoAlpha(Executor({"close": forward, "volume": forward, "true_range": forward}), forward, space, config_diverse)
    engine_diverse._update_gene_pool(candidates)
    diverse_feats = {g.features()[0] for g in engine_diverse.gene_pool}
    assert diverse_feats == {"close", "volume", "true_range"}, f"Expected 3 families, got {diverse_feats}"
    assert len(engine_diverse.gene_pool) == 10

