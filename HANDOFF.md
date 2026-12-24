# Release handoff

## Current status

Last updated: 2026-12-24. `v0.1.2` is published and installed on DEV-001, where it runs in place of the former title service. It caps titles at 80 characters and namespaces the ownership token.

```toon
release[3]{version,stage}:
  0.1.0,published
  0.1.1,published
  0.1.2,published and installed on DEV-001
```

## Done

The native manifest, per-session worker, synthetic socket tests, end-to-end test against real Herdr, Linux/macOS CI, and MIT license are in place.

## Next steps

Nothing is open for `v0.1.2`: the installed worker handed over to the new root by itself and the old `owner` tokens expired within the 60 second TTL. Known small gaps, fix them with the next change:

```toon
gaps[3]{input,result}:
  "`Hermes: -1 offset`",the leading minus is dropped
  "`omp: π ⠋ Review`",a frame behind two stacked harness names stays
  "`make test`",an uncommon command can show as a title
```

## Open decisions

None for documentation. See [Decisions](DECISIONS.md).

## Gotchas

The pinned install needs the tag. Manual stop lasts only until explicit start or Herdr server startup. Subscriptions use `pane.updated` but Herdr delivers `pane_updated`.

Also follow `~/.agents/HANDOFF.md` if present.
