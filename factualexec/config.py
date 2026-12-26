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


POOLS = ("auto", "processes", "threads")


@dataclass(frozen=True)
class QueueConfig:
    """The queue section. ``workers`` is decided by the operator (decision 2)."""

    workers: int = 2
    # "processes", "threads", or "auto": threads on a Python that runs without its lock, else processes
    pool: str = "auto"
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
    report_retention_days: int = 30  # reports, lists of names and narratives. Events never expire
    delete_automatically: bool = False  # True: `fr serve` deletes them after that time. False: only `fr gc` does


@dataclass(frozen=True)
class AuthConfig:
    """The web surface's access gate (SDD-001 §4, decision 1).

    Off by default, so a platform that says nothing about auth behaves exactly
    as before. When on, the state-changing web route (POST /api/jobs) requires
    a bearer token, and so does reading jobs: a job id must not be enough to
    read somebody's report. Only the page itself and /api/health stay open. The token
    is a secret: it lives in the config file, never in the event log, and the
    check uses ``secrets.compare_digest`` so a wrong token cannot be probed a
    byte at a time.

    ``session_ttl`` turns the static token into a bootstrap: ``POST /api/auth``
    exchanges it for a session token stored in Redis under ``fr:cache:sessions:*``
    with a TTL, and the gate accepts either. That is the IdP's first consumer on
    the cache plane (SDD-001 §11); ``0`` disables sessions and keeps the static
    token as the only credential.
    """

    enabled: bool = False
    token: str = ""
    session_ttl: int = 3600  # seconds; 0 disables IdP sessions


@dataclass(frozen=True)
class TelemetryConfig:
    """OpenTelemetry export of the event log (SDD-001 §7, §11).

    Off unless an ``endpoint`` is set, so a platform that says nothing about
    telemetry behaves exactly as before and needs no collector. When on, the
    daemon pushes the event log's spans and queue metrics to an OTLP/HTTP
    endpoint (typically an OTel Collector on ``localhost:4318``) every
    ``interval_seconds``. Export is best-effort: a dead collector is never an
    error that disturbs the platform.
    """

    endpoint: str = ""
    interval_seconds: int = 15


@dataclass(frozen=True)
class Config:
    """The whole settings file."""

    queue: QueueConfig
    llm: LLMConfig
    store: StoreConfig
    auth: AuthConfig
    telemetry: TelemetryConfig

    @property
    def data_path(self) -> Path:
        return Path(os.path.expanduser(self.store.data_dir))


# Each section's allowed keys, with the runtime types they accept. Declared,
# not reflected: a string annotation under ``from __future__ import annotations``
# would have to be parsed, and parsing annotations is how settings files start
# to lie about what they accept.
_SECTIONS: dict[str, dict[str, tuple[type, ...]]] = {
    "queue": {"workers": (int,), "pool": (str,), "redis_url": (str,), "poll_ms": (int,)},
    "llm": {"provider": (str,), "model": (str,), "temperature": (int, float)},
    "store": {"data_dir": (str,), "report_retention_days": (int,),
              "delete_automatically": (bool,)},
    "auth": {"enabled": (bool,), "token": (str,), "session_ttl": (int,)},
    "telemetry": {"endpoint": (str,), "interval_seconds": (int,)},
}


def _fields(section: dict[str, Any], name: str) -> dict[str, Any]:
    """Build one section's kwargs, refusing keys and types it does not know."""
    known = _SECTIONS[name]
    kwargs: dict[str, Any] = {}
    for key, value in section.items():
        if key not in known:
            raise ConfigError(f"unknown setting [{name}].{key}")
        # bool is refused for the int/str/float sections (in Python True is an
        # int, so "workers = true" must not pass as 1); a section that declares
        # bool accepts it.
        if bool not in known[key] and isinstance(value, bool):
            names = " or ".join(t.__name__ for t in known[key])
            raise ConfigError(f"[{name}].{key} must be {names}, not bool")
        if not isinstance(value, known[key]):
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
    auth = AuthConfig(**_fields(_as_section(data, "auth"), "auth"))
    telemetry = TelemetryConfig(**_fields(_as_section(data, "telemetry"), "telemetry"))

    if llm.provider not in PROVIDERS:
        raise ConfigError(f"[llm].provider must be one of {', '.join(PROVIDERS)}, not '{llm.provider}'")
    if llm.temperature is not None and not (0.0 <= llm.temperature <= 2.0):
        raise ConfigError(f"[llm].temperature must be between 0.0 and 2.0, got {llm.temperature}")
    if queue.workers < 1:
        raise ConfigError(f"[queue].workers must be at least 1, got {queue.workers}")
    if queue.pool not in POOLS:
        raise ConfigError(f"[queue].pool must be one of {', '.join(POOLS)}, got {queue.pool!r}")
    if queue.poll_ms < 0:
        raise ConfigError(f"[queue].poll_ms cannot be negative, got {queue.poll_ms}")
    if store.report_retention_days < 0:
        raise ConfigError("[store].report_retention_days cannot be negative")
    if store.delete_automatically and store.report_retention_days < 1:
        raise ConfigError("[store].report_retention_days must be at least 1 with delete_automatically, "
                          "or nobody could read a report")
    if auth.enabled and not auth.token:
        raise ConfigError("[auth].token is required when [auth].enabled is true")
    if auth.session_ttl < 0:
        raise ConfigError(f"[auth].session_ttl cannot be negative, got {auth.session_ttl}")
    if telemetry.interval_seconds < 1:
        raise ConfigError(
            f"[telemetry].interval_seconds must be at least 1, got {telemetry.interval_seconds}"
        )
    return Config(queue=queue, llm=llm, store=store, auth=auth, telemetry=telemetry)


def _as_section(data: dict[str, Any], name: str) -> dict[str, Any]:
    section = data.get(name, {})
    if not isinstance(section, dict):
        raise ConfigError(f"[{name}] must be a section, not {type(section).__name__}")
    return section
