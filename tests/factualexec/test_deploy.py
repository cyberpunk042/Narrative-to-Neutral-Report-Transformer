"""Tests for the deployment artifacts (SDD-001 B5, IaC v1).

These guard the files an operator installs from: the systemd unit and the
install script. They check structure and the red-line rules (the script never
overwrites an existing config or unit), not a live install — installing touches
/opt, /etc and systemd, which a test must not do.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
UNITS = [REPO / "deploy" / "fr-platform.service", REPO / "deploy" / "fr-web.service"]
INSTALL = REPO / "scripts" / "install_platform.sh"


def _bash() -> str:
    """On Windows, `bash` can be the empty WSL starter. The one that comes with git works."""
    if os.name == "nt":
        git = shutil.which("git")
        for folder in Path(git).parents if git else ():
            if (folder / "bin" / "bash.exe").exists():
                return str(folder / "bin" / "bash.exe")
    return "bash"


def _command(unit: Path) -> list[str]:
    line = next(line for line in unit.read_text().splitlines() if line.startswith("ExecStart="))
    return line.removeprefix("ExecStart=").split()


def test_units_start_a_command_that_fr_understands() -> None:
    """Until 0.10.0 the unit said `fr serve --config …`, which `fr` refuses. The service never started."""
    from factualexec.cli import _build_parser

    for unit, command in zip(UNITS, ("serve", "web"), strict=True):
        program, *arguments = _command(unit)
        assert program == "/opt/factualreport/.venv/bin/fr"
        args = _build_parser().parse_args(arguments)  # Exits if it does not fit
        assert args.command == command and args.config == "/etc/factualreport/config.toml"


def test_units_need_redis_and_start_with_the_computer() -> None:
    for unit in UNITS:
        text = unit.read_text()
        assert "After=network.target redis-server.service" in text and "WantedBy=multi-user.target" in text
        assert "RestartPreventExitStatus=2" in text  # Wrong settings: no endless loop


def test_units_do_not_run_as_root_and_keep_narratives_to_themselves() -> None:
    for unit in UNITS:
        lines = unit.read_text().splitlines()
        for wanted in ("User=factualreport", "NoNewPrivileges=true", "ProtectSystem=strict", "UMask=0077",
                       "StateDirectoryMode=0700", "IPAddressDeny=any", "IPAddressAllow=localhost"):
            assert wanted in lines, (unit.name, wanted)


def test_install_script_exists_and_is_executable() -> None:
    assert INSTALL.exists(), "scripts/install_platform.sh is missing"
    if os.name == "nt":  # Windows has no such flag, git keeps it
        entry = subprocess.run(["git", "ls-files", "-s", str(INSTALL)], cwd=REPO, capture_output=True, text=True)
        assert entry.stdout.startswith("100755"), "install script is not executable"
    else:
        assert INSTALL.stat().st_mode & 0o111, "install script is not executable"


def test_install_script_is_dry_run_by_default() -> None:
    text = INSTALL.read_text()
    assert "--apply" in text and "dry run" in text.lower()
    # Every command that changes something goes through do_it, or stands behind the question for --apply
    for line in text.splitlines():
        if line.strip().startswith(("useradd", "mkdir", "python3 -m venv", "systemctl daemon-reload", "systemctl restart")):
            raise AssertionError(f"not behind do_it: {line}")


def test_install_script_never_overwrites_what_is_in_etc() -> None:
    """The red-line rule: settings and services of the operator are left for hand-merging."""
    text = INSTALL.read_text()
    assert 'if [[ -f "$CONFIG_DST" ]]' in text and "leaving it untouched" in text
    assert 'UNIT_DIR="/usr/local/lib/systemd/system"' in text  # Not /etc/systemd/system
    assert "cp -f" not in text and not re.search(r"\brm\b", text)


def test_install_script_syntax_is_valid() -> None:
    done = subprocess.run([_bash(), "-n", INSTALL.as_posix()], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def test_the_lock_is_only_named_to_a_python_that_knows_it() -> None:
    """An ordinary Python does not start with PYTHON_GIL=0."""
    deploy = REPO / "deploy"
    assert "Environment=PYTHON_GIL=0" in (deploy / "without-lock.conf").read_text()
    assert "\nEnvironment=" not in (deploy / "no-choice.conf").read_text()
    text = INSTALL.read_text()
    assert "if unlocked; then\n  lock fr-platform.service without-lock.conf" in text


def test_install_script_changes_over_only_at_the_end() -> None:
    text = INSTALL.read_text()
    assert text.index('"$NEW/bin/python" -W ignore -c') < text.index('mv -T "$VENV.new" "$VENV"')
