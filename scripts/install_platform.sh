#!/usr/bin/env bash
#
# Install the FactualReport Platform daemon on this box (IaC v1, SDD-001 §10).
#
# Idempotent and inspect-first: it reports what it will change, and only with
# --apply does it touch the system. It never replaces a config or a unit that
# already exists — it says so and leaves it for you to merge (the red-line rule
# for config and schedulers).
#
# Usage:
#   scripts/install_platform.sh            # dry run: print the plan
#   scripts/install_platform.sh --apply    # do it (needs sudo for /opt, /etc, systemd)
#
set -euo pipefail

APPLY=0
[[ "${1:-}" == "--apply" ]] && APPLY=1

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OPT_DIR="/opt/factualreport"
ETC_DIR="/etc/factualreport"
UNIT_SRC="$REPO_ROOT/deploy/fr-platform.service"
UNIT_DST="/etc/systemd/system/fr-platform.service"
CONFIG_DST="$ETC_DIR/config.toml"
VENV="$OPT_DIR/.venv"

say()  { printf '%s\n' "$*"; }
do_it() { if [[ $APPLY -eq 1 ]]; then "$@"; else say "  [dry run] $*"; fi; }

say "== FactualReport Platform install =="
say "repo:    $REPO_ROOT"
say "mode:    $([[ $APPLY -eq 1 ]] && echo APPLY || echo 'dry run (pass --apply to change anything)')"
say ""

# 1. The unit file must exist in the repo.
if [[ ! -f "$UNIT_SRC" ]]; then
  say "ERROR: missing $UNIT_SRC"; exit 1
fi

# 2. /opt/factualreport + venv.
if [[ -d "$OPT_DIR" ]]; then
  say "opt:     $OPT_DIR already exists — leaving it (merge by hand if needed)"
else
  say "opt:     will create $OPT_DIR and a venv there"
  do_it mkdir -p "$OPT_DIR"
  do_it python3 -m venv "$VENV"
fi
if [[ -x "$VENV/bin/fr" ]]; then
  say "fr:      $VENV/bin/fr present"
else
  say "fr:      will install the package into the venv"
  do_it "$VENV/bin/pip" install --upgrade "$REPO_ROOT"
fi

# 3. Config. Never overwrite an existing one.
if [[ -f "$CONFIG_DST" ]]; then
  say "config:  $CONFIG_DST already exists — leaving it untouched"
else
  say "config:  will write a starter $CONFIG_DST"
  do_it mkdir -p "$ETC_DIR"
  do_it tee "$CONFIG_DST" >/dev/null <<'EOF'
[queue]
workers = 2
redis_url = "redis://127.0.0.1:6379/0"
poll_ms = 2000

[llm]
provider = "off"

[store]
data_dir = "/var/lib/factualreport"
report_retention_days = 30
EOF
  do_it mkdir -p /var/lib/factualreport
fi

# 4. The systemd unit. Never overwrite an existing one.
if [[ -f "$UNIT_DST" ]]; then
  say "unit:    $UNIT_DST already exists — leaving it untouched"
else
  say "unit:    will install $UNIT_DST"
  do_it cp "$UNIT_SRC" "$UNIT_DST"
  do_it systemctl daemon-reload
fi

# 5. Redis: report, do not install (the operator chooses how Redis is run).
if command -v redis-server >/dev/null 2>&1; then
  say "redis:   redis-server is installed"
else
  say "redis:   redis-server NOT found — install it (the queue needs it; the"
  say "         daemon still accepts jobs and rebuilds the queue when it returns)"
fi

say ""
if [[ $APPLY -eq 1 ]]; then
  say "Installed. To start it:"
  say "  sudo systemctl enable --now fr-platform.service"
  say "  journalctl -u fr-platform.service -f"
else
  say "Dry run complete. Re-run with --apply to make these changes."
fi