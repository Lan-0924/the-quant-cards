"""Semantic validation of parsed expressions against the live operator catalogue and the
datafield catalogue.

All checks mirror what the QuantCard engine itself enforces (``OperatorNode`` arity and
``window`` checks, ``validate_window`` / ``validate_min_periods`` / ``validate_quantiles`` /
``validate_clip_bounds`` / ``safe_div`` epsilon), so an expression that validates here
evaluates in the engine, and one that would fail there is rejected here with a precise span.
Studio product limits (length, depth, node count, max window) are added on top.
"""

from __future__ import annotations

import difflib
import hashlib
import math
from dataclasses import dataclass, field

from ..quantcard.operators import OperatorInfo, ParamInfo
from .ast import Call, Expr, FieldRef, Number, depth, walk
from .formatter import canonical, format_constant
from .parser import ExpressionSyntaxError, parse


@dataclass(frozen=True, slots=True)
class Limits:
    max_length: int = 2000
    max_depth: int = 10
    max_nodes: int = 64
    max_window: int = 5000
    lookback_warning: int = 24 * 90  # bars (~90 days of hourly data)


@dataclass(slots=True)
class Diagnostic:
    severity: str  # "error" | "warning" | "info"
    code: str
    message: str
    span: tuple[int, int] | None = None

    def to_dict(self) -> dict:
        d = {"severity": self.severity, "code": self.code, "message": self.message}
        if self.span is not None:
            d["span"] = list(self.span)
        return d


@dataclass(slots=True)
class ValidationContext:
    operators: dict[str, OperatorInfo]
    #: datafield -> aggregations that are usable (data present)
    fields: dict[str, tuple[str, ...]]
    #: datafield -> aggregations documented for it (superset of ``fields`` values)
    declared: dict[str, tuple[str, ...]] = field(default_factory=dict)
    limits: Limits = field(default_factory=Limits)


@dataclass(slots=True)
class ValidationResult:
    valid: bool
    diagnostics: list[Diagnostic]
    ast: Expr | None = None
    canonical: str | None = None
    alpha_id: str | None = None
    depth: int | None = None
    node_count: int | None = None
    lookback: int | None = None
    datafields: list[str] = field(default_factory=list)
    operators: list[str] = field(default_factory=list)
    returns_boolean: bool = False

    @property
    def errors(self) -> list[Diagnostic]:
        return [d for d in self.diagnostics if d.severity == "error"]


def alpha_id_for(canonical_text: str) -> str:
    """Same identity as ``quantcards.autoalpha.ast_nodes.Node.alpha_id``."""
    return hashlib.sha256(canonical_text.encode("utf-8")).hexdigest()[:16]


def _suggest(name: str, candidates) -> str:
    match = difflib.get_close_matches(name, list(candidates), n=1, cutoff=0.6)
    return f"; did you mean '{match[0]}'?" if match else ""


class _Checker:
    def __init__(self, ctx: ValidationContext):
        self.ctx = ctx
        self.diags: list[Diagnostic] = []

    def err(self, code: str, message: str, span) -> None:
        self.diags.append(Diagnostic("error", code, message, tuple(span) if span else None))

    def warn(self, code: str, message: str, span) -> None:
        self.diags.append(Diagnostic("warning", code, message, tuple(span) if span else None))

    # -- leaves ----------------------------------------------------------
    def field(self, node: FieldRef) -> None:
        ops, fields = self.ctx.operators, self.ctx.fields
        if node.name in ops:
            if node.aggregation is None:
                self.err("operator_without_call", f"'{node.name}' is an operator; call it with inputs, e.g. {ops[node.name].syntax()}", node.span)
            else:
                self.err("operator_without_call", f"'{node.name}' is an operator, not a datafield", node.name_span)
            return
        declared = self.ctx.declared.get(node.name)
        if node.name not in fields and declared is None:
            self.err("unknown_datafield", f"unknown datafield '{node.name}'{_suggest(node.name, list(fields) + list(ops))}", node.name_span)
            return
        agg = node.resolved_aggregation
        available = fields.get(node.name, ())
        if agg in available:
            return
        span = node.agg_span or node.span
        if declared and agg in declared:
            self.err("data_unavailable", f"'{node.name}:{agg}' is documented but its data is not available on this server", span)
            return
        options = ", ".join(available or declared or ())
        self.err("unknown_aggregation", f"aggregation '{agg}' is not available for '{node.name}' (available: {options})", span)

    def constant(self, node: Number) -> None:
        value = 0.0 if node.value == 0 else node.value
        text = format_constant(value)
        if float(text) != value:
            self.err(
                "constant_precision",
                f"constant {node.text} has more than 6 significant digits; QuantCard identifies constants by their %g form ({text})",
                node.span,
            )

    # -- params ----------------------------------------------------------
    def param_value(self, op: OperatorInfo, spec: ParamInfo, value: Expr, span) -> float | int | None:
        if not isinstance(value, Number):
            self.err("param_not_numeric", f"parameter '{spec.name}' of {op.name} must be a number literal", value.span)
            return None
        if spec.type == "int":
            if not value.is_int:
                self.err("param_not_integer", f"parameter '{spec.name}' of {op.name} must be an integer, got {value.text}", value.span)
                return None
            return int(value.value)
        v = float(value.value)
        if not math.isfinite(v):
            self.err("param_out_of_range", f"parameter '{spec.name}' must be finite", value.span)
            return None
        return v

    def call(self, node: Call) -> None:
        ops = self.ctx.operators
        op = ops.get(node.name)
        if op is None:
            if node.name in self.ctx.fields or node.name in self.ctx.declared:
                self.err("datafield_called", f"'{node.name}' is a datafield, not an operator; use it directly, e.g. rank({node.name})", node.name_span)
            else:
                self.err("unknown_operator", f"unknown operator '{node.name}'{_suggest(node.name, ops)}", node.name_span)
            return

        for span in node.misplaced:
            self.err("positional_after_named", "inputs must come before named parameters", span)

        # Arity, with a targeted hint for WorldQuant-style positional windows: ts_mean(x, 20)
        if len(node.args) != op.arity:
            extra_numbers = [a for a in node.args[op.arity :] if isinstance(a, Number)]
            noun = "input" if op.arity == 1 else "inputs"
            msg = f"{op.name} takes {op.arity} {noun} but {len(node.args)} given"
            if extra_numbers and op.params and len(node.args) > op.arity:
                msg += f"; parameters must be named, e.g. {op.params[0].name}={extra_numbers[0].text}"
            msg += f"; usage: {op.syntax()}"
            self.err("arity_mismatch", msg, node.span)

        values: dict[str, float | int] = {}
        spans: dict[str, tuple[int, int]] = {}
        allowed = op.param_map
        for kw in node.kwargs:
            spec = allowed.get(kw.name)
            if spec is None:
                valid = ", ".join(p.name for p in op.params) or "none"
                self.err("unknown_parameter", f"{op.name} has no parameter '{kw.name}' (parameters: {valid})", kw.name_span)
                continue
            if kw.name in values or kw.name in spans:
                self.err("duplicate_parameter", f"parameter '{kw.name}' given more than once", kw.span)
                continue
            spans[kw.name] = kw.value.span
            v = self.param_value(op, spec, kw.value, kw.span)
            if v is not None:
                values[kw.name] = v
        for spec in op.params:
            if spec.required and spec.name not in spans:
                hint = f"{spec.name}=20" if spec.name == "window" else f"{spec.name}=<{spec.type}>"
                self.err("missing_parameter", f"{op.name} requires parameter '{spec.name}' (e.g. {hint})", node.span)
        self.param_rules(op, values, spans)

    def param_rules(self, op: OperatorInfo, v: dict, spans: dict) -> None:
        """Engine-side parameter rules (quantcards.operators.utils validators)."""
        lim = self.ctx.limits
        if "window" in v:
            w = v["window"]
            if w <= 0:
                self.err("param_out_of_range", f"window must be > 0, got {w}", spans["window"])
            elif w > lim.max_window:
                self.err("window_too_large", f"window {w} exceeds the studio limit of {lim.max_window} bars", spans["window"])
        if "min_periods" in v and "window" in v and v["window"] > 0:
            mp, w = v["min_periods"], v["window"]
            if not 1 <= mp <= w:
                self.err("param_out_of_range", f"min_periods must satisfy 1 <= min_periods <= window={w}, got {mp}", spans["min_periods"])
        if op.name == "winsorize" and ("lower_q" in v or "upper_q" in v):
            p = op.param_map
            lq = v.get("lower_q", p["lower_q"].default)
            uq = v.get("upper_q", p["upper_q"].default)
            if not 0.0 <= lq < uq <= 1.0:
                span = spans.get("lower_q") or spans.get("upper_q")
                self.err("param_out_of_range", f"quantiles must satisfy 0 <= lower_q < upper_q <= 1, got lower_q={lq}, upper_q={uq}", span)
        if op.name == "clip" and "lower" in v and "upper" in v and v["lower"] > v["upper"]:
            self.err("param_out_of_range", f"lower must be <= upper, got lower={v['lower']}, upper={v['upper']}", spans["lower"])
        if op.name == "div" and v.get("epsilon", 0.0) < 0:
            self.err("param_out_of_range", f"epsilon must be >= 0, got {v['epsilon']}", spans["epsilon"])


def _lookback(node: Expr) -> int:
    """Composed history requirement, same rule as ``OperatorNode.lookback``."""
    if not isinstance(node, Call):
        return 0
    own = 0
    for kw in node.kwargs:
        if kw.name == "window" and isinstance(kw.value, Number) and kw.value.is_int:
            own = int(kw.value.value)
    return own + max((_lookback(c) for c in node.args), default=0)


def validate(source: str, ctx: ValidationContext) -> ValidationResult:
    lim = ctx.limits
    if len(source) > lim.max_length:
        return ValidationResult(
            False,
            [Diagnostic("error", "too_long", f"expression is {len(source)} characters; the limit is {lim.max_length}", (lim.max_length, len(source)))],
        )
    try:
        tree = parse(source)
    except ExpressionSyntaxError as exc:
        return ValidationResult(False, [Diagnostic("error", exc.code, exc.message, exc.span)])

    chk = _Checker(ctx)
    nodes = list(walk(tree))
    for node in nodes:
        if isinstance(node, Call):
            chk.call(node)
        elif isinstance(node, FieldRef):
            chk.field(node)
        else:
            chk.constant(node)

    d = depth(tree)
    if d > lim.max_depth:
        chk.err("too_deep", f"expression depth is {d}; the limit is {lim.max_depth}", tree.span)
    if len(nodes) > lim.max_nodes:
        chk.err("too_many_nodes", f"expression has {len(nodes)} nodes; the limit is {lim.max_nodes}", tree.span)

    field_nodes = [n for n in nodes if isinstance(n, FieldRef)]
    if not field_nodes and not chk.diags:
        chk.err("no_datafield", "expression must use at least one datafield (a constant alone cannot rank assets)", tree.span)

    # Constant-only operator subtrees evaluate to a panel with no cross-sectional spread.
    if field_nodes:
        for node in nodes:
            if isinstance(node, Call) and node is not tree and not any(isinstance(n, FieldRef) for n in walk(node)):
                chk.warn("constant_subexpression", f"{node.name}(...) uses no datafield, so it is the same value for every asset", node.span)
                break

    lookback = _lookback(tree)
    if lookback > lim.lookback_warning:
        chk.warn(
            "long_lookback",
            f"expression needs {lookback} hourly bars (~{lookback / 24:.0f} days) of history per asset before it produces values",
            tree.span,
        )

    errors = [x for x in chk.diags if x.severity == "error"]
    result = ValidationResult(valid=not errors, diagnostics=chk.diags, ast=tree)
    result.depth = d
    result.node_count = len(nodes)
    result.lookback = lookback
    if errors:
        return result

    root_op = ctx.operators[tree.name] if isinstance(tree, Call) else None
    result.returns_boolean = bool(root_op and root_op.returns_boolean)
    if result.returns_boolean:
        chk.diags.append(
            Diagnostic("info", "boolean_output", f"{tree.name} returns 1/0 values; positions will be formed from this binary signal", tree.name_span)  # type: ignore[union-attr]
        )
    result.canonical = canonical(tree, ctx.operators)
    result.alpha_id = alpha_id_for(result.canonical)
    result.datafields = sorted({f"{n.name}:{n.resolved_aggregation}" for n in field_nodes})
    result.operators = sorted({n.name for n in nodes if isinstance(n, Call)})
    return result
