# Deployment templates (review before use)

Nothing here is installed automatically. Before using these files:

- Adapt the paths, user and port to the target host.
- Check them against the services already running there. Do **not** reuse or modify the QuantCard
  paper-trading units (`quantcard-paper.*`, `quantcard-dashboard.service`) or their ports (e.g. 8730).

| File | Purpose |
| --- | --- |
| `systemd/studio-api.service` | FastAPI backend: one uvicorn process on 127.0.0.1:8800 |
| `systemd/studio-worker.service` | Simulation worker supervisor |
| `systemd/studio-backup.service`, `.timer` | Daily online SQLite backup |
| `Caddyfile.example` | TLS reverse proxy in front of the API (the frontend on Vercel calls it over HTTPS) |

See `../docs/operations/DEPLOYMENT_BACKEND.md`.
