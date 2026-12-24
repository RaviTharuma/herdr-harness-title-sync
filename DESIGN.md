# Pane title design

Put the detected brand first, followed by a colon and the task. Strip recognized prefixes, normalize whitespace and cap the entire title at 80 characters, the most Herdr keeps.

```toon
examples[3]{agent,input,result}:
  codex,"Codex: Review patch","Codex: Review patch"
  pi,π | Fix timeout,"Pi: Fix timeout"
  amp,~/project,no report
```

Prefer no report to a misleading default. Shell prompts, paths, stock harness names, lowercase command names and a lowercase word followed by a flag or path are not task titles. See [Integrations](INTEGRATIONS.md) for the Hermes and Devin fallback.

Also follow `~/.agents/DESIGN.md`.
