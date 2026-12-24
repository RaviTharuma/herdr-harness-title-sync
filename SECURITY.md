# Local trust boundaries

Run as the Herdr user. The socket must be a direct Unix socket owned by that user with no group or other permissions. Do not loosen permissions to fix a connection error.

```toon
locations[2]{purpose,path}:
  Herdr-provided socket,HERDR_SOCKET_PATH
  daemon state,HERDR_PLUGIN_STATE_DIR
```

The lock, PID, stop marker and log belong only under `HERDR_PLUGIN_STATE_DIR`, in one directory per session. The plugin sets these directories to `0700`. Trust the pane's detected agent, not a label. Filtering of prompts, paths and commands is a heuristic, not secret redaction: titles can expose task text to anyone who can view pane metadata. Strip sensitive details from reports and logs before sharing. See [session database access](INTEGRATIONS.md).

Also follow `~/.agents/SECURITY.md`.
