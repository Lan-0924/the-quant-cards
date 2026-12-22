# Testing report

These checks ran on the development machine (Windows 11, Python 3.12, Node 22.19) on
2026-12-05, on branch `alpha-research-studio`. The data-dependent tests read the real
`research_data/cache/matrix/`.

## Summary

| Check | Result |
| --- | --- |
| Backend pytest, everything except `slow` | **144 passed** (15 s) |
| Backend pytest, `slow` (worker supervisor, parity sweep, …) | **6 passed** (116 s) |
| Frontend vitest | **69 passed** (11 files) |
| `npm run lint` (eslint) | clean |
| `npm run typecheck` (`tsc --noEmit`) | clean |
| `npm run build` (Next.js 16 production build) | succeeds; 17 routes + proxy |
| `scripts/generate_docs.py --check` | generated operator and datafield docs are current |
| Repository `tests/test_project_layout.py` (root venv) | **11 passed**, so the existing project is unaffected |
| `git diff --name-only main...HEAD` outside `alpha_research_studio/` | **0 files** |
| Matrix cache before vs after all runs (size + mtime_ns) | **209 files, 0 changed** |
| Capacity benchmark | **incomplete**: 39/40 cold jobs ([BENCHMARK_REPORT](operations/BENCHMARK_REPORT.md)) |

Two warnings come from third-party packages (FastAPI telemetry import, Starlette `TestClient`
deprecation). They do not come from studio code. pytest treats `RuntimeWarning` as an error, and
none occurred.

## Backend tests (150)

| File | Tests | What it covers |
| --- | --- | --- |
| `test_expression.py` | 66 | **Lexer, parser and validator:** spans; unknown operator, datafield or aggregation; arity; parameters; limits. **Canonical formatter.** **Repository equivalence:** all 479 pool expressions parse and round-trip to the stored canonical string, and `to_quantcard().to_dict()` equals the stored node. Random trees from the AutoAlpha search space round-trip too. No `eval`. |
| `test_foundation.py` | 25 | **Health and config:** health leaks nothing; production config refuses weak or missing secrets and the synthetic provider. **Proxy key:** 401 without it. **Identity JWT:** valid, expired, wrong signature, wrong audience and missing. **Accounts:** `auth/sync` create and update without duplicates; disabled account → 403. **Trusted IP:** `X-Forwarded-For` ignored. **Requests:** body-size limit. |
| `test_simulation_api.py` | 16 | **Running:** submit, run and result; deterministic re-runs; job metrics ledger. **History:** batches and filters. **Errors and tenancy:** invalid input; tenancy (another user's objects → 404); cancel; safe error messages. **Admission:** per-user 429 limits; global 503s (`queue_full`, `daily_capacity`, `daily_compute`, `workers_offline`, `overloaded`); 12 concurrent submissions never exceed the queue limit. **Failure handling:** orphan recovery; a late completion after timeout is rejected. **Supervisor** (slow): timeout kill and crash respawn. |
| `test_registry_api.py` | 11 | **Coverage:** the operator and datafield docs match the live QuantCard registry and the cached matrices exactly. **API:** public endpoints, validate and format, rate limiting. |
| `test_simulation.py` | 10 | **Metrics and runner:** hand-computed metrics; too few assets; the runner equals a direct `backtest_alpha` call; determinism. **Supporting pieces:** series encode/decode; settings validation; the read-only provider leaves the data directory byte-identical. **Parity:** 4 random pool alphas per universe reproduce the stored in-sample Sharpe to 1e-3 with the pool's own period bounds. |
| `test_library.py` | 9 | **Alpha library:** CRUD, versions (`version_unchanged`), duplicate. **Linking and limits:** delete detaches simulations; `version_mismatch` on submit; comparisons; per-user and per-alpha limits. **Accounts and rate limits:** account deletion cascades; per-user rate limit on private reads. |
| `test_database.py` | 5 | **Migrations:** Alembic `upgrade head` on an empty DB matches the models. **Pragmas:** WAL, foreign keys, busy timeout. **Values:** UTC timestamps; naive datetimes rejected. |
| `test_backup.py` | 3 | **Online backup and restore:** backup while another thread writes, then verify and restore, with data and the application usable afterwards. **Retention:** rejects foreign files. **CLI:** restore requires `--services-stopped`. |
| `test_datasets.py` | 3 | **Universe docs:** checked against the repository's universe config (parsed with `ast`). **Endpoints:** dataset endpoints expose no filesystem paths. **Real statistics:** U20 150/20/25 and U100 392/59/119 symbols. |
| `test_isolation.py` | 2 | **Isolation:** no path outside `alpha_research_studio/` differs from `main`. **No dynamic execution:** no `eval`, `exec` or `pickle` in studio code. |

## Frontend tests (69)

| File | Tests | What it covers |
| --- | --- | --- |
| `lib/server/forward.test.ts` | 15 | **Proxy:** forwards only safe headers and adds the API key and identity token; no identity for anonymous requests even if the browser sends one; client IP from the edge's `x-forwarded-for` / `x-real-ip`; Origin (CSRF) check on state-changing methods; backend path validation; only `content-type` and `retry-after` returned to the browser. |
| `lib/routes.test.ts` | 14 | Private-route matching used by `proxy.ts` redirects; the optional maintenance basic-auth gate |
| `lib/editor/language.test.ts` | 9 | Editor language helpers: call/argument context, completion of operators (snippets), aggregations and parameters, hover documentation, span → marker positions |
| `components/simulation/simulation-ui.test.tsx` | 6 | **MetricCards:** exactly 4 metrics. **RunPanel:** anonymous prompt; submit → navigate; 503 busy with retry hint; 429 limit message; settings validation. |
| `lib/api/client.test.ts` | 5 | API client: same-origin calls, structured errors with span and `Retry-After`, quota and sign-in errors, non-JSON and network failures |
| `lib/simulation/settings.test.ts` | 4 | Settings validation and presets |
| `lib/format.test.ts` | 3 | Metric formatting |
| `auth.test.ts` | 6 | Google `signIn` callback: a verified account is synced; unverified or missing `email_verified`, missing e-mail or subject, and unknown providers are refused without calling the backend |
| `lib/server/sync.test.ts` | 3 | Account sync on sign-in: posts a signed identity with the proxy key; refuses sign-in when the backend rejects or is unreachable, or the frontend is misconfigured |
| `lib/server/identity.test.ts` | 2 | Identity JWT: HS256 token accepted by the backend contract; not verifiable with another secret |
| `app/compare/comparison.test.ts` | 2 | Comparison series naming |

## End-to-end runs (manual, through the Next.js proxy, local test identity)

Phases 3 and 4 were checked against the real dataset. The stack was `uvicorn` + worker
(2 children) + `next start`:

- **Batch:**
  - The canonical example ran on U20–U100: about 4–5 s per job.
  - All four metrics and the equity curve were returned.
  - A re-run gave identical metrics.
- **Library and comparison:**
  - Saved an alpha.
  - Linked U20/U100 runs on the Test period ("Shadow vs body v1").
  - The comparison returned 182 daily points.
- **Security:**
  - Anonymous requests got 401 from the API and a 307 redirect to `/signin` on private pages.
  - A cross-origin POST got 403.
- **Pages:** all pages returned 200 when signed in.

## Not tested

The full list is in [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md):

- **Browser interaction:** in-browser interaction with Monaco and Plotly. The browser extension
  could not reach localhost.
- **Google sign-in:** real Google OAuth (no client exists yet); the callback logic is unit-tested
  with a mocked Google profile.
- **Deployment:** Vercel or Linux deployment, including the per-child memory cap (`RLIMIT_AS`).
- **PostgreSQL:** the code paths are untested.
- **Benchmark:** the sequential-stability and parallel stages.
