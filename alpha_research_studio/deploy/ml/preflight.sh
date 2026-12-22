#!/usr/bin/env bash
# READ-ONLY preflight for hosting the studio backend on the ml server.
# It changes nothing: no installs, no writes outside stdout, no service actions.
#
#   bash preflight.sh [REPO_ROOT] [QUANT_DATA_DIR] [PORT]
#
# REPO_ROOT       checkout that will serve the studio (must contain quantcards/, shared/,
#                 alpha_research_studio/)                     default: $HOME/quantcard-studio
# QUANT_DATA_DIR  research data dir with cache/matrix/      default: $REPO_ROOT/research_data
# PORT            port planned for the studio API            default: 8800
set -u
REPO_ROOT="${1:-$HOME/quantcard-studio}"
DATA_DIR="${2:-$REPO_ROOT/research_data}"
PORT="${3:-8800}"
ok()   { printf '  [ok]   %s\n' "$*"; }
warn() { printf '  [WARN] %s\n' "$*"; }
info() { printf '  [info] %s\n' "$*"; }

echo "== Host"
info "$(uname -srm)"
info "logical CPUs: $(nproc 2>/dev/null || echo '?')"
if command -v free >/dev/null; then
  total_mb=$(free -m | awk '/^Mem:/{print $2}'); avail_mb=$(free -m | awk '/^Mem:/{print $7}')
  info "RAM total ${total_mb} MB, available now ${avail_mb} MB"
  [ "${avail_mb:-0}" -ge 7000 ] && ok "available RAM >= 7 GB (one 4.75 GB worker + reserve)" \
                                 || warn "less than 7 GB available: one simulation worker may not fit next to existing jobs"
fi
info "swap: $(free -m 2>/dev/null | awk '/^Swap:/{print $2" MB"}')"
command -v systemctl >/dev/null && ok "systemd present" || warn "no systemctl (templates assume systemd)"

echo "== Python"
if command -v python3.12 >/dev/null; then ok "python3.12: $(python3.12 --version 2>&1)"; else warn "python3.12 not found"; fi

echo "== Repository checkout ($REPO_ROOT)"
for d in quantcards shared alpha_research_studio/backend; do
  [ -d "$REPO_ROOT/$d" ] && ok "$d/ present" || warn "$d/ missing (studio needs the consolidated layout + this branch)"
done
if [ -d "$REPO_ROOT/.git" ] && command -v git >/dev/null; then
  info "branch: $(git -C "$REPO_ROOT" rev-parse --abbrev-ref HEAD 2>/dev/null), commit: $(git -C "$REPO_ROOT" rev-parse --short HEAD 2>/dev/null)"
fi

echo "== Research data ($DATA_DIR)"
M="$DATA_DIR/cache/matrix"
if [ -d "$M" ]; then
  n1h=$(find "$M" -maxdepth 1 -name '*__1h__*.parquet' | wc -l)
  nmem=$(find "$M" -maxdepth 1 -name 'membership__*.parquet' | wc -l)
  info "1h matrices: $n1h (expected 205), membership files: $nmem (expected 4)"
  [ "$n1h" -ge 205 ] && [ "$nmem" -ge 4 ] && ok "matrix cache complete" || warn "matrix cache incomplete: missing files make those datafields/universes unavailable"
  info "size: $(du -sh "$M" 2>/dev/null | cut -f1)"
  [ -r "$M" ] && ok "readable by $(id -un)" || warn "not readable by $(id -un)"
else
  warn "no $M: the studio cannot simulate without it (about 18 GB)"
fi

echo "== Disk"
df -h "$(dirname "$REPO_ROOT")" 2>/dev/null | tail -1 | awk '{print "  [info] free on "$6": "$4}'

echo "== Existing services (must stay untouched)"
if command -v systemctl >/dev/null; then
  systemctl list-units --all --no-legend 'quantcard*' 'studio*' 2>/dev/null | awk '{print "  [info] "$1" "$3" "$4}'
fi
echo "== Port $PORT"
if command -v ss >/dev/null && ss -ltn 2>/dev/null | awk '{print $4}' | grep -qE "[:.]$PORT\$"; then
  warn "port $PORT is already in use: choose another studio port"
else
  ok "port $PORT free"
fi
echo "== Outbound reachability (for a tunnel)"
command -v cloudflared >/dev/null && info "cloudflared installed" || info "cloudflared not installed"
command -v tailscale  >/dev/null && info "tailscale installed"  || info "tailscale not installed"
echo "Done. Nothing was changed."
