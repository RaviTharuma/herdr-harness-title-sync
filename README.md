# Herdr Harness Title Sync

Find the right coding session without opening each pane. This plugin mirrors useful terminal titles into Herdr pane metadata, leaving manual labels alone.

```toon
examples[3]{agent,terminalTitle,paneTitle}:
  claude,Review retries,"Claude: Review retries"
  opencode,OC | Fix parser,"OpenCode: Fix parser"
  oh-my-pi,Add fixtures,"OMP: Add fixtures"
```

## Install and run

Use Herdr 0.9.0 or later and Python 3.10 or later on Linux or macOS. Only the Python standard library is required. Install it with:

```sh
herdr plugin install RaviTharuma/herdr-harness-title-sync --ref v0.1.1
```

Start immediately and check the daemon:

```sh
herdr plugin action invoke start --plugin ravitharuma.harness-title-sync
herdr plugin action invoke status --plugin ravitharuma.harness-title-sync
```

To pause syncing, run:

```sh
herdr plugin action invoke stop --plugin ravitharuma.harness-title-sync
```

Herdr records action output in `herdr plugin log list --plugin ravitharuma.harness-title-sync`. Herdr runs actions in the background, so let `stop` finish before you invoke `start`. Agent detection respects a manual stop. Explicit start or the next Herdr server startup resumes syncing. The daemon runs once per Herdr session and ends with it. No separate system service is needed.

## Missing a title?

Check that Herdr detects a [supported agent](INTEGRATIONS.md). A label alone is insufficient. Default names, common shell commands and paths are filtered. Hermes and Devin can fall back to a local session title. Treat visible titles as potentially sensitive; see [Security](SECURITY.md) for socket requirements.

See [Architecture](ARCHITECTURE.md) for refresh and expiry, [Contributing](CONTRIBUTING.md) for changes and [LICENSE](LICENSE) for MIT terms.

Also follow `~/.agents/README.md` if present.
