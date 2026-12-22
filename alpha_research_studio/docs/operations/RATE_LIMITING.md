# Rate limiting

## What is implemented

`backend/studio/ratelimit.py` implements an **in-process token bucket**. Each bucket holds
`per_minute` tokens, refills continuously and is keyed by `(scope, key)`. A request that finds
its bucket empty gets `429 rate_limited` with `Retry-After`. At most 100 000 keys are kept, and
the least recently used keys are evicted.

| Scope | Key | Endpoints | Setting (default/min) |
| --- | --- | --- | --- |
| `validate` | client IP | `POST /expressions/validate`, `/expressions/format` | `STUDIO_RATE_VALIDATE_PER_MIN` (120) |
| `default` | client IP | `/registry/*`, `/datasets/*`, `/status` | `STUDIO_RATE_DEFAULT_PER_MIN` (300) |
| `auth_sync` | client IP | `POST /auth/sync` | `STUDIO_RATE_SYNC_PER_MIN` (30) |
| `user_default` | user id | `/alphas/*`, `/simulations/*`, `/comparisons`, `/auth/me` | `STUDIO_RATE_DEFAULT_PER_MIN` (300) |
| `submit` | user id | `POST /simulations` (in addition to `user_default`) | `STUDIO_RATE_SUBMIT_PER_MIN` (20) |

The rate limiter protects request handling. Compute is protected separately, by admission
control (per-user quotas and global queue and compute limits; see
[CAPACITY_AND_LIMITS.md](CAPACITY_AND_LIMITS.md)).

## Which client IP is trusted

1. The browser talks only to the Next.js app. On Vercel, the edge proxy writes
   `x-forwarded-for` / `x-real-ip` and overwrites any value sent by the client.
2. The Next.js proxy (`frontend/src/lib/server/forward.ts`) takes the first `x-forwarded-for`
   address (or `x-real-ip`) and sends it to the backend as `X-Studio-Client-IP`. It drops every
   incoming `X-Studio-*` header from the browser.
3. The backend (`studio/security.py::client_ip`) reads `X-Studio-Client-IP` **only after the
   `X-API-Key` check passed**, and only if the value parses as an IP address. Otherwise it uses the
   TCP peer address. It never reads `X-Forwarded-For` or `Forwarded`. Run uvicorn **without**
   `--proxy-headers`.

Server-rendered pages (documentation, dataset explorer) call the backend from the Vercel
function without a client IP, so they share the bucket of the function's egress address. Those
responses are cached by Next.js (`revalidate` 300–600 s), so this bucket is rarely used.

## Limitations (accepted for the single-instance MVP)

- **Memory only:** counters are lost on restart, so a restart resets every bucket.
- **Single process:** the API must run as **one** uvicorn process (`--workers 1`). With several
  processes each one has its own counters, which multiplies the effective limit.
- **Single host:** counters are not shared between hosts or instances, so horizontal scaling
  needs a shared limiter first.
- **No distributed-attack protection:** an attacker with many IPs gets a bucket per IP. Per-user
  buckets and admission control cap the compute a single account can use, but not the number of
  accounts. Any Google account can sign in.
- **Trust in Vercel's headers:** the client IP is only as trustworthy as Vercel's edge headers.
  With a different host in front of Next.js, review `clientIpFrom` first.

## Upgrade path (before heavy public traffic)

1. **Edge rate limiting (chosen):** Vercel Firewall rate-limit rules on `/api/` paths; see
   [EDGE_RATE_LIMITING.md](EDGE_RATE_LIMITING.md).
2. **Shared limiter:** replace `TokenBucketLimiter` with a Redis-backed one (fixed or sliding
   window with `INCR` + `EXPIRE`) or with a database-backed one. The `limiter.hit(scope, key,
   per_minute, cost)` interface stays the same.
3. **Account-level abuse controls:** set `users.disabled = 1` for abusive accounts (the backend
   then returns `403` everywhere), and lower the per-user quotas if needed.
