# Checking title sync

From the repository root, compile the script and test modules, then run discovery:

```sh
python3 -m py_compile title-sync.py tests/test_*.py
python3 -m unittest discover -s tests -v
```

The end-to-end check needs `herdr` on `PATH`. It starts two throwaway Herdr servers with their own home directory, never touches your real session and takes about 90 seconds because it outlives the 60 second title expiry:

```sh
python3 -B tests/e2e_herdr.py
```

```toon
scenarios[7]{event,expected}:
  server startup,title appears without a manual start
  new terminal title,mirrored at once
  path as terminal title,mirrored title cleared and manual label kept
  stop in one session,other session unaffected
  plugin update,same worker process runs the new code
  65 seconds without change,title still visible
  server stop or plugin disable,worker exits
```

Also follow `~/.agents/TESTING.md`.
