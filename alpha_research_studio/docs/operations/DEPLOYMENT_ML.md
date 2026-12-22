# Hosting the backend on the `ml` server

**Decision (owner, 2026-12-05):** the studio backend (API + simulation worker) runs on the `ml`
research server. Nothing has been done there. The steps below are manual. The studio build
brief forbids automated SSH access to, or deployment on, the QuantCard server.

[DEPLOYMENT_BACKEND.md](DEPLOYMENT_BACKEND.md) has the generic procedure. This page lists what is
specific to `ml`.

## Constraints on `ml`

- **Paper trading keeps running untouched.** It runs from the pre-consolidation repository
  layout under its own systemd units (`quantcard-paper.*`, `quantcard-dashboard.service`, port
  8730).
  - The studio must not reuse, restart or reconfigure them, their runtime folder, their
    environment or their credentials.
  - Paper trading also needs RAM, and it must keep priority.
- **Separate checkout.** The studio needs the consolidated layout (`quantcards/`, `shared/`)
  together with `alpha_research_studio/`. Use a separate clone of the repository at this branch,
  for example `~/quantcard-studio`. Do not convert the paper-trading checkout.
- **Separate identity.** Run the studio under its own system user (e.g. `studio`), on its own
  port (8800 unless the preflight finds it busy), with its own storage directory.

## 1. Preflight (read-only; run it yourself on `ml`)

Copy `alpha_research_studio/deploy/ml/preflight.sh` to the server, or run it from the new
checkout:

```bash
bash preflight.sh ~/quantcard-studio /path/to/research_data 8800
```

It only reads. It reports:

- CPU count, total and available RAM, swap
- Python 3.12
- the checkout layout
- the matrix cache: 205 hourly matrices and 4 membership files expected, about 18 GB
- free disk space
- the existing `quantcard*` units
- whether the port is free
- whether `cloudflared` or `tailscale` is installed

Decide from the output:

| Finding | Consequence |
| --- | --- |
| Matrix cache present and complete | point `QUANT_DATA_DIR` at it (read-only use; the studio never writes there) |
| Matrix cache missing | it has to be transferred from the research machine (about 18 GB, the `cache/matrix/` folder only). This is a deliberate copy for the backend host, not a change to the dataset. |
| Less than about 7 GB available RAM | the studio cannot safely run even one worker next to the current load |
| Port 8800 busy | choose another port in the unit and the tunnel |

## 2. Capacity on `ml`

One simulation worker peaked at **4.75 GB** in the local benchmark, and paper trading must keep
its memory. Start conservatively:

```ini
STUDIO_WORKER_CONCURRENCY=1
STUDIO_JOB_MEMORY_LIMIT_MB=6144
STUDIO_MIN_AVAILABLE_MEMORY_MB=5120   # admission refuses new jobs before the host gets tight
STUDIO_MATRIX_CACHE_BYTES=1073741824  # 1 GiB per worker instead of 2 GiB: lower peak, a few more reads
```

Then run the benchmark **on `ml`**, at a quiet time:

```bash
python ../scripts/benchmark.py --out ../docs/operations/benchmark/ml_<date>.json --sequential 30 --parallel 1,2
```

Use its result to raise the concurrency (see [BENCHMARK_REPORT.md](BENCHMARK_REPORT.md)).
Optionally add `MemoryMax=` to `studio-worker.service`; it is a hard ceiling enforced by systemd
for all workers together.

## 3. Install and run

Follow [DEPLOYMENT_BACKEND.md](DEPLOYMENT_BACKEND.md) from "Install" onwards, with:

- `QUANTCARD_REPO_ROOT=~studio/quantcard-studio` (absolute path)
- `QUANT_DATA_DIR=<the research_data that holds cache/matrix>`
- `STUDIO_STORAGE_DIR` on a local disk (e.g. `/srv/quantcard-studio-data`)
- in the templates in `deploy/systemd/`: set `WorkingDirectory`, `ExecStart` and
  `ReadWritePaths` to these paths, and add the data directory as `ReadOnlyPaths=`

## 4. Exposing the API to Vercel

The Vercel frontend calls the API server-to-server over HTTPS. The API listens only on
`127.0.0.1`. Pick the option that matches how `ml` is reachable:

| Option | When | Notes |
| --- | --- | --- |
| **Cloudflare Tunnel** (`cloudflared`) | `ml` has no public inbound port, or you prefer none | Outbound-only connection. TLS and a hostname come from Cloudflare (needs a domain on Cloudflare). No firewall change on `ml`. |
| **Tailscale Funnel** | no domain available | Public HTTPS URL on `*.ts.net`. Needs Tailscale on `ml`. |
| **Reverse proxy** (`deploy/Caddyfile.example`) | `ml` already has a public IP and ports 80/443 | Caddy obtains certificates. Ports 80/443 must be open. |

In every case, the API still rejects any request without the `X-API-Key` header (401).

## 5. Check

Run the smoke test in [DEPLOYMENT_BACKEND.md](DEPLOYMENT_BACKEND.md#smoke-test-after-deployment).
Then confirm that the paper-trading units are still `active` and their logs are unchanged.
