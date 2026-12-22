# Expression language

> The full language reference is [EXPRESSION_SPECIFICATION.md](EXPRESSION_SPECIFICATION.md). The text below is the 2026-12-05 audit note.

The studio uses the existing QuantCards expression form unchanged. The canonical string produced by
`quantcards.autoalpha.ast_nodes.Node.to_string()` is an alpha's identity in the published pools.
The studio must parse and print exactly this form.

## Canonical grammar (derived from `to_string()`)

```ebnf
expr      = operator_call | datafield | constant ;
operator_call = name "(" expr { ", " expr } { ", " param } ")" ;
param     = name "=" value ;              (* scalar params come after all operands *)
datafield = feature ":" aggregation ;     (* e.g. close:last, volume:sum *)
constant  = number ;                      (* printed with Python's "%g" format: 2.0 → 2 *)
name      = registered operator name ;    (* see ../operators/README.md *)
value     = number | quoted string ;
```

Examples taken from `artifacts/quantcards/alpha_pool/*/alpha_pool.json`:

```text
ts_rank(zscore(body_ratio:last), window=72)
ts_corr(scale_l2(average_trade_size:min), scale_l1(low:min), window=24)
sub(signed_rank(upper_shadow_ratio:last), winsorize(body_ratio:last))
```

Semantics enforced by the existing AST (`OperatorNode.__post_init__`):

- **Operand count** must equal the operator's `arity`.
- **`window`**: operators with `requires_window` must have a `window` param.
- **Feature identity**: a feature's aggregation is part of its identity, so `close:last` ≠ `close:mean`.
- **Signs**: AutoAlpha *negates* negative-IC alphas instead of dropping them. In the pool, `sign` is
  stored next to the expression. The studio's simulate-as-written path applies no sign.

## Gap: no string parser exists

The repository can print expressions and rebuild them from the JSON `node`, but it cannot parse a
**string**. The studio will add a parser inside `backend/` that tokenises, parses and builds the
existing `Node` classes. It will not change `ast_nodes.py`.

Requirements for that parser:

1. **Round trip**: for all 479 stored pool alphas, `parse(expression).to_string() == expression`
   and `parse(expression).to_dict() == node`.
2. **Tolerant input, canonical output**: accept whitespace variations and bare feature names
   (meaning `:last`), but always print the canonical form.
3. **Errors** name the position and cause, for example an unknown operator or feature, an arity
   mismatch, a missing `window` or an unknown aggregation.
4. **Look-ahead**: parsed trees can be checked with `executor.validate_no_lookahead`.
   `Node.lookback` gives the warm-up length.

## BRAIN-inspired extensions (proposals, not yet decided)

- **Infix arithmetic** (`a + b`, `-a`): sugar that desugars to `add`/`sub`/`mul`/`div`/`neg`.
  The canonical form stays prefix.
- **Simulation settings** (decay, truncation, neutralisation): applied as studio-side transforms,
  not as new operators in the registry (see [integration strategy](../architecture/DATA_INTEGRATION.md)).
