# Paper trading deployment

The live paper-trading instance runs on the `ml` server (Ubuntu) as systemd
**user** units, from a copy of this repository in `~/quantcard_paper`. The files in
`systemd/` are the unit definitions for the consolidated layout (December 2026).

| Unit | What it does |
|---|---|
| `quantcard-paper.timer` | Starts `quantcard-paper.service` at minute 01 of every hour (UTC). |
| `quantcard-paper.service` | `scripts/paper_trading/paper_trade.py run-once --live`, then `report` and `dashboard`. |
| `quantcard-dashboard.service` | Serves `artifacts/paper_trading/dashboard/` on port 8730, bound to localhost by default; change `--bind` to a private address if needed. |

## What the server needs

Only part of the repository is needed at run time (paths relative to `~/quantcard_paper`):

| Path | Content |
|---|---|
| `shared/`, `quantcards/`, `paper_trading/`, `scripts/paper_trading/`, `pyproject.toml`, `requirements.txt` | code |
| `artifacts/quantcards/alpha_pool/` | published alpha pools (read-only) |
| `artifacts/quantcards/realistic_costs/weights/`, `artifacts/quantcards/allocation/alpha_level_mvo_6bps/` | stored test-period weights, used only by `parity` |
| `research_data/cache/matrix/` (membership and dollar-volume files) | research matrix cache (read-only) |
| `secret/binance_testnet` (`chmod 600`) | testnet API key and secret |
| `artifacts/paper_trading/` | runtime state, books, logs, dashboard (created by `bootstrap`) |

## Migrating the running instance from the pre-consolidation layout

Before December 2026 the code lived in `live/` and the runtime state in
`~/quantcard_paper/paper_trading/`. In the new layout `paper_trading/` is the code
package, so the runtime folder must be moved **before** the new code is copied:

```bash
systemctl --user disable --now quantcard-paper.timer      # no cycle may run during the move
mkdir -p ~/quantcard_paper/artifacts
mv ~/quantcard_paper/paper_trading ~/quantcard_paper/artifacts/paper_trading
# copy the new code, then move alpha_pool/ -> artifacts/quantcards/alpha_pool/ and
# data/cache/matrix/ -> research_data/cache/matrix/ (contents unchanged)
cp paper_trading/deploy/systemd/*.service paper_trading/deploy/systemd/*.timer ~/.config/systemd/user/
systemctl --user daemon-reload
~/quantcard_paper/.venv/bin/python scripts/paper_trading/paper_trade.py run-once   # dry run, no orders
systemctl --user enable --now quantcard-paper.timer
systemctl --user restart quantcard-dashboard.service
```

Books, ledgers and `live_start` are carried over unchanged by the move; stored weights are
append-only and must not be edited. Alternatively, keep the runtime anywhere and point to it with
`Environment=PAPER_TRADING_DIR=...` in the service unit (or `--root`).

## Fresh install

```bash
python3 -m venv ~/quantcard_paper/.venv
~/quantcard_paper/.venv/bin/pip install -r ~/quantcard_paper/requirements.txt
~/quantcard_paper/.venv/bin/pip install -e ~/quantcard_paper --no-deps
cd ~/quantcard_paper && .venv/bin/python scripts/paper_trading/paper_trade.py bootstrap
cp paper_trading/deploy/systemd/*.service paper_trading/deploy/systemd/*.timer ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now quantcard-paper.timer quantcard-dashboard.service
sudo loginctl enable-linger "$USER"   # keep user units running after logout
```

## Operate

```bash
systemctl --user list-timers quantcard-paper.timer      # next run
journalctl --user -u quantcard-paper.service -n 50      # last cycles
tail -f ~/quantcard_paper/artifacts/paper_trading/logs/paper_trade.log
touch ~/quantcard_paper/artifacts/paper_trading/state/KILL   # stop sending orders
```

Only one machine may run `--live` cycles against the testnet account. Before
running `--live` anywhere else, stop the timer here
(`systemctl --user disable --now quantcard-paper.timer`).
