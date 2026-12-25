# SDD-003 — The Platform's Real Surface

> Status: **approved by the operator, 2026-12-25, and moved** to the repository of the web app:
> [`factualreport-platform`, `docs/SDD-003-platform-surface.md`](https://github.com/cyberpunk042/factualreport-platform/blob/main/docs/SDD-003-platform-surface.md) (private).

The Engine, the daemon, the `fr` command and the admin panel stay here. The web app reaches them only over
`/api/v1`: [`factualexec/schema/api-1.0.json`](../../factualexec/schema/api-1.0.json) is the promise, and
[`factualexec/api_v1.py`](../../factualexec/api_v1.py) holds the rules for a change.
