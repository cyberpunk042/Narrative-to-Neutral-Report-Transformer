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
# With which Python? (docs/PERFORMANCE.md has the numbers)
#   --python 3.14     the fastest: fetched by uv, for this program alone
#   --python 3.14t    without Python's lock: half the memory. Needs a C++ compiler and about ten
#                     minutes the first time, because spaCy has no ready package for it
#   nothing           the one from the last time, and at first the computer's own
#
# To update: get the new version (`git fetch --tags && git checkout v…`) and run it again.
#
set -euo pipefail
umask 022  # The services must be able to read the program

usage() { echo "usage: $0 [--python VERSION] [--apply]" >&2; exit 2; }
APPLY=0
PYTHON=""
while (( $# )); do
  case "$1" in
    --apply) APPLY=1 ;;
    --python) [[ "${2:-}" =~ ^3\.[0-9]+(\.[0-9]+)?t?$ ]] || usage; PYTHON="$2"; shift ;;
    *) usage ;;
  esac
  shift
done

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ACCOUNT="factualreport"
HOME_DIR="/opt/factualreport"
VENV="$HOME_DIR/.venv"  # Leads to one of the two below. The other is the version before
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
if [[ -z "$PYTHON" && -x "$VENV/bin/python" ]]; then
  PYTHON="$(readlink -f "$VENV/bin/python")"  # As the last time
fi
PYTHON="${PYTHON:-$(command -v python3)}"
unlocked() { [[ "$PYTHON" =~ t$ && "$PYTHON" != /* ]] || [[ "$PYTHON" == */python3.*t ]]; }
if unlocked && ! command -v c++ >/dev/null; then
  say "ERROR: a Python without its lock needs a C++ compiler, to build spaCy: apt install g++" >&2; exit 1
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

# 3. The program. It belongs to root, so the services cannot change it. The new version is made
# beside the running one, which goes on until step 6. If this fails, nothing has changed.
NEW="$HOME_DIR/venv-a"
[[ "$(readlink -f "$VENV" || true)" == "$NEW" ]] && NEW="$HOME_DIR/venv-b"
say "python:    $PYTHON"
say "program:   will install this version into $NEW"
UV="$HOME_DIR/uv/bin/uv"
export UV_PYTHON_INSTALL_DIR="$HOME_DIR/python" UV_CACHE_DIR="$HOME_DIR/cache" UV_NO_CONFIG=1
do_it mkdir -p "$HOME_DIR"
[[ -x "$UV" ]] || do_it python3 -m venv "$HOME_DIR/uv"
do_it "$HOME_DIR/uv/bin/pip" install --quiet --disable-pip-version-check --upgrade uv
# A version is fetched, also if there is one somewhere: the services cannot see the ones under /home
[[ "$PYTHON" == /* ]] && whose=--no-python-downloads || whose=--managed-python
do_it "$UV" venv --quiet --clear "$whose" --python "$PYTHON" "$NEW"
do_it "$UV" pip install --quiet --reinstall-package ntnrt --python "$NEW/bin/python" "$REPO_ROOT[web]"
do_it "$NEW/bin/python" -W ignore -c 'import en_core_web_sm, factualexec.daemon'

# 4. The settings. Never replace them. One worker for each core, but one core stays free for the rest.
CORES="$(nproc)"
WORKERS=$(( CORES > 9 ? 8 : CORES > 1 ? CORES - 1 : 1 ))
if [[ -f "$CONFIG_DST" ]]; then
  say "settings:  $CONFIG_DST already exists — leaving it untouched"
else
  say "settings:  will write $CONFIG_DST, with a new token for the API"
  if [[ $APPLY -eq 1 ]]; then
    install -d -m 0750 -o root -g "$ACCOUNT" "$(dirname "$CONFIG_DST")"
    install -m 0640 -o root -g "$ACCOUNT" /dev/null "$CONFIG_DST"
    cat > "$CONFIG_DST" <<EOF
[queue]
workers = $WORKERS          # reports made at the same time. Each needs about 250 MB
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
# spaCy does not say that it can do without Python's lock, so Python has to be told to leave it off.
# The daemon gives each of its threads a language model of its own. The API needs no speed: it keeps the lock.
lock() { do_it install -D -m 0644 "$REPO_ROOT/deploy/$2" "$UNIT_DIR/$1.d/python-lock.conf"; }
if unlocked; then
  lock fr-platform.service without-lock.conf
  lock fr-web.service with-lock.conf
else
  lock fr-platform.service no-choice.conf
  lock fr-web.service no-choice.conf
fi
do_it systemctl daemon-reload

# 6. Change over to the new program, in one step. After an update, the running services need it.
if [[ -d "$VENV" && ! -L "$VENV" ]]; then
  do_it mv -T "$VENV" "$HOME_DIR/venv-before-0.15"  # Until 0.14.0 it was a folder
fi
do_it ln -sfn "$NEW" "$VENV.new"
do_it mv -T "$VENV.new" "$VENV"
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
