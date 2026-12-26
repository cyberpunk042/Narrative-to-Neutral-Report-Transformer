#!/usr/bin/env bash
#
# Install or update the FactualReport Platform on this computer: the daemon (`fr serve`) and its
# API (`fr web`), as two systemd services under a user of their own. Tried on Ubuntu 24.04; others
# with systemd and Python 3.11 or later should work.
#
# Without --apply it only says what it would do. It never replaces a file in /etc: your settings
# and your changes to the services (`systemctl edit`) stay.
#
#   scripts/install_platform.sh            # dry run: print the plan
#   sudo scripts/install_platform.sh --apply
#
# To update: get the new version (`git fetch --tags && git checkout v…`) and run it again.
#
set -euo pipefail
umask 022  # The services must be able to read the program

APPLY=0
case "${1:-}" in
  "") ;;
  --apply) APPLY=1 ;;
  *) echo "usage: $0 [--apply]" >&2; exit 2 ;;
esac

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ACCOUNT="factualreport"
VENV="/opt/factualreport/.venv"
CONFIG_DST="/etc/factualreport/config.toml"
UNIT_DIR="/usr/local/lib/systemd/system"  # Files in /etc/systemd/system win over these
UNITS=(fr-platform.service fr-web.service)

say()   { printf '%s\n' "$*"; }
do_it() { if [[ $APPLY -eq 1 ]]; then "$@"; else say "           [dry run] $*"; fi; }

say "== FactualReport Platform =="
say "from:      $REPO_ROOT"
say "mode:      $([[ $APPLY -eq 1 ]] && echo APPLY || echo 'dry run (pass --apply to change anything)')"
say ""

# 1. What it needs. It installs no system package: that is yours to decide.
missing=()
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null || missing+=("Python 3.11 or later")
python3 -c 'import ensurepip' 2>/dev/null || missing+=("python3-venv")
command -v redis-server >/dev/null || missing+=("redis-server")
command -v systemctl >/dev/null || missing+=("systemd")
if (( ${#missing[@]} )); then
  say "ERROR: missing: $(IFS=,; echo "${missing[*]}")" >&2
  say "       On Debian and Ubuntu: apt install python3-venv redis-server" >&2
  exit 1
fi
if [[ $APPLY -eq 1 && $EUID -ne 0 ]]; then
  say "ERROR: --apply needs root: sudo $0 --apply" >&2; exit 1
fi

# 2. A user that can do nothing but run this.
if id "$ACCOUNT" >/dev/null 2>&1; then
  say "user:      $ACCOUNT is there"
else
  say "user:      will create $ACCOUNT, without a login"
  do_it useradd --system --user-group --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin "$ACCOUNT"
fi

# 3. The program. It belongs to root, so the services cannot change it.
say "program:   will install this version into $VENV"
if [[ ! -x "$VENV/bin/pip" ]]; then
  do_it mkdir -p "$(dirname "$VENV")"
  do_it python3 -m venv "$VENV"
fi
do_it "$VENV/bin/pip" install --quiet --disable-pip-version-check "$REPO_ROOT[web]"

# 4. The settings. Never replace them.
if [[ -f "$CONFIG_DST" ]]; then
  say "settings:  $CONFIG_DST already exists — leaving it untouched"
else
  say "settings:  will write $CONFIG_DST, with a new token for the API"
  if [[ $APPLY -eq 1 ]]; then
    install -d -m 0750 -o root -g "$ACCOUNT" "$(dirname "$CONFIG_DST")"
    install -m 0640 -o root -g "$ACCOUNT" /dev/null "$CONFIG_DST"
    cat > "$CONFIG_DST" <<EOF
[queue]
workers = 2          # reports made at the same time
redis_url = "redis://127.0.0.1:6379/0"

[llm]
provider = "off"     # no AI model works on a report

[store]
data_dir = "/var/lib/factualreport"
report_retention_days = 30
delete_automatically = false   # true: reports, names and texts go after that many days

[auth]
enabled = true       # other people on this computer cannot read reports
token = "$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
EOF
  fi
fi

# 5. The services. Ours stand apart from yours.
for unit in "${UNITS[@]}"; do
  if [[ -f "/etc/systemd/system/$unit" ]]; then
    say "service:   /etc/systemd/system/$unit already exists — leaving it untouched. It wins over"
    say "           the new one: compare it with $UNIT_DIR/$unit, then remove it"
  fi
  say "service:   will install $UNIT_DIR/$unit"
  do_it install -D -m 0644 "$REPO_ROOT/deploy/$unit" "$UNIT_DIR/$unit"
done
do_it systemctl daemon-reload

# 6. After an update, the running services need the new program.
for unit in "${UNITS[@]}"; do
  if systemctl is-active --quiet "$unit" 2>/dev/null; then
    say "restart:   $unit"
    do_it systemctl restart "$unit"
  fi
done

say ""
if [[ $APPLY -eq 1 ]]; then
  say "Installed: ntnrt $("$VENV/bin/python" -c 'import ntnrt; print(ntnrt.__version__)')"
  say "Start it, now and after every boot:"
  say "  sudo systemctl enable --now redis-server ${UNITS[*]}"
  say "Watch it:"
  say "  journalctl -u fr-platform -u fr-web -f"
else
  say "Nothing was changed. Run it again with --apply to do this."
fi
