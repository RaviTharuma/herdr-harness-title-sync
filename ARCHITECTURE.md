# Daemon lifecycle

Herdr startup resumes the daemon. The `pane.agent_detected` watchdog can restart a missing worker unless the user stopped it. Herdr shares the plugin state directory across sessions, so each session socket gets its own subdirectory, lock and worker. A worker exits when its socket disappears or stays unreachable for 30 seconds, so it does not outlive its server. After an update the worker keeps its process and lock and re-executes the new code at the next refresh.

```toon
cycle[3]{trigger,work}:
  pane_updated event,update changed title at once
  20 seconds,plugin.list and pane reconciliation
  60 seconds,metadata TTL
```

A full `pane.list` refresh repairs missed events and renews reports via `pane.report_metadata`. When a title becomes unusable, the daemon clears its own report. Disable or uninstall also triggers cleanup when detected. Expiry limits stale reports if cleanup cannot run.

See [Security](SECURITY.md) for local state and [Decisions](DECISIONS.md) for the rationale.

Also follow `~/.agents/ARCHITECTURE.md`.
