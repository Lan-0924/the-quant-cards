# QuantCard Operator Library
## Implementation Specification for an AI Coding Agent

**Document version:** 1.0  
**Project:** QuantCard  
**Status:** Implementation specification  
**Audience:** AI coding agent / software engineer  
**Primary language:** Python  
**Primary data backend:** NumPy + Pandas  
**Goal:** Build a production-quality, extensible operator library for quantitative alpha research.

---

# 1. Mission

Build the QuantCard Operator Library: a reusable collection of mathematical, cross-sectional, time-series, statistical, and logical operators that can transform feature matrices into alpha signals.

The library will be used by:

```text
Feature Store
    ↓
Feature Matrix
    ↓
Operator Library
    ↓
Alpha Expression Engine
    ↓
AutoAlpha / Alpha Research
    ↓
Alpha Evaluation
    ↓
Portfolio Construction
```

The implementation must prioritize:

1. Correctness.
2. Explicit semantics.
3. No look-ahead bias.
4. Long-short compatibility.
5. Numerical safety.
6. Consistent handling of missing data.
7. Composability.
8. Easy registration and discovery of operators.
9. Comprehensive tests.
10. Maintainability.

Do not optimize prematurely. First build a correct, well-tested baseline.

---

# 2. Project Context

QuantCard is a quantitative research system focused initially on crypto markets.

Current research characteristics:

```text
Asset class: Crypto
Signal type: Long-short
Base data frequency: 5 minutes
Common research frequency: 1 hour and other resampled frequencies
Universe selection: ADV-based
Universe variants: Top20 / Top50 / Top80 / Top100
Universe update frequency: Monthly
```

The universe is dynamic.

At each timestamp, not every symbol in the global dataset is necessarily part of the active trading universe.

The operator library must therefore support:

```text
timestamp × symbol
```

data while correctly handling inactive or unavailable symbols as `NaN`.

---

# 3. Explicit Non-Goals for v1

Do NOT implement the following in the first version unless another instruction explicitly overrides this document.

## 3.1 No Group Operators

Do not implement:

```text
group_mean
group_demean
group_rank
group_zscore
group_neutralize
```

Reason:

- QuantCard universes are already selected by ADV.
- Universe20 can be too small for stable group statistics.
- Crypto taxonomy is unstable.
- Beta buckets and correlation clusters require additional risk infrastructure.
- Group neutralization is more appropriate later in a Risk / Exposure Layer.

There must be no `group.py` module in v1.

---

## 3.2 No Portfolio Construction

The operator library generates and transforms signals.

It must NOT be responsible for:

```text
position sizing
leverage
portfolio optimization
transaction costs
execution simulation
turnover control
risk budgeting
```

---

## 3.3 No Resampling / Aggregation

Aggregation belongs to the data layer.

Example:

```text
5m OHLCV
    ↓
Resampling
    ↓
1h OHLCV
    ↓
Feature Engineering
    ↓
Operator Library
```

The operator library receives already aligned feature matrices.

---

# 4. Canonical Data Contract

The preferred public API input is a `pandas.DataFrame`.

Canonical shape:

```text
index   = timestamp
columns = symbol
values  = float / bool
```

Example:

```text
                     BTC       ETH       SOL
2025-01-01 00:00    0.10     -0.20      0.40
2025-01-01 01:00    0.15     -0.10      0.30
2025-01-01 02:00   -0.05      0.20      0.10
```

Formally:

```text
X[t, i]
```

where:

```text
t = timestamp
i = asset / symbol
```

All numerical operators should preserve:

```text
same index
same columns
```

unless the operator explicitly documents otherwise.

Do not silently reorder rows or columns.

---

# 5. Axis Semantics

This distinction is critical.

## 5.1 Element-wise

Operate independently on:

```text
X[t, i]
```

Examples:

```text
abs
neg
sqrt
log
add
sub
mul
div
```

---

## 5.2 Cross-Sectional

Operate across assets at the same timestamp:

```text
X[t, :]
```

Examples:

```text
rank
zscore
demean
scale_l1
winsorize
```

A cross-sectional operator must never mix values from different timestamps.

---

## 5.3 Time-Series

Operate through time independently for each symbol:

```text
X[:, i]
```

Examples:

```text
ts_mean
ts_std
ts_rank
ts_delta
ts_corr
```

A time-series operator must never mix different symbols unless explicitly defined as a binary same-symbol operation.

---

# 6. Dynamic Universe and Missing Data

QuantCard uses a dynamic ADV-based universe.

An asset can therefore be:

```text
active at t1
inactive at t2
active again at t3
```

Inactive or unavailable values should normally be represented as:

```text
NaN
```

Operators must respect `NaN` boundaries.

Do NOT:

```text
forward-fill across inactive periods
backfill from future periods
replace NaN with zero globally
```

unless an operator explicitly defines such behavior.

For cross-sectional operators:

```text
NaN assets are excluded from the calculation
NaN positions remain NaN in the output
```

Example:

```text
BTC = 1.0
ETH = 2.0
SOL = NaN
```

`rank()` ranks BTC and ETH only.

SOL remains:

```text
NaN
```

---

# 7. Core Numerical Policy

## 7.1 NaN

Default policy:

> Preserve missingness unless the operator explicitly transforms it.

Do not silently replace all NaN values with zero.

---

## 7.2 Infinity

Before returning results, operators that can generate infinity should sanitize:

```text
+Inf → NaN
-Inf → NaN
```

Provide a utility:

```python
sanitize_numeric(x)
```

which:

1. Converts positive infinity to NaN.
2. Converts negative infinity to NaN.
3. Preserves existing NaN.
4. Preserves index and columns.

---

## 7.3 Division

Do not allow raw division to silently produce infinity.

Implement:

```python
safe_div(x, y, epsilon=1e-12)
```

Policy:

```text
if abs(y) <= epsilon:
    result = NaN
else:
    result = x / y
```

The exact epsilon should be configurable.

---

## 7.4 Zero Variance

For operations requiring standard deviation or variance:

```text
std == 0
```

should produce:

```text
NaN
```

rather than infinity.

This applies to:

```text
zscore
ts_zscore
ts_beta
correlation
```

where appropriate.

---

# 8. Look-Ahead Bias Rule

This is a hard requirement.

At timestamp `t`, a time-series operator may access only:

```text
t
t - 1
t - 2
...
```

It must never use:

```text
t + 1
t + 2
...
```

For rolling window size `n`, the standard window is:

```text
[t - n + 1, ..., t]
```

The current timestamp is included.

Do not use centered rolling windows.

Do not use future backfilling.

All time-series implementations must have tests proving no look-ahead behavior.

---

# 9. Operator Metadata

Every operator must have a specification.

Implement a typed `OperatorSpec`.

Suggested implementation:

```python
from dataclasses import dataclass
from typing import Callable, Literal

@dataclass(frozen=True)
class OperatorSpec:
    name: str
    category: str
    function: Callable
    arity: int
    axis: str
    requires_window: bool = False
    sign_behavior: str = "NOT_APPLICABLE"
    description: str = ""
```

You may improve the schema if needed, but preserve the concepts.

Recommended categories:

```text
MATHEMATICAL
CROSS_SECTIONAL
TIME_SERIES
STATISTICAL
LOGICAL
```

Recommended axis values:

```text
ELEMENTWISE
CROSS_SECTION
TIME_SERIES
MIXED
```

---

# 10. Sign Behavior Metadata

Every numerical operator should declare one of:

```text
PRESERVE
INVERT
DESTROY
INPUT_DEPENDENT
NOT_APPLICABLE
```

## PRESERVE

Input directional structure is preserved.

Examples:

```text
sign
signed_sqrt
signed_log1p
```

---

## INVERT

Input directional structure is reversed.

Example:

```text
neg
```

---

## DESTROY

Original directional information cannot be recovered.

Examples:

```text
abs
square
```

---

## INPUT_DEPENDENT

Output sign depends on inputs or distributions.

Examples:

```text
add
sub
mul
div
demean
zscore
ts_delta
```

---

## NOT_APPLICABLE

The output sign does not directly represent transformation of long-short direction.

Examples:

```text
ts_corr
ts_cov
ts_argmax
ts_argmin
```

Important:

`sign_behavior` is metadata only.

Do not automatically reject expression combinations solely because of sign behavior.

---

# 11. Package Structure

Implement:

```text
quantcard/
└── operators/
    ├── __init__.py
    ├── math.py
    ├── cross_sectional.py
    ├── time_series.py
    ├── statistical.py
    ├── logical.py
    ├── utils.py
    ├── specs.py
    └── registry.py

tests/
└── operators/
    ├── test_math.py
    ├── test_cross_sectional.py
    ├── test_time_series.py
    ├── test_statistical.py
    ├── test_logical.py
    ├── test_registry.py
    └── test_no_lookahead.py
```

Do not create:

```text
group.py
```

in v1.

---

# 12. Registry System

Implement a central registry.

Example API:

```python
register_operator(spec)
get_operator(name)
get_operators(category=None)
list_operator_names(category=None)
```

A decorator-based registration API is preferred.

Example:

```python
@operator(
    name="ts_mean",
    category="TIME_SERIES",
    arity=1,
    axis="TIME_SERIES",
    requires_window=True,
    sign_behavior="INPUT_DEPENDENT",
)
def ts_mean(x, window, min_periods=None):
    ...
```

The registry must:

1. Reject duplicate names.
2. Validate metadata.
3. Allow category filtering.
4. Return the original callable.
5. Be deterministic.
6. Be easy for a future Alpha Expression Engine to inspect.

---

# 13. Broadcasting and Input Alignment

Binary operators must support:

```text
DataFrame + DataFrame
DataFrame + scalar
scalar + DataFrame
```

For two DataFrames:

```text
index and columns must be aligned explicitly
```

Recommended behavior:

```python
x.align(y, join="outer")
```

However, do not silently hide alignment problems.

The implementation should document the chosen alignment policy and test it.

Preferred v1 policy:

```text
Pandas native alignment
+
result shape is the union of labels
+
non-overlapping entries become NaN
```

The same behavior should apply consistently across binary operators.

---

# 14. Mathematical Operators

Implement the following.

## 14.1 `neg(x)`

Formula:

```text
-x
```

Metadata:

```text
category      = MATHEMATICAL
axis          = ELEMENTWISE
arity         = 1
sign_behavior = INVERT
```

---

## 14.2 `abs(x)`

Formula:

```text
|x|
```

Metadata:

```text
sign_behavior = DESTROY
```

---

## 14.3 `sign(x)`

```text
-1 if x < 0
 0 if x = 0
+1 if x > 0
NaN remains NaN
```

Metadata:

```text
sign_behavior = PRESERVE
```

---

## 14.4 `sqrt(x)`

Formula:

```text
sqrt(x)
```

Policy:

```text
x < 0 → NaN
```

Do not take complex values.

---

## 14.5 `signed_sqrt(x)`

Formula:

```text
sign(x) * sqrt(abs(x))
```

Examples:

```text
signed_sqrt(-4) = -2
signed_sqrt(0)  = 0
signed_sqrt(9)  = 3
```

Sign behavior:

```text
PRESERVE
```

---

## 14.6 `log(x)`

Formula:

```text
ln(x)
```

Policy:

```text
x <= 0 → NaN
```

---

## 14.7 `signed_log1p(x)`

Formula:

```text
sign(x) * log1p(abs(x))
```

Sign behavior:

```text
PRESERVE
```

---

## 14.8 `exp(x)`

Formula:

```text
e^x
```

Sanitize overflow:

```text
Inf → NaN
```

---

## 14.9 `square(x)`

Formula:

```text
x²
```

Sign behavior:

```text
DESTROY
```

---

## 14.10 `power(x, exponent)`

Formula:

```text
x^p
```

Requirements:

- Scalar exponent.
- Handle invalid negative-base / fractional-exponent cases as NaN.
- Sanitize infinities.

---

## 14.11 `clip(x, lower, upper)`

Formula:

```text
min(max(x, lower), upper)
```

Validation:

```text
lower <= upper
```

---

## 14.12 `add(x, y)`

```text
x + y
```

Sign behavior:

```text
INPUT_DEPENDENT
```

---

## 14.13 `sub(x, y)`

```text
x - y
```

---

## 14.14 `mul(x, y)`

```text
x * y
```

---

## 14.15 `div(x, y, epsilon=1e-12)`

Use `safe_div`.

---

# 15. Cross-Sectional Operators

All cross-sectional operators operate independently for each timestamp.

Use:

```text
axis = 1
```

for standard Pandas row-wise operations.

NaN values must be excluded from the calculation and remain NaN.

---

## 15.1 `rank(x)`

Perform cross-sectional percentile rank.

At every timestamp:

```text
rank assets relative to active assets
```

Recommended implementation:

```python
x.rank(axis=1, pct=True)
```

Tie policy:

```text
method="average"
```

Document and test this explicitly.

Output:

```text
(0, 1]
```

for non-NaN observations using Pandas percentile ranking.

Do not force the minimum to exactly zero unless the specification is deliberately changed.

Metadata:

```text
category      = CROSS_SECTIONAL
axis          = CROSS_SECTION
sign_behavior = NOT_APPLICABLE
```

Important:

Standard `rank()` does not preserve the original positive/negative sign.

---

## 15.2 `signed_rank(x)`

Implement a directional rank.

Required semantics:

```text
x < 0 → output < 0
x = 0 → output = 0
x > 0 → output > 0
NaN  → NaN
```

Recommended algorithm per timestamp:

1. Split values into negative, zero, and positive subsets.
2. Rank negative values within the negative subset using percentile ranking.
3. Map negative ranks into `[-1, 0)`.
4. Rank positive values within the positive subset using percentile ranking.
5. Map positive ranks into `(0, 1]`.
6. Keep zeros at zero.
7. Preserve NaN.

One valid mapping is:

```text
negative:
    -rank(abs(x_negative), pct=True)

positive:
    rank(x_positive, pct=True)
```

The exact treatment of ties must use:

```text
method="average"
```

Test all-negative, all-positive, mixed, zeros, and NaN cases.

---

## 15.3 `zscore(x)`

Per timestamp:

```text
(x - mean_cross_section) / std_cross_section
```

Recommended standard deviation:

```text
ddof = 0
```

This must be fixed consistently.

If:

```text
std == 0
```

return NaN for all valid values in that row.

Metadata:

```text
sign_behavior = INPUT_DEPENDENT
```

---

## 15.4 `demean(x)`

Per timestamp:

```text
x_i - mean(x)
```

NaN values excluded from the mean.

---

## 15.5 `scale_l1(x)`

Per timestamp:

```text
x / sum(abs(x))
```

If denominator is zero:

```text
return NaN for valid positions
```

NaN positions remain NaN.

---

## 15.6 `scale_l2(x)`

Per timestamp:

```text
x / sqrt(sum(x²))
```

Zero norm produces NaN for valid positions.

---

## 15.7 `scale_maxabs(x)`

Per timestamp:

```text
x / max(abs(x))
```

Zero maximum produces NaN for valid positions.

---

## 15.8 `winsorize(x, lower_q, upper_q)`

Per timestamp:

```text
lower_q = lower quantile
upper_q = upper quantile
```

Then:

```text
clip values below lower quantile
clip values above upper quantile
```

Validation:

```text
0 <= lower_q < upper_q <= 1
```

Default quantile interpolation method should be documented and tested.

---

# 16. Time-Series Operators

All time-series operators operate independently per symbol.

Use Pandas rolling operations or equivalent vectorized implementations.

Default parameter policy:

```text
window must be a positive integer
```

Recommended default:

```text
min_periods = window
```

This is the safest baseline because incomplete windows do not pretend to have full historical information.

Allow the caller to override `min_periods` where appropriate.

---

## 16.1 `ts_mean(x, window, min_periods=None)`

Rolling mean.

```text
mean(x[t-window+1:t])
```

---

## 16.2 `ts_sum(x, window, min_periods=None)`

Rolling sum.

---

## 16.3 `ts_std(x, window, min_periods=None)`

Rolling standard deviation.

Use:

```text
ddof = 0
```

to match cross-sectional `zscore`.

---

## 16.4 `ts_var(x, window, min_periods=None)`

Rolling variance.

Use:

```text
ddof = 0
```

---

## 16.5 `ts_min(x, window, min_periods=None)`

Rolling minimum.

---

## 16.6 `ts_max(x, window, min_periods=None)`

Rolling maximum.

---

## 16.7 `ts_median(x, window, min_periods=None)`

Rolling median.

---

## 16.8 `ts_rank(x, window, min_periods=None)`

At each timestamp, rank the current value within its own historical window.

Required output:

```text
(0, 1]
```

for valid full windows.

Tie policy:

```text
average
```

NaN policy:

If the current observation is NaN:

```text
output = NaN
```

Do not accidentally rank a future observation.

A correct implementation may use a custom rolling function, but it should remain readable and testable.

---

## 16.9 `ts_delta(x, window)`

Formula:

```text
x[t] - x[t-window]
```

This is not a rolling aggregate.

Require:

```text
window > 0
```

---

## 16.10 `ts_return(x, window)`

Formula:

```text
x[t] / x[t-window] - 1
```

Use safe division.

---

## 16.11 `ts_log_return(x, window)`

Formula:

```text
log(x[t] / x[t-window])
```

Policy:

```text
current <= 0 → NaN
lagged <= 0  → NaN
```

---

## 16.12 `ts_zscore(x, window, min_periods=None)`

Formula:

```text
(x[t] - rolling_mean[t]) / rolling_std[t]
```

Use `ddof=0`.

If rolling standard deviation is zero:

```text
NaN
```

---

## 16.13 `ts_argmax(x, window, min_periods=None)`

Return the location of the maximum within the rolling window.

Fixed indexing convention:

```text
0          = oldest observation
window - 1 = newest observation
```

If the window contains insufficient valid data according to `min_periods`, return NaN.

Tie policy:

```text
first occurrence
```

This must be explicitly implemented and tested.

---

## 16.14 `ts_argmin(x, window, min_periods=None)`

Same convention as `ts_argmax`.

Tie policy:

```text
first occurrence
```

---

## 16.15 `ts_decay_linear(x, window, min_periods=None)`

Linearly weighted rolling average.

For a full window:

```text
weights = [1, 2, ..., window]
```

Therefore:

```text
oldest observation → weight 1
newest observation → weight window
```

Formula:

```text
sum(weights * values) / sum(weights)
```

Missing values:

The preferred v1 policy is:

```text
if valid observations < min_periods:
    NaN
otherwise:
    compute weighted average over valid observations
    using the corresponding positional weights
    and normalize by the sum of weights of valid observations
```

Test this carefully.

---

## 16.16 `ts_backfill(x, window)`

Fill missing values using the most recent valid historical observation.

At timestamp `t`, search only:

```text
t-1, t-2, ..., t-window
```

Do not use the current missing value as a source.

Do not use future values.

If no valid historical observation exists within the window:

```text
NaN
```

This operator must have dedicated no-look-ahead tests.

---

# 17. Statistical Operators

Binary statistical operators operate pairwise by symbol through time.

For:

```text
ts_corr(x, y, window)
```

BTC is correlated with BTC, ETH with ETH, etc.

Do not calculate correlations across symbols.

---

## 17.1 `ts_corr(x, y, window, min_periods=None)`

Rolling Pearson correlation.

Output range:

```text
[-1, 1]
```

If variance is zero or correlation is undefined:

```text
NaN
```

Floating-point results slightly outside the range may be clipped to:

```text
[-1, 1]
```

after calculation.

Sign behavior:

```text
NOT_APPLICABLE
```

---

## 17.2 `ts_cov(x, y, window, min_periods=None)`

Rolling covariance.

Use:

```text
ddof = 0
```

for consistency.

Sign behavior:

```text
NOT_APPLICABLE
```

---

## 17.3 `ts_beta(x, y, window, min_periods=None)`

Formula:

```text
cov(x, y) / var(y)
```

Use safe division.

If:

```text
var(y) <= epsilon
```

return NaN.

---

## 17.4 `ts_regression_residual(x, y, window, min_periods=None)`

For each symbol and timestamp:

```text
x = alpha + beta * y + residual
```

Estimate OLS using only the rolling historical window.

Return the residual of the current observation:

```text
residual[t] = x[t] - (alpha[t] + beta[t] * y[t])
```

Requirements:

- No look-ahead.
- Handle insufficient observations.
- Handle zero variance in `y`.
- Return NaN when regression is undefined.
- Prefer a vectorized implementation if readable.
- A correct slower implementation is acceptable for v1 if it is well-tested.

---

## 17.5 `ts_skew(x, window, min_periods=None)`

Rolling skewness.

Use Pandas or a numerically reliable implementation.

Document the convention.

---

## 17.6 `ts_kurtosis(x, window, min_periods=None)`

Rolling excess kurtosis or raw kurtosis must be chosen explicitly.

QuantCard v1 convention:

```text
EXCESS KURTOSIS
```

Therefore:

```text
normal distribution ≈ 0
```

---

# 18. Logical and Conditional Operators

These operators may return boolean DataFrames or numerical DataFrames depending on the operation.

## 18.1 `greater(x, y)`

```text
x > y
```

## 18.2 `less(x, y)`

```text
x < y
```

## 18.3 `equal(x, y)`

```text
x == y
```

## 18.4 `logical_and(a, b)`

Use this Python-safe name instead of `and`.

## 18.5 `logical_or(a, b)`

Use this Python-safe name instead of `or`.

## 18.6 `logical_not(a)`

Use this Python-safe name instead of `not`.

## 18.7 `where(condition, x, y)`

Equivalent to:

```text
condition ? x : y
```

Required behavior:

```text
True  → x
False → y
NaN condition → NaN
```

The NaN-condition policy may require explicit masking because native NumPy/Pandas behavior can differ.

---

# 19. Operator Public API

The following import style should work:

```python
from quantcard.operators import (
    rank,
    ts_rank,
    ts_mean,
    ts_corr,
    signed_log1p,
)
```

Registry API:

```python
from quantcard.operators.registry import (
    get_operator,
    get_operators,
    list_operator_names,
)
```

Example:

```python
operator = get_operator("ts_mean")

result = operator.function(
    feature_matrix,
    window=20,
)
```

The package `__init__.py` should expose the stable public API.

Do not expose unnecessary internal helpers.

---

# 20. Parameter Validation

Create reusable validation utilities.

Suggested functions:

```python
validate_window(window)
validate_min_periods(window, min_periods)
validate_quantiles(lower_q, upper_q)
validate_clip_bounds(lower, upper)
```

Rules:

## Window

```text
integer
window > 0
```

Reject:

```text
0
-1
1.5
"20"
None
```

unless the public API deliberately supports conversion.

Preferred behavior: strict validation.

## min_periods

```text
1 <= min_periods <= window
```

If omitted:

```text
min_periods = window
```

## Quantiles

```text
0 <= lower_q < upper_q <= 1
```

## Clip bounds

```text
lower <= upper
```

---

# 21. Required Test Strategy

Use `pytest`.

Every operator must have deterministic unit tests.

Do not only test random data.

Use small manually verifiable examples.

---

# 22. Core Test Categories

Every numerical operator should test:

```text
normal input
positive values
negative values
zeros
NaN
constant series
single row
single column
empty-ish valid shapes where applicable
parameter validation
```

Rolling operators additionally test:

```text
window = 1
window = 2
window = full length
window > available history
min_periods behavior
no look-ahead
```

Binary operators test:

```text
DataFrame + DataFrame
DataFrame + scalar
alignment
NaN overlap
zero denominator
```

---

# 23. Mandatory No-Look-Ahead Tests

Implement explicit tests.

Example:

```python
x_original = ...

result_before = ts_mean(x_original, window=3)

x_modified = x_original.copy()
x_modified.loc[future_timestamp] = 999999

result_after = ts_mean(x_modified, window=3)
```

For every timestamp before the modified future timestamp:

```text
result_before == result_after
```

Use this principle for:

```text
ts_mean
ts_sum
ts_std
ts_rank
ts_zscore
ts_corr
ts_decay_linear
ts_backfill
ts_regression_residual
```

This is mandatory.

---

# 24. Cross-Sectional Isolation Tests

Cross-sectional operators must not be affected by values from another timestamp.

Example:

1. Compute `rank(x)`.
2. Modify all symbols at timestamp `t+1`.
3. Verify rank output at timestamp `t` is unchanged.

Apply this concept to:

```text
rank
signed_rank
zscore
demean
scale_l1
scale_l2
scale_maxabs
winsorize
```

---

# 25. Example Acceptance Tests

## `rank`

Input:

```text
t1:
BTC = 1
ETH = 2
SOL = 3
```

Expected using percentile ranking:

```text
BTC = 1/3
ETH = 2/3
SOL = 1
```

---

## `demean`

Input:

```text
[1, 2, 3]
```

Mean:

```text
2
```

Expected:

```text
[-1, 0, 1]
```

---

## `scale_l1`

Input:

```text
[-2, 1, 3]
```

Absolute sum:

```text
6
```

Expected:

```text
[-2/6, 1/6, 3/6]
```

---

## `ts_delta`

Input:

```text
[1, 2, 4, 7]
```

Window:

```text
2
```

Expected:

```text
[NaN, NaN, 3, 5]
```

because:

```text
4 - 1 = 3
7 - 2 = 5
```

---

## `ts_argmax`

Input:

```text
[1, 5, 3]
```

Window:

```text
3
```

Expected at final timestamp:

```text
1
```

because:

```text
0 = oldest → 1
1 = middle → 5  ← maximum
2 = newest → 3
```

---

## `ts_decay_linear`

Input:

```text
[1, 2, 3]
```

Window:

```text
3
```

Weights:

```text
[1, 2, 3]
```

Expected:

```text
(1*1 + 2*2 + 3*3) / 6
= 14 / 6
```

---

# 26. Implementation Quality Requirements

The implementation must:

- Use type hints.
- Have docstrings for public operators.
- Avoid duplicated logic.
- Centralize validation.
- Centralize numerical sanitation.
- Prefer vectorized Pandas/NumPy operations.
- Avoid row-by-row Python loops where a clear vectorized alternative exists.
- Allow a readable custom implementation when vectorization would obscure correctness.
- Preserve DataFrame labels.
- Avoid mutation of input DataFrames.
- Return new objects.
- Be deterministic.

---

# 27. Performance Requirements

Do not prematurely optimize, but avoid obviously inefficient implementations.

Preferred:

```text
Pandas vectorized operations
NumPy vectorization
rolling()
group-free axis operations
```

Potentially slower operators:

```text
ts_rank
ts_argmax
ts_argmin
ts_decay_linear
ts_regression_residual
```

may initially use carefully tested rolling/custom implementations.

Before adding Numba, Polars, or another backend:

1. Build correct Pandas implementation.
2. Benchmark.
3. Add optimization only where justified.
4. Ensure identical semantics through tests.

---

# 28. Error Handling

Use meaningful exceptions.

Examples:

```text
ValueError
TypeError
```

Do not silently coerce invalid parameters.

Examples:

```text
window=0          → ValueError
window=-5         → ValueError
window=3.5        → TypeError or ValueError
lower_q > upper_q → ValueError
lower > upper     → ValueError
```

---

# 29. Documentation Requirements

Every public operator docstring should include:

```text
Purpose
Formula / semantics
Parameters
Axis
NaN behavior
Edge cases
Return type
Examples
Sign behavior where relevant
```

Example:

```python
def ts_delta(x: pd.DataFrame, window: int) -> pd.DataFrame:
    \"\"\"Calculate historical change for each symbol.

    Formula:
        x[t] - x[t-window]

    Axis:
        Time-series per symbol.

    Parameters
    ----------
    x:
        DataFrame indexed by timestamp with symbols as columns.
    window:
        Positive integer lag.

    Returns
    -------
    pd.DataFrame
        Matrix with the same index and columns as x.
    \"\"\"
```

---

# 30. Definition of Done

The implementation is complete only when:

```text
✓ All required modules exist
✓ All operators are implemented
✓ All operators are registered
✓ Duplicate registration is rejected
✓ Public imports work
✓ Parameter validation exists
✓ NaN behavior is tested
✓ Zero denominator behavior is tested
✓ Zero variance behavior is tested
✓ Cross-sectional isolation tests pass
✓ No-look-ahead tests pass
✓ Unit test suite passes
✓ Input DataFrames are not mutated
✓ Public docstrings exist
✓ Package structure matches this specification
```

---

# 31. Final Operator Inventory

Implement exactly this initial set.

```text
MATHEMATICAL
├── neg
├── abs
├── sign
├── sqrt
├── signed_sqrt
├── log
├── signed_log1p
├── exp
├── square
├── power
├── clip
├── add
├── sub
├── mul
└── div

CROSS_SECTIONAL
├── rank
├── signed_rank
├── zscore
├── demean
├── scale_l1
├── scale_l2
├── scale_maxabs
└── winsorize

TIME_SERIES
├── ts_mean
├── ts_sum
├── ts_std
├── ts_var
├── ts_min
├── ts_max
├── ts_median
├── ts_rank
├── ts_delta
├── ts_return
├── ts_log_return
├── ts_zscore
├── ts_argmax
├── ts_argmin
├── ts_decay_linear
└── ts_backfill

STATISTICAL
├── ts_corr
├── ts_cov
├── ts_beta
├── ts_regression_residual
├── ts_skew
└── ts_kurtosis

LOGICAL / CONDITIONAL
├── greater
├── less
├── equal
├── logical_and
├── logical_or
├── logical_not
└── where
```

Total group operators:

```text
0
```

Group operators are explicitly deferred.

---

# 32. Recommended Execution Plan for the AI Agent

Execute the implementation in this order.

## Step 1

Inspect the existing QuantCard repository.

Identify:

```text
package root
existing data abstractions
existing test framework
existing coding style
```

Do not overwrite unrelated code.

---

## Step 2

Create the operator package structure.

Implement:

```text
specs.py
registry.py
utils.py
```

Write tests for these first.

---

## Step 3

Implement mathematical operators.

Run tests.

---

## Step 4

Implement cross-sectional operators.

Pay special attention to:

```text
axis correctness
NaN handling
constant rows
dynamic universe behavior
```

Run tests.

---

## Step 5

Implement time-series operators.

Before considering performance optimization, prove:

```text
no look-ahead
correct rolling boundaries
correct min_periods behavior
```

Run tests.

---

## Step 6

Implement statistical operators.

Pay particular attention to:

```text
zero variance
alignment
rolling regression edge cases
```

Run tests.

---

## Step 7

Implement logical / conditional operators.

Explicitly test:

```text
NaN conditions
alignment
scalar broadcasting
```

---

## Step 8

Integrate all operators with the registry.

Verify:

```text
get_operator(name)
get_operators(category)
list_operator_names()
```

---

## Step 9

Run the complete test suite.

Fix all failures.

Do not mark the task complete with failing or skipped core tests.

---

# 33. Final Engineering Principle

The goal is NOT to build the largest possible operator library.

The goal is:

> Build a small, mathematically explicit, numerically safe, thoroughly tested, composable foundation for QuantCard's future Alpha Expression Engine and AutoAlpha pipeline.

Correctness and semantic consistency are more important than operator count.

Do not add undocumented operators.

Do not add group operators.

Do not introduce look-ahead bias.

Do not silently hide invalid numerical operations.

When uncertain, choose the implementation that is easiest to verify, test, and maintain.
