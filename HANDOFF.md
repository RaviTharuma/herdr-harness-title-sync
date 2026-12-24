# Release handoff

## Current status

Last updated: 2026-12-24, Claude on DEV-001. `v0.1.4` is released from PR #12 (merge `b401f103d952abc861cf245a81e6ee8f07ee4cbd`, reviewed head `656bff55e6ec884ab3801bbf6e080c9dbe7a90e4`, Claude Opus ACCEPT on that head, CI green) and runs on DEV-001 and agent-001; the running `title-sync.py` matches the tag (sha256 prefix `45d15d954842cfdf`). macbook13 and macbook16 still run `v0.1.3`. Branch `fix-pi-symbol` adds the OMP and Pi π fix for `v0.1.5`; PR, verdict and head SHA are recorded in Beads `aidev-a4s3`. Holds: none.

```toon
release[5]{version,stage}:
  0.1.0,published
  0.1.1,published
  0.1.2,published
  0.1.3,published; still on macbook13 and macbook16
  0.1.4,published; installed on DEV-001 and agent-001
```

## Done

The native manifest, per-session worker, synthetic socket tests, end-to-end test against real Herdr, Linux/macOS CI, and MIT license are in place. `v0.1.3` keeps a glued minus, peels stacked harness names and frames, and hides bare installed-program titles. `v0.1.4` shows sentences about harness flags, drops frames behind kept foreign names, keeps flag-only database titles and reads at most 2048 raw characters.

## Next steps

After the `fix-pi-symbol` merge, tag `v0.1.5`, publish the release, update DEV-001 and agent-001 and compare the running script's sha256 with the tag. The Macs belong to the macbook16 Claude session; they need the update to the latest tag when their load ratio is below 1.2.

## Open decisions

None for documentation. See [Decisions](DECISIONS.md).

## Gotchas

The pinned install needs the tag. `herdr plugin update` refetches the ref recorded at install. The fleet hosts were installed without `--ref`, so they follow `main`, and `herdr plugin list` can show a newer docs commit than the tag. An install with `--ref v<version>` stays on that tag until it is reinstalled with a new `--ref`. To check a host, take the script path from `pgrep -af 'title-sync.py _worker'` (macOS: `ps -axo args`) and compare its sha256 with `git show v<installed version>:title-sync.py | sha256sum` (macOS: `shasum -a 256`); older checkouts with other hashes sit next to it. Manual stop lasts only until explicit start or Herdr server startup. Subscriptions use `pane.updated` but Herdr delivers `pane_updated`. The command check uses the worker's `PATH` and applies only to a bare terminal title, so a program Herdr cannot see is not recognised, and a bare two-word lowercase title that starts with an installed program, such as `install deps`, is hidden. Session database titles and titles behind a harness name are exempt. Past the first harness name only the pane's own names are peeled, so `OMP: Codex: rate limits` keeps `Codex`. `Hermes -1 offset` without a colon is not treated as a prefix. A lowercase harness binary followed by a flag, such as `claude --resume fails on macOS`, still reads as a typed command and is hidden; only the capitalised sentence shows. A launch flag takes at most one value, so `Codex --resume abc def` or `claude -p 'hi there'` can show.

Also follow `~/.agents/HANDOFF.md` if present.
