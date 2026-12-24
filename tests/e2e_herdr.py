"""Drive the plugin inside a real, disposable Herdr server. Needs `herdr` on PATH.

Run by hand: python3 -B tests/e2e_herdr.py   (about 90 seconds; it outlives the 60 s TTL)
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PLUGIN_ID = "ravitharuma.harness-title-sync"


class Session:
    """One isolated Herdr server with a single pane that keeps emitting a title."""

    def __init__(self, root: Path, env: dict[str, str], name: str) -> None:
        self.env, self.name = env, name
        self.title_file = root / f"title-{name}"
        self.title_file.write_text("Review retries")
        self.log = (root / f"server-{name}.log").open("wb")
        self.start()
        self.pane = self.herdr("workspace", "create", "--cwd", str(root))["result"]["root_pane"]["pane_id"]
        self.herdr("pane", "rename", self.pane, "Manual label")
        self.herdr("pane", "report-agent", self.pane, "--source", "e2e", "--agent", "codex", "--state", "idle")
        self.herdr("pane", "run", self.pane,
                   f"while :; do printf '\\033]0;%s\\007' \"$(cat {self.title_file})\"; sleep 0.2; done")

    def start(self) -> None:
        self.server = subprocess.Popen(["herdr", "--session", self.name, "server"], env=self.env,
                                       stdout=self.log, stderr=self.log, stdin=subprocess.DEVNULL)
        self.until("server ready", lambda: self.run("pane", "list").returncode == 0, 15)

    def run(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(["herdr", "--session", self.name, *args], env=self.env,
                              capture_output=True, text=True, timeout=20)

    def herdr(self, *args: str) -> dict:
        result = self.run(*args)
        if result.returncode:
            raise AssertionError(f"herdr {args}: {result.stderr or result.stdout}")
        return json.loads(result.stdout) if result.stdout.lstrip().startswith("{") else {}

    def info(self) -> dict:
        return next(p for p in self.herdr("pane", "list")["result"]["panes"] if p["pane_id"] == self.pane)

    def until(self, what: str, check, seconds: float) -> None:
        began = time.monotonic()
        while time.monotonic() - began < seconds:
            if check():
                print(f"ok   {self.name}: {what} ({time.monotonic() - began:.1f}s)", flush=True)
                return
            time.sleep(0.1)
        state = self.info() if self.server.poll() is None else "server exited"
        raise AssertionError(f"{self.name}: {what} not reached in {seconds}s: {state}")

    def expect(self, title: str | None, seconds: float = 5) -> None:
        self.until(f"title is {title!r}", lambda: self.info().get("title") == title, seconds)

    def emit(self, title: str) -> None:
        self.title_file.write_text(title)

    def action(self, name: str) -> None:
        self.herdr("plugin", "action", "invoke", name, "--plugin", PLUGIN_ID)


def workers(root: Path) -> set[str]:
    listing = subprocess.run(["ps", "-axo", "pid=,args="], capture_output=True, text=True, check=True).stdout
    return {line.split()[0] for line in listing.splitlines() if str(root) in line and " _worker " in line}


def copy_plugin(target: Path) -> Path:
    target.mkdir()
    for name in ("herdr-plugin.toml", "title-sync.py"):
        shutil.copy2(REPO / name, target / name)
    return target


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="hts", dir="/tmp")).resolve()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("HERDR_", "XDG_"))}
    env.update(HOME=str(root), SHELL="/bin/sh")
    for kind in ("CONFIG", "STATE", "DATA", "CACHE"):
        env[f"XDG_{kind}_HOME"] = str(root / kind.lower())
    sessions: list[Session] = []
    try:
        old, new = copy_plugin(root / "plugin-old"), copy_plugin(root / "plugin-new")
        subprocess.run(["herdr", "plugin", "link", str(old)], env=env, check=True, capture_output=True)
        one = Session(root, env, "one")
        sessions.append(one)
        one.expect("Codex: Review retries")  # Started by the [[startup]] hook alone.
        assert one.info()["label"] == "Manual label"
        one.emit("Fix parser")
        one.expect("Codex: Fix parser")
        one.emit("/tmp/some/path")
        one.expect(None)
        assert one.info()["label"] == "Manual label"
        one.emit("Stay visible")
        one.expect("Codex: Stay visible")
        persistent_since = time.monotonic()

        two = Session(root, env, "two")
        sessions.append(two)
        two.expect("Codex: Review retries")
        assert len(workers(root)) == 2, workers(root)
        two.action("stop")
        two.expect(None)
        two.emit("Ignored while stopped")
        time.sleep(1)
        assert two.info().get("title") is None
        assert one.info()["title"] == "Codex: Stay visible"
        two.action("start")
        two.expect("Codex: Ignored while stopped")

        before = workers(root)
        two.herdr("plugin", "unlink", PLUGIN_ID)
        two.herdr("plugin", "link", str(new))

        def upgraded() -> bool:
            args = subprocess.run(["ps", "-axo", "args="], capture_output=True, text=True).stdout
            return args.count(f"{new}/title-sync.py _worker") == 2

        two.until("both workers run the updated plugin", upgraded, 40)
        assert workers(root) == before, "update must keep the worker processes"

        while time.monotonic() - persistent_since < 65:
            assert one.info().get("title") == "Codex: Stay visible", one.info()
            time.sleep(1)
        print("ok   one: title outlived the 60 s TTL", flush=True)

        one.herdr("server", "stop")
        one.until("worker exits with its server", lambda: len(workers(root)) == 1, 10)
        two.herdr("plugin", "disable", PLUGIN_ID)
        two.until("disable clears the title and ends the worker",
                  lambda: two.info().get("title") is None and not workers(root), 40)
        owner = two.info().get("tokens", {}).get("harness_title_sync")
        assert owner is None, f"ownership token left behind: {owner}"
        print("PASS")
        return 0
    finally:
        for session in sessions:
            session.run("server", "stop")
            session.server.terminate()
            session.server.wait(timeout=10)
            session.log.close()
        for log in root.glob("state/**/worker.log"):
            print(f"--- {log.parent.name}\n{log.read_text()}", file=sys.stderr)
        shutil.rmtree(root)


if __name__ == "__main__":
    sys.exit(main())
