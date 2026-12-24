# Release handoff

## Current status

Last updated: 2026-12-24. The code is complete and tested. Tag and release follow the merge of the initial pull request.

```toon
release[1]{version,stage}:
  0.1.0,pre-release
```

## Done

The native manifest, per-session worker, synthetic socket tests, end-to-end test against real Herdr, Linux/macOS CI, and MIT license are in place.

## Next steps

Tag `v0.1.0`, publish the release and add the `herdr-plugin` topic as in [Launch](LAUNCH.md). Then replace the fleet's own title service with this plugin.

## Open decisions

None for documentation. See [Decisions](DECISIONS.md).

## Gotchas

The pinned install needs the tag. Manual stop lasts only until explicit start or Herdr server startup. Subscriptions use `pane.updated` but Herdr delivers `pane_updated`.

Also follow `~/.agents/HANDOFF.md` if present.
