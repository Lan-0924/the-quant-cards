"""Expression language: parser, validator, canonical form and exact equivalence with the
QuantCard AST (pool alphas + random trees covering every operator and parameter kind)."""

from __future__ import annotations

import json
import random
import re
from pathlib import Path

import pytest

from studio.expression.formatter import pretty
from studio.expression.parser import ExpressionSyntaxError, parse
from studio.expression.validator import Limits, ValidationContext, alpha_id_for, validate
from studio.quantcard.nodes import from_quantcard_dict, to_quantcard
from studio.quantcard.operators import operator_catalog
from studio.registry.service import declared_aggregations

from .conftest import data_available

REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture(scope="module")
def ctx() -> ValidationContext:
    # Treat every documented (field, aggregation) as available: pure language tests must not
    # depend on the dataset being present.
    declared = declared_aggregations()
    return ValidationContext(operators=operator_catalog(), fields=declared, declared=declared)


def codes(result) -> list[str]:
    return [d.code for d in result.diagnostics if d.severity == "error"]


# --------------------------------------------------------------------------------------------
# Parser
# --------------------------------------------------------------------------------------------


def test_parse_spans():
    tree = parse("ts_mean(close:mean, window=24)")
    assert tree.name == "ts_mean"
    assert tree.span == (0, 30)
    assert tree.name_span == (0, 7)
    field = tree.args[0]
    assert (field.name, field.aggregation, field.span, field.agg_span) == ("close", "mean", (8, 18), (14, 18))
    kw = tree.kwargs[0]
    assert (kw.name, kw.value.value, kw.value.is_int, kw.span) == ("window", 24.0, True, (20, 29))


@pytest.mark.parametrize(
    "src, code, span",
    [
        ("", "empty_expression", (0, 0)),
        ("   ", "empty_expression", (0, 0)),
        ("rank(close", "unbalanced_parenthesis", (4, 5)),
        ("rank(close))", "unbalanced_parenthesis", (11, 12)),
        ("close + 1", "invalid_character", (6, 7)),
        ("rank(close) rank(open)", "unexpected_token", (12, 16)),
        ("rank(close,,)", "unexpected_token", (11, 12)),
        ("close:", "expected_aggregation", (5, 6)),
        ("ts_mean(close, window=)", "expected_value", (22, 23)),
        ("rank(-close)", "unexpected_token", (5, 6)),
        ("rank(20d)", "invalid_number", (5, 8)),
        ("rank(closeé)", "invalid_character", (10, 11)),
        ("rank(__import__('os'))", "invalid_character", (16, 17)),
        ("(close)", "unexpected_token", (0, 1)),
        ("add(close, 1e999)", "invalid_number", (11, 16)),
    ],
)
def test_syntax_errors(src, code, span):
    with pytest.raises(ExpressionSyntaxError) as exc:
        parse(src)
    assert exc.value.code == code
    assert exc.value.span == span


def test_nesting_guard_prevents_recursion_blowup():
    src = "neg(" * 200 + "close" + ")" * 200
    with pytest.raises(ExpressionSyntaxError) as exc:
        parse(src)
    assert exc.value.code == "too_deep"


def test_whitespace_newlines_and_trailing_comma():
    tree = parse("  add(\n  close ,\n  1.5,\n)\n")
    assert tree.name == "add" and len(tree.args) == 2


# --------------------------------------------------------------------------------------------
# Validator
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "src, expected",
    [
        ("ts_mean(close, 20)", ["arity_mismatch", "missing_parameter"]),
        ("ts_mean(close)", ["missing_parameter"]),
        ("rnk(close)", ["unknown_operator"]),
        ("rank(close:median)", ["unknown_aggregation"]),
        ("rank(clse)", ["unknown_datafield"]),
        ("rank(close, window=3)", ["unknown_parameter"]),
        ("ts_mean(close, window=3, window=4)", ["duplicate_parameter"]),
        ("ts_mean(close, window=2.5)", ["param_not_integer"]),
        ("ts_mean(close, window=1e1)", ["param_not_integer"]),
        ("ts_mean(close, window=0)", ["param_out_of_range"]),
        ("ts_mean(close, window=-3)", ["param_out_of_range"]),
        ("ts_mean(close, window=5001)", ["window_too_large"]),
        ("ts_mean(close, window=10, min_periods=11)", ["param_out_of_range"]),
        ("ts_mean(close, window=10, min_periods=0)", ["param_out_of_range"]),
        ("ts_mean(close, window=volume)", ["param_not_numeric"]),
        ("winsorize(close, lower_q=0.9, upper_q=0.1)", ["param_out_of_range"]),
        ("winsorize(close, upper_q=0.005)", ["param_out_of_range"]),
        ("clip(close, lower=2, upper=1)", ["param_out_of_range"]),
        ("div(close, volume, epsilon=-1)", ["param_out_of_range"]),
        ("power(close)", ["missing_parameter"]),
        ("add(close, 0.1234567)", ["constant_precision"]),
        ("add(1, 2)", ["no_datafield"]),
        ("close(1)", ["datafield_called"]),
        ("rank", ["operator_without_call"]),
        ("ts_mean(window=3, close)", ["positional_after_named"]),
        ("where(greater(close, open), close)", ["arity_mismatch"]),
    ],
)
def test_validation_errors(ctx, src, expected):
    result = validate(src, ctx)
    assert not result.valid
    assert codes(result) == expected
    for d in result.diagnostics:
        if d.span is not None:
            assert 0 <= d.span[0] <= d.span[1] <= len(src)


def test_limits(ctx):
    small = ValidationContext(ctx.operators, ctx.fields, ctx.declared, Limits(max_length=30, max_depth=2, max_nodes=4))
    assert codes(validate("rank(" * 10 + "close" + ")" * 10, small)) == ["too_long"]
    assert codes(validate("neg(neg(neg(close)))", small)) == ["too_deep"]
    assert "too_many_nodes" in codes(validate("add(add(close, open), high)", small))


def test_warnings_and_info(ctx):
    r = validate("ts_mean(close, window=3000)", ctx)
    assert r.valid and [d.code for d in r.diagnostics] == ["long_lookback"]
    r = validate("add(close, neg(1))", ctx)
    assert r.valid and [d.code for d in r.diagnostics] == ["constant_subexpression"]
    r = validate("greater(close, vwap)", ctx)
    assert r.valid and r.returns_boolean and [d.code for d in r.diagnostics] == ["boolean_output"]


def test_data_unavailable_is_distinct_from_unknown():
    declared = declared_aggregations()
    fields = {k: tuple(a for a in v if a != "std") for k, v in declared.items()}
    ctx = ValidationContext(operators=operator_catalog(), fields=fields, declared=declared)
    assert codes(validate("rank(close:std)", ctx)) == ["data_unavailable"]


@pytest.mark.parametrize(
    "src, canonical_text",
    [
        ("close", "close:last"),
        ("rank( close )", "rank(close:last)"),
        ("power(close, exponent=2)", "power(close:last, exponent=2.0)"),
        ("clip(close, upper=3, lower=-3)", "clip(close:last, lower=-3.0, upper=3.0)"),
        ("winsorize(close, upper_q=0.95)", "winsorize(close:last, upper_q=0.95)"),
        ("div(close, open, epsilon=0.000001)", "div(close:last, open:last, epsilon=1e-06)"),
        ("add(close, 1.50)", "add(close:last, 1.5)"),
        ("add(close, -0.0)", "add(close:last, 0)"),
        ("mul(close, 100000)", "mul(close:last, 100000)"),
        ("mul(close, 2.5e-3)", "mul(close:last, 0.0025)"),
        ("ts_mean(close, min_periods=5, window=10)", "ts_mean(close:last, window=10, min_periods=5)"),
    ],
)
def test_canonical_form(ctx, src, canonical_text):
    r = validate(src, ctx)
    assert r.valid, r.diagnostics
    assert r.canonical == canonical_text
    assert r.alpha_id == alpha_id_for(canonical_text)
    assert to_quantcard(r.ast).to_string() == canonical_text
    assert validate(r.canonical, ctx).canonical == canonical_text  # idempotent


def test_pretty_reparses_to_same_canonical(ctx):
    src = "sub(ts_corr(rank(log_return:sum), rank(quote_volume:sum), window=48), ts_zscore(order_imbalance:mean, window=72))"
    r = validate(src, ctx)
    text = pretty(r.ast, ctx.operators, width=40)
    assert "\n" in text
    assert validate(text, ctx).canonical == r.canonical


def test_no_eval_or_dynamic_execution_in_expression_package():
    pkg = Path(__file__).resolve().parents[1] / "studio" / "expression"
    for path in pkg.glob("*.py"):
        text = path.read_text(encoding="utf-8")
        # Builtin eval/exec/compile (not re.compile), dynamic import or attribute access.
        assert not re.search(r"(?<![\w.])(eval|exec|compile)\(", text), path.name
        for banned in ("__import__", "importlib", "getattr("):
            assert banned not in text, f"{banned} found in {path.name}"


# --------------------------------------------------------------------------------------------
# Equivalence with the QuantCard AST
# --------------------------------------------------------------------------------------------


def _pool_alphas() -> list[dict]:
    out = []
    for path in sorted((REPO_ROOT / "artifacts" / "quantcards" / "alpha_pool").glob("*_pool/alpha_pool.json")):
        out.extend(json.loads(path.read_text(encoding="utf-8"))["alphas"])
    return out


POOL = _pool_alphas()


@pytest.mark.skipif(not POOL, reason="QuantCard alpha pool artifacts not present")
def test_pool_size():
    assert len(POOL) == 479


@pytest.mark.skipif(not POOL, reason="QuantCard alpha pool artifacts not present")
def test_all_pool_alphas_round_trip_exactly(ctx):
    failures = []
    for alpha in POOL:
        r = validate(alpha["expression"], ctx)
        if not r.valid:
            failures.append((alpha["expression"], [d.message for d in r.errors]))
            continue
        qc = to_quantcard(r.ast)
        if not (
            r.canonical == alpha["expression"]
            and qc.to_dict() == alpha["node"]
            and r.alpha_id == alpha["alpha_id"] == qc.alpha_id()
            and from_quantcard_dict(alpha["node"]) == alpha["expression"]
        ):
            failures.append((alpha["expression"], "mismatch"))
    assert not failures, failures[:5]


def _random_tree(rng: random.Random, depth: int, fields: dict[str, tuple[str, ...]]):
    """Random QuantCard node over ALL operators and parameter kinds."""
    from quantcards.autoalpha.ast_nodes import ConstantNode, FeatureNode, OperatorNode

    ops = operator_catalog()
    names = sorted(fields)

    def leaf():
        if rng.random() < 0.15:
            return ConstantNode(rng.choice([1.0, -1.0, 0.5, 2.0, 0.0025, 100.0, 3.0]))
        name = rng.choice(names)
        return FeatureNode(name, rng.choice(fields[name]))

    def node(d):
        if d == 0:
            return leaf()
        op = ops[rng.choice(list(ops))]
        children = tuple(node(d - 1) if i == 0 or rng.random() < 0.5 else leaf() for i in range(op.arity))
        params = []
        for p in op.params:
            if p.name == "window":
                params.append(("window", rng.choice([2, 5, 24, 72])))
            elif p.name == "min_periods" and rng.random() < 0.3:
                params.append(("min_periods", 2))
            elif p.name == "lower_q" and rng.random() < 0.5:
                params.append(("lower_q", 0.05))
            elif p.name == "upper_q" and rng.random() < 0.5:
                params.append(("upper_q", 0.95))
            elif p.name == "exponent":
                params.append(("exponent", rng.choice([2.0, 0.5, 3.0])))
            elif p.name == "lower":
                params.append(("lower", -2.0))
            elif p.name == "upper":
                params.append(("upper", 2.0))
            elif p.name == "epsilon" and rng.random() < 0.3:
                params.append(("epsilon", 1e-08))
        return OperatorNode(op.name, children, tuple(params))

    return node(depth)


def test_random_trees_round_trip_exactly(ctx):
    rng = random.Random(20261205)
    checked = 0
    for _ in range(600):
        qc = _random_tree(rng, rng.randint(1, 4), ctx.fields)
        if not any(type(n).__name__ == "FeatureNode" for n in qc.walk()):
            continue
        text = qc.to_string()
        r = validate(text, ctx)
        assert r.valid, (text, [d.message for d in r.errors])
        assert r.canonical == text
        assert to_quantcard(r.ast).to_dict() == qc.to_dict()
        assert r.alpha_id == qc.alpha_id()
        checked += 1
    assert checked > 450


def test_quantcard_search_space_generator_round_trips(ctx):
    from quantcards.autoalpha.search_space import ExpressionGenerator, SearchSpace

    space = SearchSpace.default(tuple(sorted(ctx.fields)), aggregations=("last", "mean"), max_depth=3)
    gen = ExpressionGenerator(space, seed=7)
    for _ in range(300):
        qc = gen.generate()
        r = validate(qc.to_string(), ctx)
        assert r.valid, (qc.to_string(), [d.message for d in r.errors])
        assert to_quantcard(r.ast).to_dict() == qc.to_dict()


def test_every_operator_is_reachable_and_documented(ctx):
    ops = operator_catalog()
    from quantcards.operators import registry_size

    assert len(ops) == registry_size() == 52
    for op in ops.values():
        assert op.summary, op.name
        assert op.source.startswith("quantcards/operators/"), op.source


@pytest.mark.data
@pytest.mark.skipif(not data_available(), reason="QuantCard dataset not available")
def test_documented_datafields_match_matrix_cache():
    from studio.quantcard.data import available_aggregations

    cached = available_aggregations()
    declared = declared_aggregations()
    assert set(cached) == set(declared)
    for name, aggs in declared.items():
        assert set(aggs) == set(cached[name]), name
