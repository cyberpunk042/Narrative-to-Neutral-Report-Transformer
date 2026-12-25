"""Tests for the deployment artifacts (SDD-001 B5, IaC v1).

These guard the files an operator installs from: the systemd unit and the
install script. They check structure and the red-line rules (the script never
overwrites an existing config or unit), not a live install — installing touches
/opt, /etc and systemd, which a test must not do.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
UNIT = REPO / "deploy" / "fr-platform.service"
INSTALL = REPO / "scripts" / "install_platform.sh"


def _bash() -> str:
    """On Windows, `bash` can be the empty WSL starter. The one that comes with git works."""
    if os.name == "nt":
        git = shutil.which("git")
        for folder in Path(git).parents if git else ():
            if (folder / "bin" / "bash.exe").exists():
                return str(folder / "bin" / "bash.exe")
    return "bash"


def test_unit_exists_and_has_required_sections() -> None:
    assert UNIT.exists(), "deploy/fr-platform.service is missing"
    text = UNIT.read_text()
    for section in ("[Unit]", "[Service]", "[Install]"):
        assert section in text, f"unit is missing {section}"
    assert "ExecStart=" in text
    assert "WantedBy=multi-user.target" in text
    # It wants Redis, and tolerates it being briefly down (store is truth).
    assert "redis.service" in text
    # It winds down between jobs, not mid-report.
    assert "KillSignal=SIGTERM" in text


def test_unit_has_hardening() -> None:
    text = UNIT.read_text()
    assert "NoNewPrivileges=true" in text
    assert "ProtectSystem=" in text


def test_install_script_exists_and_is_executable() -> None:
    assert INSTALL.exists(), "scripts/install_platform.sh is missing"
    if os.name == "nt":  # Windows has no such flag, git keeps it
        entry = subprocess.run(["git", "ls-files", "-s", str(INSTALL)], cwd=REPO, capture_output=True, text=True)
        assert entry.stdout.startswith("100755"), "install script is not executable"
    else:
        assert INSTALL.stat().st_mode & 0o111, "install script is not executable"


def test_install_script_is_dry_run_by_default() -> None:
    text = INSTALL.read_text()
    # Default mode must not change anything; --apply is opt-in.
    assert "--apply" in text
    assert "dry run" in text.lower()


def test_install_script_never_overwrites_config_or_unit() -> None:
    """The red-line rule: an existing config or unit is left for hand-merging."""
    text = INSTALL.read_text()
    # It checks existence before writing config and unit.
    assert 'if [[ -f "$CONFIG_DST" ]]' in text
    assert 'if [[ -f "$UNIT_DST" ]]' in text
    assert "leaving it untouched" in text
    # It does not unconditionally cp over them.
    assert "cp -f" not in text
    assert "rm -f" not in text


def test_install_script_syntax_is_valid() -> None:
    done = subprocess.run([_bash(), "-n", INSTALL.as_posix()], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
