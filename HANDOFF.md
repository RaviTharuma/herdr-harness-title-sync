# Release handoff

## Current status

Last updated: 2026-12-24, Claude on DEV-001. `v0.1.2` runs on macbook16, macbook13, DEV-001 and agent-001. Branch `fix-v013-title-gaps` fixes the three title gaps for `v0.1.3`; PR, verdict and head SHA are recorded in Beads `aidev-wkxj`.

```toon
release[4]{version,stage}:
  0.1.0,published
  0.1.1,published
  0.1.2,published and installed on all four hosts
  0.1.3,in review; tag after the merge
```

## Done

The native manifest, per-session worker, synthetic socket tests, end-to-end test against real Herdr, Linux/macOS CI, and MIT license are in place.

## Next steps

After the merge, tag `v0.1.3`, publish the release and run `herdr plugin update ravitharuma.harness-title-sync --yes` on each host.

```toon
fixed[3]{input,result}:
  "`Hermes: -1 offset`",the minus is kept because only a dash not glued to a word is a separator
  "`omp: π ⠋ Review`",prefixes and frames are peeled until none is left
  "`make test`",a bare lowercase terminal title naming an installed program with at most one argument is hidden
```

## Open decisions

None for documentation. See [Decisions](DECISIONS.md).

## Gotchas

The pinned install needs the tag. Manual stop lasts only until explicit start or Herdr server startup. Subscriptions use `pane.updated` but Herdr delivers `pane_updated`. The command check uses the worker's `PATH` and applies only to a bare terminal title, so a program Herdr cannot see is not recognised, and a bare two-word lowercase title that starts with an installed program, such as `install deps`, is hidden. Session database titles and titles behind a harness name are exempt. Past the first harness name only the pane's own names are peeled, so `OMP: Codex: rate limits` keeps `Codex`. `Hermes -1 offset` without a colon is not treated as a prefix.

Also follow `~/.agents/HANDOFF.md` if present.
