# Operator Library — Spec Addendum v1.1

Resolves the open API-contract items in `QuantCard_Operator_Library_Implementation_Spec.md`
before implementation. These are **binding decisions**; the implementation and the
test-suite follow them.

---

## A1. Logical / comparison operators return float, not bool  (was HIGH)

**Problem.** pandas returns `bool` dtype for `x > y`, and `NaN > 1` silently becomes
`False`. That contradicts the global "preserve missingness" policy (§7.1): an asset
outside the dynamic universe would appear as an actively-`False` condition rather than
as unknown. It also makes §18.7's rule "NaN condition → NaN" unreachable, because a
`bool` DataFrame cannot hold NaN.

**Decision.** Every operator in the LOGICAL category returns **float64** with the
three-valued encoding:

```
1.0   = true
0.0   = false
NaN   = unknown (at least one input was NaN)
```

Applies to `greater, less, equal, logical_and, logical_or, logical_not`.

`logical_and` / `logical_or` use *strict* (NaN-propagating) semantics in v1: if either
operand is NaN the result is NaN. Kleene short-circuit logic
(`false AND unknown = false`) is deliberately **not** implemented — it is harder to
verify and no current use case needs it.

Non-zero truthiness: any non-zero, non-NaN value is true. `logical_not(x)` is
therefore `1.0 - (x != 0)`, with NaN preserved.

`where(condition, x, y)` consumes this encoding: `1.0 → x`, `0.0 → y`,
`NaN → NaN`.

## A2. `equal` is for exact / constant comparison  (was HIGH)

Float equality after `zscore` or `div` is not meaningful. `equal` is documented as
intended for comparison against constants and integer-valued features. No tolerance
parameter in v1. NaN follows A1 (`NaN == NaN` → NaN, not 1.0).

## A3. `abs` does not shadow the builtin  (was HIGH)

The registry name stays `"abs"` (expression strings read naturally), but the Python
function is `absolute`. `abs` is **not** exported from `quantcard.operators`, matching
the existing choice to rename `and/or/not` → `logical_and/...`.

Same treatment for the other builtin/stdlib collisions: `pow` → `power` (already),
`round` is not implemented.

## A4. Pairwise NaN policy for binary statistical operators  (was MEDIUM)

For `ts_corr, ts_cov, ts_beta, ts_regression_residual`:

- Observations are used only where **both** `x[t]` and `y[t]` are valid
  (pairwise-complete).
- `min_periods` counts **complete pairs**, not raw rows.
- If complete pairs < `min_periods` → NaN.

This matters because the dynamic universe makes one-sided NaN common.

## A5. Positional convention for `ts_argmax` / `ts_argmin`  (was MEDIUM)

The returned index is positional **within the full window**, including slots occupied
by NaN:

```
0          = oldest slot in the window
window - 1 = newest slot (current bar)
```

NaN slots are never selected as the extremum. Ties → **first (oldest)** occurrence.
If valid observations < `min_periods` → NaN.

`ts_rank` likewise ranks the current value against the **valid** observations in its
window, and returns NaN when the current value itself is NaN.

## A6. Single epsilon policy for all denominators  (was MEDIUM)

All division and all variance/σ guards route through `safe_div` with a shared module
default `EPSILON = 1e-12`:

```
|denominator| <= EPSILON  →  NaN
```

This replaces the mixed `== 0` / `<= epsilon` wording in §7.4 and §15.3. Known
caveat, accepted for v1: a fixed *absolute* epsilon is scale-dependent, so
`ts_beta` on a very low-variance feature can return NaN slightly earlier than a
relative-tolerance test would. Documented rather than solved.

## A7. Index preconditions  (was MEDIUM)

Rolling operators silently produce wrong (potentially look-ahead) results on an
unsorted index. The canonical contract gains:

> The index must be **monotonically increasing and unique**. Columns must be unique.

Validated **once** by `validate_matrix()` at the point where a matrix enters the
system (the loader / expression-engine root), not re-checked inside every operator,
which would be pure overhead in an AutoAlpha inner loop.

## A8. `where` alignment  (was MEDIUM)

§13's alignment policy extends to the ternary `where`: all three arguments are
mutually aligned with an outer join; scalars are allowed for `x` and `y`. Result
labels are the union of the DataFrame arguments' labels.

## A9. `ts_backfill` window convention  (was LOW)

Deliberately asymmetric with the rolling operators and left as specified:
rolling windows are `[t-n+1, t]` (includes current bar), `ts_backfill` searches
`[t-window, t-1]` (excludes current bar, since the current bar is the NaN being
filled). Already-valid values pass through unchanged. Flagged in the docstring so
it is not "normalised" by mistake.

## A10. Missing `sign_behavior` metadata  (was LOW)

`clip` → `INPUT_DEPENDENT` (clipping can flip a value to the bound but not across
zero unless bounds are one-sided). `winsorize` → `INPUT_DEPENDENT`.

---

## Implementation-structure decision: NumPy kernels

Every non-trivial operator is a thin pandas wrapper over a private NumPy kernel:

```
_ts_mean_kernel(values: np.ndarray, window, min_periods) -> np.ndarray
ts_mean(x: pd.DataFrame, ...)  ->  validate -> to_numpy -> kernel -> rewrap labels
```

Rationale: AutoAlpha evaluates expression trees millions of times on small matrices
(1h × Top100 ≈ 17k × 100). At that size the arithmetic is microseconds while pandas
per-call label alignment is ~50-200 µs, so wrapper overhead dominates. Splitting the
kernels lets the expression engine later operate on raw arrays — validating labels
once at the tree root — without touching operator semantics or tests.
