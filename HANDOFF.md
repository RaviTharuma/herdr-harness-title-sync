# Release handoff

## Current status

Last updated: 2026-12-24, Claude on DEV-001. `v0.1.3` is released from PR #8 (merge `5bf44597e4d435740902811dba4978ea2f4e4909`, reviewed head `d1ca36e9d60166e4e18e3a45f3717fe0ba77af1b`, Claude Opus ACCEPT on that head, CI green). DEV-001 and agent-001 run it; the running script matches the tag. macbook13 and macbook16 still run `v0.1.2`. Holds: none.

```toon
release[4]{version,stage}:
  0.1.0,published
  0.1.1,published
  0.1.2,published; still on macbook13 and macbook16
  0.1.3,published; installed on DEV-001 and agent-001
```

## Done

The native manifest, per-session worker, synthetic socket tests, end-to-end test against real Herdr, Linux/macOS CI, and MIT license are in place. `v0.1.3` keeps a glued minus, peels stacked harness names and frames, and hides bare installed-program titles such as `make test`.

## Next steps

The macbook16 Claude session runs `herdr plugin update ravitharuma.harness-title-sync --yes` on macbook13 and macbook16, then checks `herdr plugin list` for `@5bf4459` and that the running worker's `title-sync.py` has the same sha256 as `v0.1.3`. Run it only when the host's load ratio (load per core) is below 1.2. Tracked in Beads `aidev-m4zf`, linked to the closed `aidev-wkxj`. Small non-blocking gaps from the review, fix them with the next change:

```toon
gaps[4]{input,result}:
  "`✳ Claude --resume fails on macOS`",a bare harness name plus flag hides a sentence-shaped title
  "`omp: ✳ codex: ✳ test login`",a ✳ behind a foreign harness name stays
  "`--verbose` from a session database",flag-only titles are hidden from every source
  "thousands of stacked prefixes",cleaning is quadratic; cap the raw title length first
```

## Open decisions

None for documentation. See [Decisions](DECISIONS.md).

## Gotchas

The pinned install needs the tag. Manual stop lasts only until explicit start or Herdr server startup. Subscriptions use `pane.updated` but Herdr delivers `pane_updated`. The command check uses the worker's `PATH` and applies only to a bare terminal title, so a program Herdr cannot see is not recognised, and a bare two-word lowercase title that starts with an installed program, such as `install deps`, is hidden. Session database titles and titles behind a harness name are exempt. Past the first harness name only the pane's own names are peeled, so `OMP: Codex: rate limits` keeps `Codex`. `Hermes -1 offset` without a colon is not treated as a prefix.

Also follow `~/.agents/HANDOFF.md` if present.
