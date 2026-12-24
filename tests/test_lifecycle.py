"""Drive the plugin launcher and worker against an isolated Herdr socket."""

from __future__ import annotations

import json
import os
import re
import select
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from contextlib import ExitStack
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "title-sync.py"
PLUGIN_ID = "ravitharuma.harness-title-sync"
SOURCE = f"plugin:{PLUGIN_ID}"


class HerdrRequest(socketserver.StreamRequestHandler):
    def handle(self):
        request = json.loads(self.rfile.readline())
        method, params = request["method"], request["params"]
        herdr = self.server
        if params.get("clear_title"):
            herdr.clear_requested.set()
            herdr.clear_allowed.wait(3)
        with herdr.changed:
            if method == "plugin.list":
                result = {"type": "plugin_list", "plugins": herdr.plugins}
            elif method == "pane.list":
                panes = [
                    {**pane, "tokens": dict(herdr.tokens.get(pane["pane_id"], {}))}
                    for pane in herdr.panes.values()
                ]
                result = {"type": "pane_list", "panes": panes}
            elif method == "pane.report_metadata":
                key = (params["pane_id"], params["source"])
                # Like Herdr: tokens are one pane-wide map, patched by any source; None removes.
                for name, value in params.get("tokens", {}).items():
                    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", name):
                        raise AssertionError(f"Herdr rejects token key {name!r}")
                    pane_tokens = herdr.tokens.setdefault(params["pane_id"], {})
                    if value is None:
                        pane_tokens.pop(name, None)
                    else:
                        pane_tokens[name] = value
                if params.get("clear_title"):
                    herdr.titles.pop(key, None)
                else:
                    herdr.titles[key] = (params["title"], params["ttl_ms"])
                result = {"type": "pane_metadata_reported"}
            elif method == "events.subscribe":
                result = {"type": "events_subscribed"}
            else:
                raise AssertionError(f"Unexpected RPC: {method}")
            self.wfile.write((json.dumps({"id": request["id"], "result": result}) + "\n").encode())
            herdr.requests.append(method)
            if method == "events.subscribe":
                herdr.subscriber = self.request
            herdr.changed.notify_all()
        if method == "events.subscribe":
            self.rfile.read()  # Keep the stream open until the worker disconnects.


class HerdrSocket(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        # macOS has a short Unix-domain socket pathname limit.
        stack = ExitStack()
        self.addCleanup(stack.close)
        root = Path(stack.enter_context(tempfile.TemporaryDirectory(dir="/tmp")))
        self.state_root = root / "state"
        self.home = root / "home"
        self.home.mkdir()
        self.stack = stack
        self.root = root
        self.herdr = self.serve_herdr("h.sock")
        self.addCleanup(self.stop_if_running)
        self.env = {
            **os.environ,
            "HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.home / "config"),
            "HERDR_PLUGIN_ROOT": str(SCRIPT.parent),
            "HERDR_PLUGIN_STATE_DIR": str(self.state_root),
            "HERDR_SOCKET_PATH": self.herdr.server_address,
            "PYTHONDONTWRITEBYTECODE": "1",
        }

    def serve_herdr(self, name):
        herdr = self.stack.enter_context(HerdrSocket(str(self.root / name), HerdrRequest))
        os.chmod(herdr.server_address, 0o600)
        herdr.changed = threading.Condition()
        herdr.clear_requested = threading.Event()
        herdr.clear_allowed = threading.Event()
        herdr.clear_allowed.set()
        herdr.plugins = [self.plugin(SCRIPT.parent)]
        herdr.panes = {"w1:p1": self.pane("Initial task")}
        herdr.titles = {("w1:p2", "other-plugin"): ("Keep this title", 60_000)}
        herdr.tokens = {}
        herdr.requests = []
        herdr.subscriber = None
        thread = threading.Thread(target=herdr.serve_forever, args=(0.01,))
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(herdr.shutdown)
        return herdr

    @property
    def state(self):
        """State directory of the one session most tests use."""
        sessions = list(self.state_root.iterdir()) if self.state_root.exists() else []
        return sessions[0] if len(sessions) == 1 else self.state_root

    def plugin(self, root, enabled=True):
        return {"plugin_id": PLUGIN_ID, "enabled": enabled, "plugin_root": str(root)}

    def pane(self, title):
        return {"pane_id": "w1:p1", "agent": "codex", "terminal_title_stripped": title}

    def command(self, verb, script=SCRIPT, **kwargs):
        return subprocess.run(
            [sys.executable, str(script), verb],
            env=self.env, cwd=self.home, capture_output=True, text=True, timeout=3, **kwargs,
        )

    def action(self, verb, script=SCRIPT, **kwargs):
        try:
            result = self.command(verb, script, **kwargs)
        except subprocess.TimeoutExpired:
            self.fail(f"{verb} did not return as a one-shot command")
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def stop_if_running(self):
        if (self.state / "worker.pid").exists():
            self.command("stop")
            self.wait_for_exit()

    def wait_for(self, condition):
        with self.herdr.changed:
            self.assertTrue(self.herdr.changed.wait_for(condition, timeout=3),
                            f"RPCs: {self.herdr.requests}; titles: {self.herdr.titles}")

    def wait_for_title(self, title):
        self.wait_for(lambda: self.herdr.titles.get(("w1:p1", SOURCE)) == (title, 60_000))

    def wait_for_exit(self):
        deadline = time.monotonic() + 6
        while (self.state / "worker.pid").exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertFalse((self.state / "worker.pid").exists(), "worker did not exit")

    def accelerated_script(self, name, *, handoff=False):
        root = self.root / name
        root.mkdir()
        shutil.copyfile(SCRIPT, root / "bridge.py")
        entry = root / "title-sync.py"
        entry.write_text(
            "import os, sys\nimport bridge\n"
            + ("print(f'handoff pid={os.getpid()}', file=sys.stderr, flush=True)\n" if handoff else "")
            + "bridge.REFRESH_SECONDS = 0.1\nbridge.GIVE_UP_SECONDS = 0.5\nraise SystemExit(bridge.main())\n",
            encoding="utf-8",
        )
        return entry

    def test_concurrent_starts_share_one_worker_and_use_only_plugin_state(self):
        processes = [subprocess.Popen(
            [sys.executable, str(SCRIPT), "start"], env=self.env, cwd=self.home,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        ) for _ in range(4)]
        try:
            for process in processes:
                self.assertEqual(process.wait(timeout=3), 0)
        except subprocess.TimeoutExpired:
            self.fail("concurrent start blocked instead of returning")
        finally:
            for process in processes:
                if process.poll() is None:
                    process.kill()
                    process.wait()
        self.wait_for_title("Codex: Initial task")
        self.wait_for(lambda: self.herdr.subscriber is not None)
        self.assertEqual(self.action("status"), "running")
        self.assertEqual(self.herdr.requests.count("events.subscribe"), 1)
        self.assertEqual({p.name for p in self.state.iterdir()},
                         {"worker.lock", "worker.pid", "worker.log"})
        self.assertEqual(list(self.home.iterdir()), [])

    def test_each_herdr_session_has_its_own_worker(self):
        main = self.herdr
        self.action("start")
        self.wait_for_title("Codex: Initial task")
        self.herdr = self.serve_herdr("second.sock")
        self.env["HERDR_SOCKET_PATH"] = self.herdr.server_address
        self.assertEqual(self.action("status"), "stopped")
        self.action("start")
        self.wait_for_title("Codex: Initial task")
        self.action("stop")
        self.wait_for(lambda: ("w1:p1", SOURCE) not in self.herdr.titles)
        self.herdr = main
        self.env["HERDR_SOCKET_PATH"] = main.server_address
        self.assertEqual(self.action("status"), "running")
        self.assertIn(("w1:p1", SOURCE), main.titles)
        self.action("stop")
        self.wait_for(lambda: ("w1:p1", SOURCE) not in main.titles)

    def test_group_writable_plugin_state_is_tightened(self):
        # Herdr creates the directory with the user's umask, often 002.
        self.state_root.mkdir()
        self.state_root.chmod(0o775)
        self.action("start")
        self.wait_for_title("Codex: Initial task")
        self.assertEqual(self.state_root.stat().st_mode & 0o777, 0o700)

    def test_start_closes_an_inherited_non_stdio_pipe(self):
        read_fd, write_fd = os.pipe()
        try:
            try:
                self.action("start", pass_fds=(write_fd,))
            finally:
                os.close(write_fd)
            self.wait_for_title("Codex: Initial task")
            self.assertTrue(select.select([read_fd], [], [], 1)[0], "worker kept inherited pipe open")
            self.assertEqual(os.read(read_fd, 1), b"")
        finally:
            os.close(read_fd)

    def test_initial_reconcile_and_live_pane_update(self):
        self.action("start")
        self.wait_for_title("Codex: Initial task")
        self.wait_for(lambda: self.herdr.subscriber is not None)
        event = {"event": "pane_updated", "data": {"type": "pane_updated", "pane": self.pane("Live task")}}
        with self.herdr.changed:
            self.herdr.subscriber.sendall((json.dumps(event) + "\n").encode())
        self.wait_for_title("Codex: Live task")
        self.assertEqual(self.herdr.requests.count("pane.list"), 1)

    def test_ownership_token_leaves_other_reporters_tokens_alone(self):
        self.herdr.tokens["w1:p1"] = {"owner": "other-plugin"}
        self.action("start")
        self.wait_for_title("Codex: Initial task")
        self.assertEqual(
            self.herdr.tokens["w1:p1"], {"owner": "other-plugin", "harness_title_sync": SOURCE}
        )
        self.action("stop")
        self.wait_for_exit()
        self.assertEqual(self.herdr.tokens["w1:p1"], {"owner": "other-plugin"})

    def test_ownership_survives_a_crash_and_is_cleared_after_restart(self):
        # A previous worker crashed after titling w1:p3, which no longer shows an agent.
        self.herdr.panes["w1:p3"] = {"pane_id": "w1:p3", "terminal_title_stripped": "~/projects"}
        self.herdr.tokens["w1:p3"] = {"harness_title_sync": SOURCE}
        self.herdr.titles[("w1:p3", SOURCE)] = ("Codex: Stale task", 60_000)
        self.action("start")
        self.wait_for(lambda: ("w1:p3", SOURCE) not in self.herdr.titles)
        self.assertEqual(self.herdr.tokens["w1:p3"], {})

    def test_long_titles_fit_the_80_characters_herdr_keeps(self):
        self.herdr.panes["w1:p1"] = self.pane("Plan " + "x" * 300)
        self.action("start")
        self.wait_for(lambda: ("w1:p1", SOURCE) in self.herdr.titles)
        title = self.herdr.titles[("w1:p1", SOURCE)][0]
        self.assertEqual(len(title), 80)
        self.assertTrue(title.startswith("Codex: Plan x"))

    def test_stop_clears_titles_and_watchdog_does_not_resume(self):
        self.action("start")
        self.wait_for_title("Codex: Initial task")
        self.action("stop")
        self.wait_for_exit()
        self.assertEqual(self.herdr.titles, {("w1:p2", "other-plugin"): ("Keep this title", 60_000)})
        self.assertTrue((self.state / "stopped").is_file())
        self.action("watchdog")
        self.assertEqual(self.action("status"), "stopped")
        self.action("start")
        self.wait_for_title("Codex: Initial task")

    def test_start_while_the_old_worker_is_stopping_resumes_sync(self):
        self.action("start")
        self.wait_for_title("Codex: Initial task")
        self.herdr.clear_allowed.clear()
        self.addCleanup(self.herdr.clear_allowed.set)
        self.action("stop")
        self.assertTrue(self.herdr.clear_requested.wait(3), "worker did not begin to stop")
        self.action("start")
        with self.herdr.changed:
            self.herdr.panes["w1:p1"] = self.pane("Task after restart")
        self.herdr.clear_allowed.set()
        self.wait_for_title("Codex: Task after restart")
        self.assertEqual(self.action("status"), "running")

    def test_refresh_clears_owned_titles_on_disable_or_uninstall(self):
        script = self.accelerated_script("refresh")
        self.env["HERDR_PLUGIN_ROOT"] = str(script.parent)
        for plugins in ([self.plugin(script.parent, enabled=False)], []):
            with self.subTest(plugins=plugins):
                with self.herdr.changed:
                    self.herdr.plugins = [self.plugin(script.parent)]
                    self.herdr.panes["w1:p1"] = self.pane("Initial task")
                    self.herdr.requests.clear()
                self.action("start", script)
                self.wait_for_title("Codex: Initial task")
                with self.herdr.changed:
                    self.herdr.plugins = plugins
                    self.herdr.panes["w1:p1"] = self.pane("Do not publish after disable")
                self.wait_for_exit()
                self.assertGreaterEqual(self.herdr.requests.count("plugin.list"), 2)
                self.assertEqual(self.herdr.titles, {("w1:p2", "other-plugin"): ("Keep this title", 60_000)})

    def test_removed_socket_releases_the_singleton(self):
        self.action("watchdog")
        self.wait_for_title("Codex: Initial task")
        self.wait_for(lambda: self.herdr.subscriber is not None)
        os.unlink(self.herdr.server_address)
        with self.herdr.changed:
            self.herdr.subscriber.shutdown(2)
        self.wait_for_exit()
        self.assertEqual(self.action("status"), "stopped")

    def test_killed_server_with_a_leftover_socket_ends_the_worker(self):
        script = self.accelerated_script("killed")
        self.herdr.plugins = [self.plugin(script.parent)]
        self.action("start", script)
        self.wait_for_title("Codex: Initial task")
        self.wait_for(lambda: self.herdr.subscriber is not None)
        self.herdr.shutdown()
        self.herdr.socket.close()
        with self.herdr.changed:
            self.herdr.subscriber.shutdown(2)
        self.wait_for_exit()
        self.assertTrue(os.path.lexists(self.herdr.server_address))
        self.assertEqual(self.action("status"), "stopped")

    def test_refresh_execs_replacement_with_same_pid_and_lock(self):
        old = self.accelerated_script("old")
        new = self.accelerated_script("new", handoff=True)
        self.env["HERDR_PLUGIN_ROOT"] = str(old.parent)
        self.herdr.plugins = [self.plugin(old.parent)]
        self.action("start", old)
        self.wait_for_title("Codex: Initial task")
        pid = (self.state / "worker.pid").read_text().strip()
        with self.herdr.changed:
            self.herdr.plugins = [self.plugin(new.parent)]
            self.herdr.panes["w1:p1"] = self.pane("Task after upgrade")
        self.wait_for_title("Codex: Task after upgrade")
        self.assertIn(f"handoff pid={pid}", (self.state / "worker.log").read_text())
        self.assertEqual((self.state / "worker.pid").read_text().strip(), pid)
        self.assertEqual(self.action("status"), "running")
