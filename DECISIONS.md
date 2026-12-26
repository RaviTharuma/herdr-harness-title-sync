# Title sync decisions

These choices apply to the initial plugin release. See [Architecture](ARCHITECTURE.md) for lifecycle details.

```toon
accepted[11]{date,choice,reason}:
  2026-12-21,native Herdr startup,avoid separate service configuration
  2026-12-21,detected agent identity,manual labels can be misleading
  2026-12-21,expiring metadata,limit stale titles after daemon failure
  2026-12-21,MIT source release,permit reuse with attribution
  2026-12-24,one worker per session socket,a second session must not take titles away from the first
  2026-12-24,detached worker that ends with its socket,Herdr has no supervised plugin daemon and herdr-bar uses the same pattern
  2026-12-24,end-to-end test against real Herdr,synthetic events had hidden a wrong event name
  2026-12-24,start during a stop resumes the old worker,otherwise a quick stop and start left no worker running
  2026-12-24,a bare installed program with at most one argument is a command,a fixed word list missed tools such as make; database titles and titles behind a harness name are exempt because a harness wrote them
  2026-12-24,read only the first 2048 raw and 512 cleaned characters of a title,pane titles keep 80 characters and peeling stacked prefixes or stripping unterminated escapes was quadratic
  2026-12-26,a real OMP or Pi title starting with `π ` loses the symbol,the OMP and Pi symbol is indistinguishable from such a title and a bare π is a separator far more often than a task starts with it
```

Also follow `~/.agents/DECISIONS.md` if present.
