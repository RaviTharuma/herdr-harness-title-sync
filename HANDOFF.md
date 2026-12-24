# Release handoff

## Current status

Last updated: 2026-12-24. `v0.1.2` is published and runs on macbook16, macbook13, DEV-001 and agent-001. It caps titles at 80 characters and namespaces the ownership token. `v0.1.3` fixes the three title gaps below.

```toon
release[4]{version,stage}:
  0.1.0,published
  0.1.1,published
  0.1.2,published and installed on all four hosts
  0.1.3,tag follows the merge of the title gap fixes
```

## Done

The native manifest, per-session worker, synthetic socket tests, end-to-end test against real Herdr, Linux/macOS CI, and MIT license are in place.

## Next steps

After the merge, tag `v0.1.3`, publish the release and update the installed plugins on all four hosts. Decide whether the Raspberry Pi gets the plugin; it has no install. The three former gaps are fixed here:

```toon
fixed[3]{input,result}:
  "`Hermes: -1 offset`",the leading minus is kept
  "`omp: π ⠋ Review`","the frame and symbol strip to `OMP: Review`"
  "`make test`","now hidden as a command, and a lowercase chat title can be hidden too"
```

## Open decisions

None for documentation. See [Decisions](DECISIONS.md).

## Gotchas

The pinned install needs the tag. Manual stop lasts only until explicit start or Herdr server startup. Subscriptions use `pane.updated` but Herdr delivers `pane_updated`.

Also follow `~/.agents/HANDOFF.md` if present.
