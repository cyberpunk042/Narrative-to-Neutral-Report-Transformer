"""Tests for the deployment artifacts (SDD-001 B5, IaC v1).

These guard the files an operator installs from: the systemd unit and the
install script. They check structure and the red-line rules (the script never
overwrites an existing config or unit), not a live install — installing touches
/opt, /etc and systemd, which a test must not do.
"""

from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
UNIT = REPO / "deploy" / "fr-platform.service"
INSTALL = REPO / "scripts" / "install_platform.sh"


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
    import subprocess

    done = subprocess.run(["bash", "-n", str(INSTALL)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
