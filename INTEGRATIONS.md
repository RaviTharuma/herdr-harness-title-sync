# Herdr and harnesses

`ravitharuma.harness-title-sync` uses the pane's `agent` field for identity. It selects the first nonempty value of `terminal_title_stripped` and `terminal_title`, then applies the [title rules](DESIGN.md).

```toon
brands[15]{agentIds,display}:
  agy / antigravity,AGY
  amp,Amp
  claude,Claude
  codex,Codex
  cursor / cursor-agent,Cursor
  devin,Devin
  grok,Grok
  hermes,Hermes
  oh-my-openagent / omo,Oh My OpenAgent
  omo-native,OmO Native
  oh-my-pi / omp,OMP
  openclaw,OpenClaw
  opencode,OpenCode
  pi / pi-agent,Pi
  prime,Prime
```

Unknown agents get no report.

Hermes and Devin have a fallback. If the terminal title is unusable and `agent_session.kind` is `id`, the plugin looks up `sessions.title` by that exact session ID. It opens a user-owned regular file read-only, rejects symlinks and skips unavailable data.

```toon
fallbacks[2]{agent,database}:
  Hermes,~/.hermes/state.db
  Devin,$XDG_DATA_HOME/devin/cli/sessions.db
```

`XDG_DATA_HOME` defaults to `~/.local/share`.

Also follow `~/.agents/INTEGRATIONS.md`.
