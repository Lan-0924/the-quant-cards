# Backend API

Base path `/api/v1`. JSON throughout. Only the Next.js proxy calls the backend. Browsers call the
same routes under `/api/studio/...` on the frontend origin, and the proxy forwards them.

## Authentication layers

| Layer | Header | Required on |
| --- | --- | --- |
| Proxy key | `X-API-Key: <STUDIO_API_KEY>` (constant-time comparison) | every route except `GET /health` |
| User identity | `X-Studio-Identity: <HS256 JWT>`: `iss=studio-proxy`, `aud=studio-backend`, `sub`, `email`, `name`, `provider`, `iat`, `exp` (lifetime ≤ 60 s, max age 120 s, leeway 10 s) | alphas, simulations, comparisons, `auth/*` |
| Client IP | `X-Studio-Client-IP` | read only on key-authenticated requests (rate limiting) |

- An authenticated request creates the user if it does not exist (first sign-in) and refreshes
  the profile at most every 5 minutes.
- `provider=dev` identities, from the local test sign-in, are refused when `STUDIO_ENV=production`.
- A disabled account gets `403 account_disabled` everywhere.

## Errors

Every error uses the same shape:

```json
{ "error": { "code": "user_queue_limit", "message": "…", "span": [5, 8], "details": { } } }
```

- `span` (character offsets into the expression) is present on expression errors.
- `503` and `429` responses carry `Retry-After`.

| Status | Codes (examples) |
| --- | --- |
| 401 | `invalid_api_key` (missing or wrong key), `sign_in_required`, `identity_expired`, `identity_invalid`, `identity_unconfigured` |
| 403 | `account_disabled` |
| 404 | `simulation_not_found`, `alpha_not_found`, `dataset_not_found`, `group_not_found`. Another user's object also answers 404 |
| 409 | `result_not_ready`, `not_cancellable`, `version_unchanged`, `version_mismatch` |
| 413 | `payload_too_large` (request body over 64 KB) |
| 422 | `invalid_expression` (with `span` and `details.diagnostics`), `invalid_comparison`, request validation |
| 429 | `rate_limited`, `user_queue_limit`, `user_daily_limit`, `alpha_limit`, `version_limit` |
| 503 | `workers_offline`, `overloaded`, `queue_full`, `daily_capacity`, `daily_compute` |
| 500 | `internal_error` (generic; details only in server logs) |

## Endpoints

### Public (proxy key only)

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/health` | liveness + DB check; no key |
| GET | `/status` | `accepting_jobs`, reason code, queue depth/limit, running, worker slots, jobs today/limit |
| GET | `/registry/language` | Bundle for the editor: operators (signature, params, defaults), datafields, aggregations, limits |
| GET | `/registry/operators`, `/registry/operators/{name}` | Operator docs (summary, parameters, sections, examples, source location) |
| GET | `/registry/datafields`, `/registry/datafields/{name}` | Datafield docs (formula, inputs, unit, aggregations available on this server) |
| POST | `/expressions/validate` | `{expression}` → `valid`, `canonical`, `pretty`, `alpha_id`, diagnostics with spans, depth, node count, lookback, fields, operators |
| POST | `/expressions/format` | `{expression}` → `{canonical, pretty}` or 422 |
| GET | `/datasets`, `/datasets/{id}` | Coverage, presets, fixed methodology, universe method and monthly member counts |

### Account

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/auth/sync` | Called by the Auth.js `signIn` callback; creates or updates the user → `{user, created}` |
| GET | `/auth/me` | Profile + quota usage |
| DELETE | `/auth/account` | Body `{"confirm": "DELETE"}`; deletes the user, alphas and simulations → 204 |

### Simulations

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/simulations` | `{expression, settings: {dataset?, universes[], start, end, cost_bps}, label?, alpha_version_id?}` → 202 `{group_id, canonical, simulations[]}`. One simulation per universe |
| GET | `/simulations` | Filters `status`, `universe`, `alpha_id`, `group_id`, `q`; `limit` ≤ 200, `offset` |
| GET | `/simulations/{id}` | Detail incl. settings, fixed methodology, data fingerprint, code commit, queue position |
| GET | `/simulations/{id}/result?resolution=1h\|1d` | `{t: [epoch s], equity: [...], notes: [...]}`; `1d` = last value of each UTC day |
| POST | `/simulations/{id}/cancel` | Queued simulations only |

`alpha_version_id` links a run to a saved version. The canonical expression must equal that
version's expression (`409 version_mismatch` otherwise). The label then defaults to `"<name> v<n>"`.

### Alpha library

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/alphas?q=&limit=&offset=` | Latest version, version and run counts, last completed result |
| POST | `/alphas` | `{name, hypothesis?, expression, note?}`; expression must be valid; stored canonical as v1 |
| GET | `/alphas/{id}` | Plus all versions (newest first) |
| PATCH | `/alphas/{id}` | `{name?, hypothesis?}` |
| POST | `/alphas/{id}/versions` | `{expression, note?}`; 409 if unchanged |
| POST | `/alphas/{id}/duplicate` | `{name?}`; copies the latest version |
| DELETE | `/alphas/{id}` | 204; simulations are kept and detached |

### Comparisons

| Method | Path | Notes |
| --- | --- | --- |
| POST | `/comparisons` | `{simulation_ids: [2..8]}` **or** `{group_id}`, `resolution` `1d` (default) or `1h` → completed simulations with their curves |

The interactive OpenAPI UI (`/docs`) is served only outside production (`STUDIO_ENABLE_DOCS`).
