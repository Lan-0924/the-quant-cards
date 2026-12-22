# QuantCard expression language: specification

An alpha is a single expression that produces, for every hour and every asset in the
selected universe, a number. The engine turns that number into portfolio weights
(see `docs/architecture/SIMULATION_METHODOLOGY.md`). The language is **exactly the
canonical form QuantCard already uses for alpha identity**
(`quantcards.autoalpha.ast_nodes.Node.to_string`), so every studio expression is a
QuantCard alpha and every QuantCard pool alpha is a valid studio expression (all 479
pool alphas are tested to round-trip exactly).

Implementation: `backend/studio/expression/` (lexer and parser, validator, formatter) and
`backend/studio/quantcard/nodes.py` (conversion to QuantCard nodes). Nothing is ever
evaluated by Python: the parser builds a typed tree, and the QuantCard `Executor`
evaluates that tree with registered operator functions only.

## 1. Syntax

```
expression := operand
operand    := call | datafield | number
call       := OPERATOR "(" [ argument { "," argument } [ "," ] ] ")"
argument   := operand                       -- an input
            | PARAMETER "=" number          -- a named parameter
datafield  := FIELD [ ":" AGGREGATION ]
number     := [ "-" ] digits [ "." digits ] [ ("e"|"E") ["+"|"-"] digits ]
```

* Identifiers are `[A-Za-z_][A-Za-z0-9_]*` and are case-sensitive.
* Whitespace, including newlines, is free between tokens. A trailing comma is allowed.
* Only ASCII characters are accepted.
* Inputs come before named parameters: `ts_mean(close, window=24)`.
* `-` is allowed only directly before a number (`-1.5`). Negate an expression with
  `neg(x)`.
* There is **no** infix arithmetic (`+ - * /`), no comparison operators, no strings,
  no attribute access and no grouping parentheses. Use the operators instead
  (`add`, `sub`, `mul`, `div`, `greater`, `less`, `equal`, …).

### Examples

```
rank(close)                                         # bare datafield = close:last
sub(signed_sqrt(upper_shadow_ratio:last), demean(body_ratio:last))
ts_corr(rank(log_return:sum), rank(quote_volume:sum), window=48)
where(greater(volume:sum, ts_mean(volume:sum, window=24)), neg(log_return:sum), 0)
winsorize(log_return:sum, lower_q=0.05, upper_q=0.95)
```

## 2. Meaning of each element

| Element | Meaning |
|---|---|
| `field` / `field:agg` | The datafield's hourly matrix (assets × hours), masked to the universe (non-members are missing). A bare name means `:last`. See `docs/datafields/DATAFIELDS.md`. |
| number used as an input | A constant broadcast to every asset and hour (QuantCard `ConstantNode`). |
| `op(...)` | The registered QuantCard operator `op`, applied to its inputs with its parameters. See `docs/operators/OPERATORS.md`. |

Operators act along exactly one axis: **cross-sectional** (across assets at each
hour), **time-series** (along each asset's own history; windows are right-aligned,
`[t - window + 1, t]`, so no future value is used) or **element-wise**. Missing values
(`NaN`) mean "unknown or not in the universe" and are never zero- or forward-filled
by the engine. The one operator that fills, `ts_backfill`, uses only past values,
within an explicit window.

## 3. Validation rules

The validator reports every problem it finds, each with a code, a message and the
`[start, end)` character span. The rules mirror what the engine enforces, plus
product limits.

**Syntax** (first error only): `empty_expression`, `invalid_character`,
`invalid_number`, `unexpected_token`, `unexpected_end`, `unbalanced_parenthesis`,
`expected_aggregation`, `expected_value`, `too_deep` (nesting guard, 64).

**Names**

| Code | Rule |
|---|---|
| `unknown_operator` | The name is not a registered operator (a "did you mean" suggestion is given). |
| `unknown_datafield` | The name is neither a datafield nor an operator. |
| `unknown_aggregation` | The aggregation does not exist for that datafield. |
| `data_unavailable` | The field/aggregation is documented, but its matrix is not present on this server. |
| `operator_without_call` | An operator name used without `( … )`. |
| `datafield_called` | A datafield name used like an operator. |

**Inputs and parameters** (the QuantCard operator signature and its validators)

| Code | Rule |
|---|---|
| `arity_mismatch` | The number of inputs must equal the operator's arity. The hint covers positional windows: write `ts_mean(x, window=20)`, not `ts_mean(x, 20)`. |
| `positional_after_named` | Inputs must precede named parameters. |
| `unknown_parameter` / `duplicate_parameter` / `missing_parameter` | Parameters must be ones the operator declares, at most once each; required ones (`window`, `exponent`, `lower`/`upper` of `clip`) must be present. |
| `param_not_numeric` | Parameter values are number literals. |
| `param_not_integer` | `window` and `min_periods` are integers (`20`, not `20.0` or `2e1`); this matches QuantCard's `validate_window`. |
| `param_out_of_range` | `window > 0`; `1 <= min_periods <= window`; `0 <= lower_q < upper_q <= 1` (missing quantiles take their defaults 0.01 / 0.99); `clip` `lower <= upper`; `div` `epsilon >= 0`. |
| `window_too_large` | `window` above the product limit (default 5000 bars). |
| `constant_precision` | A constant must be exactly representable by its `%g` form (at most 6 significant digits). QuantCard identifies constants by that form, so a longer constant would not be what the alpha id says. |

**Whole expression**

| Code | Rule |
|---|---|
| `no_datafield` | At least one datafield must be used. |
| `too_long` | Length above the limit (default 2000 characters). |
| `too_deep` | Operator depth above the limit (default 10; leaves have depth 0). |
| `too_many_nodes` | Nodes (operators, datafields and constants) above the limit (default 64). |

Limits are configurable through `STUDIO_MAX_EXPRESSION_LENGTH`, `_DEPTH`, `_NODES` and
`STUDIO_MAX_WINDOW`.

**Warnings and notes** (the expression is still valid)

* `long_lookback`: the composed history requirement exceeds about 90 days. It is the
  sum of the windows along the deepest path, the same rule as QuantCard's
  `Node.lookback`.
* `constant_subexpression`: an operator applied only to constants yields the same value
  for every asset.
* `boolean_output` (info): the root operator returns 1/0; positions come from a binary
  signal.

## 4. Canonical form and alpha identity

After validation, an expression is rewritten into its canonical form:

* datafields become `name:agg` (`close` becomes `close:last`);
* one space after each comma, no other whitespace;
* parameters are coerced to their declared types and printed with Python `str` in
  signature order: `window=24`, `exponent=2.0` (from `2`), `epsilon=1e-06`;
* constants are printed with `%g`: `1.50` becomes `1.5`, `-0.0` becomes `0`.

The canonical string is the identity. `alpha_id = sha256(canonical)[:16]` is the same id
QuantCard computes. Two expressions with the same canonical form are the same alpha;
semantically equal but differently written expressions (e.g. an explicit default
parameter) are distinct alphas, exactly as in QuantCard.

`POST /api/v1/expressions/format` returns the canonical form and a line-wrapped
`pretty` form. Re-parsing `pretty` yields the same canonical form.

## 5. Guarantees (tested)

* All 479 QuantCard pool alphas parse and validate. Their canonical form equals the
  stored expression, the converted node equals the stored `node` JSON, and the
  `alpha_id` equals the stored id (`tests/test_expression.py`).
* Random trees over **all 52 operators** and every parameter kind round-trip exactly,
  and so do trees from QuantCard's own `ExpressionGenerator`.
* Every operator has examples, and every example validates.
* The expression package contains no `eval`, `exec`, `compile`, dynamic import or
  `getattr`.
