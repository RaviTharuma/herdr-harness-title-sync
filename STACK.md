# Runtime requirements

The plugin uses the Python standard library and a local Unix socket. No pip installation or external service manager is required.

```toon
runtime[3]{component,requirement}:
  operating system,Linux or macOS
  Herdr,>=0.9.0
  Python,>=3.10
```

See [Integrations](INTEGRATIONS.md) for the optional Hermes database.

Also follow `~/.agents/STACK.md`.
