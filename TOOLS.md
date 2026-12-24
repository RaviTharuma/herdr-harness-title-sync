# Operator tools

Use the [Herdr actions](README.md) rather than editing daemon state. Check status first if titles stop updating.

```toon
actions[3]{name,purpose}:
  status,inspect daemon state
  start,resume synchronization
  stop,pause synchronization
```

For development commands see [Testing](TESTING.md).

Also follow `~/.agents/TOOLS.md`.
