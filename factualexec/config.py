"""Configuration for the platform.

One settings file governs the daemon, following the cockpit hot-swap shape
(SDD-001 decision 4): ``provider/model/temperature`` for the LLM, worker count
for the queue, everything explicit. An unknown key or value is an error, never
a silent default — the same posture as ``factualreport.Options``.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

DEFAULT_CONFIG_PATH = Path("~/.config/fr/config.toml")

PROVIDERS = ("anthropic", "openai", "ollama", "off")


class ConfigError(ValueError):
    """The settings file says something the platform does not understand."""


@dataclass(frozen=True)
class QueueConfig:
    """The queue section. ``workers`` is decided by the operator (decision 2)."""

    workers: int = 2
    redis_url: str = "redis://127.0.0.1:6379/0"
    # How long a worker blocks on the queue before re-checking, milliseconds.
    poll_ms: int = 2000


@dataclass(frozen=True)
class LLMConfig:
    """The optional writing steps, as daemon defaults (decision 4).

    A request may still override these through ``Options``; the request wins.
    ``temperature`` of None means the provider's own default.
    """

    provider: Literal["anthropic", "openai", "ollama", "off"] = "off"
    model: str | None = None
    temperature: float | None = None


@dataclass(frozen=True)
class StoreConfig:
    """Where jobs, events and reports live."""

    data_dir: str = "~/.local/share/fr"
    report_retention_days: int = 30  # events never expire


@dataclass(frozen=True)
class Config:
    """The whole settings file."""

    queue: QueueConfig
    llm: LLMConfig
    store: StoreConfig

    @property
    def data_path(self) -> Path:
        return Path(os.path.expanduser(self.store.data_dir))


# Each section's allowed keys, with the runtime types they accept. Declared,
# not reflected: a string annotation under ``from __future__ import annotations``
# would have to be parsed, and parsing annotations is how settings files start
# to lie about what they accept.
_SECTIONS: dict[str, dict[str, tuple[type, ...]]] = {
    "queue": {"workers": (int,), "redis_url": (str,), "poll_ms": (int,)},
    "llm": {"provider": (str,), "model": (str,), "temperature": (int, float)},
    "store": {"data_dir": (str,), "report_retention_days": (int,)},
}


def _fields(section: dict[str, Any], name: str) -> dict[str, Any]:
    """Build one section's kwargs, refusing keys and types it does not know."""
    known = _SECTIONS[name]
    kwargs: dict[str, Any] = {}
    for key, value in section.items():
        if key not in known:
            raise ConfigError(f"unknown setting [{name}].{key}")
        if not isinstance(value, known[key]) or isinstance(value, bool):
            names = " or ".join(t.__name__ for t in known[key])
            raise ConfigError(f"[{name}].{key} must be {names}, not {type(value).__name__}")
        kwargs[key] = value
    return kwargs


def load_config(path: str | Path | None = None) -> Config:
    """
    Read the settings file.

    Args:
        path: The file to read. None: ``~/.config/fr/config.toml``; if that does
            not exist either, the defaults apply.

    Raises:
        ConfigError: The file is not valid TOML, or says something unknown.
    """
    target = Path(os.path.expanduser(str(path))) if path else DEFAULT_CONFIG_PATH
    data: dict[str, Any] = {}
    if target.exists():
        try:
            data = tomllib.loads(target.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as e:
            raise ConfigError(f"{target} is not valid TOML: {e}") from e
    unknown = set(data) - set(_SECTIONS)
    if unknown:
        raise ConfigError(f"unknown section(s): {', '.join(sorted(unknown))}")

    queue = QueueConfig(**_fields(_as_section(data, "queue"), "queue"))
    llm = LLMConfig(**_fields(_as_section(data, "llm"), "llm"))
    store = StoreConfig(**_fields(_as_section(data, "store"), "store"))

    if llm.provider not in PROVIDERS:
        raise ConfigError(f"[llm].provider must be one of {', '.join(PROVIDERS)}, not '{llm.provider}'")
    if llm.temperature is not None and not (0.0 <= llm.temperature <= 2.0):
        raise ConfigError(f"[llm].temperature must be between 0.0 and 2.0, got {llm.temperature}")
    if queue.workers < 1:
        raise ConfigError(f"[queue].workers must be at least 1, got {queue.workers}")
    if queue.poll_ms < 0:
        raise ConfigError(f"[queue].poll_ms cannot be negative, got {queue.poll_ms}")
    if store.report_retention_days < 0:
        raise ConfigError("[store].report_retention_days cannot be negative")
    return Config(queue=queue, llm=llm, store=store)


def _as_section(data: dict[str, Any], name: str) -> dict[str, Any]:
    section = data.get(name, {})
    if not isinstance(section, dict):
        raise ConfigError(f"[{name}] must be a section, not {type(section).__name__}")
    return section
