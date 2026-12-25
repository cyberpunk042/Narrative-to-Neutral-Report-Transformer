"""Probe the configured LLM providers so ``fr models`` can say what is usable.

SDD-001 decision 4 reuses the cockpit hot-swap shape: provider / model /
temperature. This module answers, per provider, whether it is configured and
reachable — without spending tokens or sending a report anywhere. It reads the
same environment the AI review layer reads (ANTHROPIC_API_KEY / OPENAI_API_KEY /
NTNRT_OLLAMA_HOST), so what ``fr models`` reports is what a job would actually
use.
"""

from __future__ import annotations

import os
import urllib.request
from dataclasses import dataclass

from factualexec.config import LLMConfig


@dataclass(frozen=True)
class ProviderStatus:
    """One provider, as ``fr models`` reports it."""

    name: str
    configured: bool  # credentials / endpoint present
    reachable: bool  # the endpoint answered (local providers only)
    detail: str


def probe(config: LLMConfig) -> list[ProviderStatus]:
    """Status of every provider the settings name, plus the locals that exist."""
    statuses: list[ProviderStatus] = []
    for name in ("ollama", "anthropic", "openai"):
        statuses.append(_probe_one(name))
    return statuses


def _probe_one(name: str) -> ProviderStatus:
    if name == "ollama":
        host = os.environ.get("NTNRT_OLLAMA_HOST", "http://localhost:11434")
        base = host.rstrip("/")
        base = base if base.endswith("/v1") else base + "/v1"
        try:
            req = urllib.request.Request(base + "/models", method="GET")
            with urllib.request.urlopen(req, timeout=3) as resp:
                ok = resp.status == 200
            return ProviderStatus(name, configured=True, reachable=ok,
                                  detail=f"{host} answered" if ok else f"{host} not answering")
        except Exception as e:
            return ProviderStatus(name, configured=True, reachable=False, detail=str(e))
    if name == "anthropic":
        key = os.environ.get("ANTHROPIC_API_KEY", "")
        return ProviderStatus(
            name, configured=bool(key), reachable=False,
            detail="ANTHROPIC_API_KEY set" if key else "ANTHROPIC_API_KEY not set",
        )
    if name == "openai":
        key = os.environ.get("OPENAI_API_KEY", "")
        return ProviderStatus(
            name, configured=bool(key), reachable=False,
            detail="OPENAI_API_KEY set" if key else "OPENAI_API_KEY not set",
        )
    return ProviderStatus(name, configured=False, reachable=False, detail="unknown provider")
