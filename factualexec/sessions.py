"""IdP sessions on the Redis cache plane (SDD-001 §4, §11).

The cache plane's first consumer. A static bootstrap token (``[auth].token``)
is exchanged at ``POST /api/auth`` for a **session token**, stored in Redis
under ``fr:cache:sessions:<token>`` with a TTL. The gate then accepts either
the bootstrap token or a live session token.

Discipline (same as the queue):

- **Redis is a cache, not the source of truth.** Losing it logs everyone out;
  it never loses a job, an event, or an audit trail. Sessions are ephemeral by
  design — that is what a TTL is for.
- **Namespacing**: ``fr:cache:sessions:*`` (the queue owns ``fr:queue:*``).
- **Secrets**: session tokens are random (``secrets.token_urlsafe``), compared
  with ``secrets.compare_digest``, and never logged or written to the event log.
- **Best-effort**: if Redis is down, session issuance fails closed (the
  bootstrap token still works), so auth never hard-depends on the cache plane.
"""

from __future__ import annotations

import secrets

from factualexec.queue import RedisQueue

SESSION_PREFIX = "fr:cache:sessions:"


def _key(token: str) -> str:
    return SESSION_PREFIX + token


class SessionStore:
    """Issue, check and revoke IdP session tokens in Redis.

    Args:
        queue: the platform's Redis handle — the same instance the queue uses,
            so the cache plane is one connection, not two (SDD-001 decision 1).
        ttl_seconds: how long a session lives; ``0`` disables sessions.
    """

    def __init__(self, queue: RedisQueue, ttl_seconds: int) -> None:
        self._queue = queue
        self._ttl = ttl_seconds

    @property
    def enabled(self) -> bool:
        return self._ttl > 0

    def issue(self) -> str | None:
        """Mint a session token, or None when sessions are off / Redis is down."""
        if not self.enabled:
            return None
        token = secrets.token_urlsafe(32)
        try:
            self._queue.client.set(_key(token), "1", ex=self._ttl)
        except Exception:
            # Fail closed: no session, but the bootstrap token still works.
            return None
        return token

    def valid(self, token: str) -> bool:
        """Is this token a live session? False when off, unknown, or expired."""
        if not self.enabled or not token:
            return False
        try:
            return bool(self._queue.client.exists(_key(token)))
        except Exception:
            return False

    def revoke(self, token: str) -> None:
        """Drop a session early (logout). Best-effort: a miss is not an error."""
        if not self.enabled:
            return
        try:
            self._queue.client.delete(_key(token))
        except Exception:
            pass

    def close(self) -> None:
        """Sessions share the queue's connection; nothing to close here."""
