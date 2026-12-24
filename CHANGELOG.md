# Changelog

## 0.1.1

Braille spinner frames no longer freeze in a pane title, for example `OMP: π ⠋ Review`.

```toon
fixed[1]{area,change}:
  titles,leading spinner frames are removed before and after the harness name
```

## 0.1.0

Initial source release. See [installation](README.md) for tag availability requirements.

```toon
added[4]{area,capability}:
  panes,branded titles for detected harnesses
  Hermes and Devin,session title fallback
  sessions,one worker per Herdr session
  daemon,native startup and start/stop/status actions
```

Also follow `~/.agents/CHANGELOG.md` if present.
