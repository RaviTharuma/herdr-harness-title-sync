# Changelog

## 0.1.2

Titles now fit what Herdr keeps, and the plugin no longer clobbers other reporters' tokens.

```toon
fixed[2]{area,change}:
  titles,capped at 80 characters including the brand because Herdr truncates longer titles
  ownership,marker token renamed from owner to harness_title_sync so other reporters' owner token is left alone
```

Upgrading from 0.1.1: the new worker overwrites each pane title under the same source. A leftover `owner` marker or title on a pane that has since stopped showing an agent expires with the 60 second TTL.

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
