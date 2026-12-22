# Operators

> The generated reference is [OPERATORS.md](OPERATORS.md) (`scripts/generate_docs.py`). The app serves the same content live from the registry (`/docs`). The text below is the 2026-12-05 audit snapshot.

**Source of truth:** the runtime registry in `quantcards/operators/registry.py` (`get_operators()`).
The full specification is in `docs/specs/operator_library_spec.md` and
`docs/specs/operator_spec_addendum_v1.1.md`, both at the repository root. The studio will serve this
catalogue from the registry at runtime. The table below is a snapshot taken 2026-12-05
(52 operators) and does not replace the registry.

Rules (project conventions):
- Each operator works element-wise, cross-sectionally or as a time series; axes are never mixed.
- Rolling windows are right-aligned, so there is no look-ahead.
- NaN means unknown or out of universe.

In the tables, *Arity* counts matrix operands only. Scalar parameters are passed as `key=value`.

## Mathematical (element-wise)
| Name | Arity | Params | Description |
| --- | --- | --- | --- |
| `abs` | 1 | - | Absolute value. |
| `add` | 2 | - | Element-wise addition. |
| `clip` | 1 | lower, upper | Clamp values into [lower, upper]. |
| `div` | 2 | epsilon | Element-wise division guarded against small denominators. |
| `exp` | 1 | - | Exponential; overflow sanitised to NaN. |
| `log` | 1 | - | Natural logarithm; non-positive input yields NaN. |
| `mul` | 2 | - | Element-wise multiplication. |
| `neg` | 1 | - | Arithmetic negation. |
| `power` | 1 | exponent | Raise to a scalar exponent. |
| `sign` | 1 | - | Sign as -1 / 0 / +1. |
| `signed_log1p` | 1 | - | Direction-preserving log compression. |
| `signed_sqrt` | 1 | - | Direction-preserving square-root compression. |
| `sqrt` | 1 | - | Square root; negative input yields NaN. |
| `square` | 1 | - | Square. |
| `sub` | 2 | - | Element-wise subtraction. |

## Cross-sectional (per timestamp, across symbols)
| Name | Arity | Params | Description |
| --- | --- | --- | --- |
| `demean` | 1 | - | Subtract the cross-sectional mean. |
| `rank` | 1 | - | Cross-sectional percentile rank. |
| `scale_l1` | 1 | - | Scale each row to unit L1 norm. |
| `scale_l2` | 1 | - | Scale each row to unit L2 norm. |
| `scale_maxabs` | 1 | - | Scale each row by its largest absolute value. |
| `signed_rank` | 1 | - | Direction-preserving cross-sectional rank. |
| `winsorize` | 1 | lower_q, upper_q | Clip each row at cross-sectional quantiles. |
| `zscore` | 1 | - | Cross-sectional standardisation. |

## Time series (per symbol, rolling)
| Name | Arity | Params | Description |
| --- | --- | --- | --- |
| `ts_argmax` | 1 | window, min_periods | Position of the rolling maximum inside the window. |
| `ts_argmin` | 1 | window, min_periods | Position of the rolling minimum inside the window. |
| `ts_backfill` | 1 | window | Fill gaps from the most recent valid past observation. |
| `ts_decay_linear` | 1 | window, min_periods | Linearly weighted rolling mean, newest observation heaviest. |
| `ts_delta` | 1 | window | Difference against the value `window` bars ago. |
| `ts_log_return` | 1 | window | Log return over `window` bars. |
| `ts_max` | 1 | window, min_periods | Rolling maximum. |
| `ts_mean` | 1 | window, min_periods | Rolling mean. |
| `ts_median` | 1 | window, min_periods | Rolling median. |
| `ts_min` | 1 | window, min_periods | Rolling minimum. |
| `ts_rank` | 1 | window, min_periods | Percentile rank of the current value within its own window. |
| `ts_return` | 1 | window | Simple return over `window` bars. |
| `ts_std` | 1 | window, min_periods | Rolling standard deviation (ddof=0). |
| `ts_sum` | 1 | window, min_periods | Rolling sum. |
| `ts_var` | 1 | window, min_periods | Rolling variance (ddof=0). |
| `ts_zscore` | 1 | window, min_periods | Rolling z-score (ddof=0). |

## Statistical (per symbol, rolling)
| Name | Arity | Params | Description |
| --- | --- | --- | --- |
| `ts_beta` | 2 | window, min_periods | Rolling OLS slope of x on y, pairwise by symbol. |
| `ts_corr` | 2 | window, min_periods | Rolling Pearson correlation, pairwise by symbol. |
| `ts_cov` | 2 | window, min_periods | Rolling covariance (ddof=0), pairwise by symbol. |
| `ts_kurtosis` | 1 | window, min_periods | Rolling excess kurtosis (sample, bias-corrected). |
| `ts_regression_residual` | 2 | window, min_periods | Residual of a rolling OLS of x on y. |
| `ts_skew` | 1 | window, min_periods | Rolling skewness (sample, bias-corrected). |

## Logical (element-wise; boolean output is 1.0 / 0.0 / NaN)
| Name | Arity | Params | Boolean output | Description |
| --- | --- | --- | --- | --- |
| `equal` | 2 | - | yes | x == y |
| `greater` | 2 | - | yes | x > y |
| `less` | 2 | - | yes | x < y |
| `logical_and` | 2 | - | yes | Conjunction |
| `logical_not` | 1 | - | yes | Negation |
| `logical_or` | 2 | - | yes | Disjunction |
| `where` | 3 | - | | Ternary select: condition ? x : y |

AutoAlpha leaves some operators out of *random search* by default (`DEFAULT_EXCLUDED` in
`quantcards/autoalpha/search_space.py`): `equal, power, exp, square, clip, ts_backfill,
logical_and, logical_or, logical_not, where, div`. These are still valid in hand-written
expressions. The studio may show a warning for them but must not reject them.
