# Changelog

## 0.1.6

Flags left over from a launch command are hidden even when they sit behind a ✳, a braille frame or a decorative emoji that the strip removes, so `omp: π ✳ --help` and `codex: ✳ --dry-run` no longer show as tasks. The original classification is unchanged: command filtering, empty and default titles and the displayed title all behave as in 0.1.5. A keycap emoji such as `1️⃣` stops the strip at its digit and still shows.

```toon
fixed[1]{area,change}:
  decorated flags,"the flags-only check reads the original forms plus a dash-preserving view that keeps words apart, so `✳ --help` reads as leftover flags while `✳ --verbose⠋ fails` stays a task"
```

## 0.1.5

In OMP and Pi panes the π symbol right before the task is removed even without a separator, so `omp: π Review` and `π Review` show as `OMP: Review`. Other harnesses keep π as title text, as in `Claude: π is 3.14`.

```toon
fixed[1]{area,change}:
  pi symbol,"π followed by a space is peeled only in OMP and Pi panes; a command behind it, such as `π git status`, is still hidden"
```

## 0.1.4

Four small title gaps from the 0.1.3 review are closed.

```toon
fixed[4]{area,change}:
  launch commands,"a harness name counts as a launch command only when flags and their values are all that follow, so `✳ Claude --resume fails on macOS` shows while `codex --model x -c y=1` stays hidden; a flag takes at most one value, so `Codex --resume abc def` shows"
  stacked names,"spinner frames and ✳ go behind every kept foreign harness name, so `omp: ✳ codex: ✳ test login` shows as `OMP: codex: test login`"
  database titles,"a session database title made of flags, such as `--verbose`, is kept; only a terminal title of flags alone is hidden"
  long titles,"only the start of a title is read (2048 raw characters, 512 after escape and space cleanup), so thousands of stacked prefixes or unterminated escape sequences no longer take seconds"
```

## 0.1.3

Three title gaps are closed at their cause, not by matching the exact inputs.

```toon
fixed[3]{area,change}:
  leading minus,"a dash is a separator only before a space, another separator or the end, so `Hermes: -1 offset` and `-.5` keep their minus; a title that is only a launch command or flags, such as `Hermes --resume`, is hidden"
  stacked names,"the pane's own harness names, symbols and spinner frames are peeled until none is left, so `omp: π ⠋ Review` shows as `OMP: Review` while `OMP: Codex: rate limits` keeps `Codex`"
  commands,"a bare lowercase terminal title of one installed program and at most one argument, such as `make test`, counts as a command; titles behind a harness name, from a session database, longer or capitalized still show"
```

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
