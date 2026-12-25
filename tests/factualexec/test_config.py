"""Tests for the platform config (SDD-001 B1)."""

from __future__ import annotations

from pathlib import Path

import pytest

from factualexec.config import ConfigError, load_config


def _write(tmp_path: Path, text: str) -> Path:
    file = tmp_path / "config.toml"
    file.write_text(text, encoding="utf-8")
    return file


def test_defaults_without_file(tmp_path: Path) -> None:
    config = load_config(tmp_path / "missing.toml")
    assert config.queue.workers == 2
    assert config.queue.redis_url == "redis://127.0.0.1:6379/0"
    assert config.llm.provider == "off"
    assert config.store.report_retention_days == 30


def test_full_file(tmp_path: Path) -> None:
    file = _write(
        tmp_path,
        """
        [queue]
        workers = 4
        redis_url = "redis://127.0.0.1:6379/1"

        [llm]
        provider = "ollama"
        model = "llama3.1"
        temperature = 0.3

        [store]
        data_dir = "/srv/fr"
        report_retention_days = 7
        """,
    )
    config = load_config(file)
    assert config.queue.workers == 4
    assert config.llm.provider == "ollama"
    assert config.llm.model == "llama3.1"
    assert config.llm.temperature == 0.3
    assert config.store.data_dir == "/srv/fr"


def test_unknown_section_refused(tmp_path: Path) -> None:
    file = _write(tmp_path, "[worker]\nworkers = 2\n")
    with pytest.raises(ConfigError, match="unknown section"):
        load_config(file)


def test_unknown_key_refused(tmp_path: Path) -> None:
    file = _write(tmp_path, "[queue]\nworker = 2\n")
    with pytest.raises(ConfigError, match=r"unknown setting \[queue\].worker"):
        load_config(file)


def test_wrong_type_refused(tmp_path: Path) -> None:
    file = _write(tmp_path, '[queue]\nworkers = "two"\n')
    with pytest.raises(ConfigError, match="must be int"):
        load_config(file)


def test_bad_provider_refused(tmp_path: Path) -> None:
    file = _write(tmp_path, '[llm]\nprovider = "gpt-5"\n')
    with pytest.raises(ConfigError, match="provider must be one of"):
        load_config(file)


def test_bad_temperature_refused(tmp_path: Path) -> None:
    file = _write(tmp_path, "[llm]\ntemperature = 3.0\n")
    with pytest.raises(ConfigError, match="between 0.0 and 2.0"):
        load_config(file)


def test_zero_workers_refused(tmp_path: Path) -> None:
    file = _write(tmp_path, "[queue]\nworkers = 0\n")
    with pytest.raises(ConfigError, match="at least 1"):
        load_config(file)


def test_invalid_toml_refused(tmp_path: Path) -> None:
    file = _write(tmp_path, "[queue\nworkers = 2\n")
    with pytest.raises(ConfigError, match="not valid TOML"):
        load_config(file)


# -- auth (bit 4) -------------------------------------------------------------------------


def test_auth_defaults_off(tmp_path: Path) -> None:
    config = load_config(tmp_path / "missing.toml")
    assert config.auth.enabled is False
    assert config.auth.token == ""


def test_auth_section_reads(tmp_path: Path) -> None:
    file = _write(tmp_path, '[auth]\nenabled = true\ntoken = "s3cret"\n')
    config = load_config(file)
    assert config.auth.enabled is True
    assert config.auth.token == "s3cret"


def test_auth_enabled_without_token_refused(tmp_path: Path) -> None:
    file = _write(tmp_path, "[auth]\nenabled = true\n")
    with pytest.raises(ConfigError, match="token is required"):
        load_config(file)


def test_auth_unknown_key_refused(tmp_path: Path) -> None:
    file = _write(tmp_path, '[auth]\nenabled = true\ntoken = "x"\npassphrase = "y"\n')
    with pytest.raises(ConfigError, match=r"unknown setting \[auth\].passphrase"):
        load_config(file)


# -- telemetry (B8e) ---------------------------------------------------------------------


def test_telemetry_defaults_off(tmp_path: Path) -> None:
    config = load_config(tmp_path / "missing.toml")
    assert config.telemetry.endpoint == ""
    assert config.telemetry.interval_seconds == 15


def test_telemetry_section_reads(tmp_path: Path) -> None:
    file = _write(
        tmp_path,
        '[telemetry]\nendpoint = "http://localhost:4318"\ninterval_seconds = 30\n',
    )
    config = load_config(file)
    assert config.telemetry.endpoint == "http://localhost:4318"
    assert config.telemetry.interval_seconds == 30


def test_telemetry_bad_interval_refused(tmp_path: Path) -> None:
    file = _write(tmp_path, "[telemetry]\ninterval_seconds = 0\n")
    with pytest.raises(ConfigError, match="interval_seconds must be at least 1"):
        load_config(file)


def test_telemetry_unknown_key_refused(tmp_path: Path) -> None:
    file = _write(tmp_path, '[telemetry]\nsampling = 1.0\n')
    with pytest.raises(ConfigError, match=r"unknown setting \[telemetry\].sampling"):
        load_config(file)
