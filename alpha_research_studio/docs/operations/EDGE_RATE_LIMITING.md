# Edge rate limiting (Vercel Firewall)

**Decision (2026-12-05):** use **Vercel WAF rate limiting**.

The frontend already runs on Vercel, so this needs no DNS change, no extra proxy and no code.
It blocks abusive clients at Vercel's edge, before they reach the Next.js functions or the
backend. The backend's in-process limiter ([RATE_LIMITING.md](RATE_LIMITING.md)) stays in place
behind it.

## Plan limits (Vercel documentation, checked 2026-12-05)

| | Hobby | Pro |
| --- | --- | --- |
| Rate-limit rules per project | 1 (counts toward 3 custom rules) | up to 40 |
| Keys | IP, JA4 digest | IP, JA4 digest |
| Algorithm, window | fixed window, 10 s – 10 min | fixed window, 10 s – 10 min |
| Included | first 1 000 000 allowed rate-limited requests per month | same |

Requests that a rate-limit rule inspects and allows count toward the included million. Beyond it,
Vercel bills each additional million allowed requests. Match the rule to `/api/` paths only, not
to pages and static files.

Sources:
- [WAF Rate Limiting](https://vercel.com/docs/vercel-firewall/vercel-waf/rate-limiting)
- [Usage & Pricing for Vercel WAF](https://vercel.com/docs/vercel-firewall/vercel-waf/usage-and-pricing)
- [Rate limiting now available on Hobby](https://vercel.com/changelog/rate-limiting-now-available-on-hobby-with-higher-included-usage-on-pro)

## Rules to create

Go to Vercel → the studio project → **Firewall** → **Configure** → **New rule**.

### Hobby: one rule

| Field | Value |
| --- | --- |
| Name | `studio-api-per-ip` |
| If | Request Path **starts with** `/api/` |
| Then | **Rate limit**: fixed window **60 s**, **240 requests**, key **IP** |
| Action on exceed | **429** (Too Many Requests) |

240 per minute per IP is well above normal use:

- the editor validates once per 350 ms pause in typing (at most about 170 per minute while typing
  continuously);
- an open result page polls every 1.5 s while the job runs (40 per minute);
- the header status check runs every 30 s.

The edge rule is a coarse cap per IP. The backend's finer per-scope limits stay in force behind
it (validate 120/min, default 300/min, submit 20/min).

### Pro: split rules

| Name | Path starts with | Limit (per IP, 60 s) | Why |
| --- | --- | --- | --- |
| `studio-auth` | `/api/auth/` | 30 | sign-in flow; slows down account-creation abuse |
| `studio-api` | `/api/studio/` | 240 | everything else the app calls |

## After enabling

1. **Normal use:** open the site, type in the editor and run a simulation. There should be no 429s.
2. **Blocking:** fire a burst of about 300 requests to `https://<domain>/api/studio/status` from
   one machine.
   The edge should return 429 after the limit.
3. **Usage:** watch the Firewall tab's usage for the first weeks. If the included requests run
   low, narrow the rule to `POST` requests or to `/api/studio/expressions/` and
   `/api/studio/simulations`.
