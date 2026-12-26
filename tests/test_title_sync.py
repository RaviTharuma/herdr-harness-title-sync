"""Herdr pane titles mirror trusted harness session titles."""

from __future__ import annotations

import importlib.util
from importlib.machinery import SourceFileLoader
import os
import socket
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "title-sync.py"


def load_module():
    spec = importlib.util.spec_from_loader(
        "herdr_title_sync", SourceFileLoader("herdr_title_sync", str(SCRIPT))
    )
    if spec is None or spec.loader is None:
        raise AssertionError(f"cannot load {SCRIPT}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TitleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.module = load_module()

    def test_builds_branded_title_from_agent_and_osc_title(self) -> None:
        pane = {
            "pane_id": "w1:p1",
            "agent": "claude",
            "terminal_title_stripped": "✳ PR #814 OpenClaw persisted finish",
        }
        self.assertEqual(
            self.module.desired_title(pane),
            "Claude: PR #814 OpenClaw persisted finish",
        )

    def test_manual_label_does_not_establish_agent_identity(self) -> None:
        pane = {
            "pane_id": "w1:p2",
            "label": "codex:homelab:review",
            "terminal_title_stripped": "Codex: Review storage recovery",
        }
        self.assertIsNone(self.module.desired_title(pane))

    def test_normalizes_native_prefixes_without_double_prefixing(self) -> None:
        pane = {
            "pane_id": "w1:p3",
            "agent": "opencode",
            "terminal_title_stripped": "OC | Aktueller Stand in Kürze",
        }
        self.assertEqual(
            self.module.desired_title(pane),
            "OpenCode: Aktueller Stand in Kürze",
        )

    def test_removes_spinner_frame_after_harness_prefix(self) -> None:
        pane = {
            "agent": "hermes",
            "terminal_title_stripped": "Hermes: ⠋ PR #814 recovery review",
        }
        self.assertEqual(
            self.module.desired_title(pane),
            "Hermes: PR #814 recovery review",
        )

    def test_removes_spinner_frame_before_harness_prefix(self) -> None:
        pane = {
            "agent": "hermes",
            "terminal_title_stripped": "⠋ Hermes: PR #814 recovery review",
        }
        self.assertEqual(
            self.module.desired_title(pane),
            "Hermes: PR #814 recovery review",
        )

    def test_title_is_stable_across_spinner_frames(self) -> None:
        titles = {
            self.module.desired_title({"agent": "omp", "terminal_title_stripped": f"π {frame} Review the rollout"})
            for frame in ("⠋", "⠇", "⣠", ">")
        }
        self.assertEqual(titles, {"OMP: Review the rollout"})

    def test_spinner_frames_do_not_weaken_the_filter(self) -> None:
        for agent, title in (
            ("omp", "⠋ omp ⠋ --resume"),
            ("codex", "⠋ codex ⠋ --help"),
            ("claude", "✳ claude ⠋ --dangerously-skip-permissions"),
            ("pi", "⠋ pi⠋A/B"),
            ("omp", "π ⠋ /tmp/project"),
            ("omp", "π ⠋ git status"),
            ("omp", "π ⠋ Oh My Pi"),
        ):
            with self.subTest(title=title):
                self.assertIsNone(self.module.desired_title({"agent": agent, "terminal_title_stripped": title}))

    def test_removes_spinner_frame_next_to_symbol_or_separator(self) -> None:
        for title, expected in (
            ("🚀 ⠋ Review", "OMP: 🚀 Review"),
            ("π ⠋: Review", "OMP: Review"),
            ("π: ⠋ > Review", "OMP: Review"),
        ):
            with self.subTest(title=title):
                pane = {"agent": "omp", "terminal_title_stripped": title}
                self.assertEqual(self.module.desired_title(pane), expected)

    def test_keeps_a_sign_glued_to_the_title_after_the_prefix(self) -> None:
        for title, expected in (
            ("Hermes: -1 offset", "Hermes: -1 offset"),
            ("Hermes: ⠋ -1 offset", "Hermes: -1 offset"),
            ("Hermes - -2 retries", "Hermes: -2 retries"),
            ("Hermes:-1 offset", "Hermes: -1 offset"),
            ("Hermes -> Review", "Hermes: Review"),
            ("Hermes->Review", "Hermes: Review"),
            ("Hermes: --verbose flag is ignored", "Hermes: --verbose flag is ignored"),
            ("Hermes: --verbose fails", "Hermes: --verbose fails"),
            ("Hermes: -O2 regression", "Hermes: -O2 regression"),
            ("Hermes: -.5 offset", "Hermes: -.5 offset"),
            ("Hermes: -$5 refund", "Hermes: -$5 refund"),
            ("Hermes -- Fix", "Hermes: Fix"),
        ):
            with self.subTest(title=title):
                pane = {"agent": "hermes", "terminal_title_stripped": title}
                self.assertEqual(self.module.desired_title(pane), expected)

    def test_flags_behind_a_sparkle_or_emoji_are_hidden(self) -> None:
        # The decoration strip must not eat the dashes: "✳ --help" is the leftover of a launch, not a task.
        for agent, title in (
            ("omp", "omp: π ✳ --help"),
            ("omp", "omp: π 🚀 --help"),
            ("omp", "omp: ✳ --help"),
            ("codex", "codex: ✳ --dry-run"),
            ("hermes", "✳ --verbose"),
            ("codex", "codex: ✳ --cd /tmp/demo"),
            ("omp", "✳ --rm x.txt"),
            ("codex", "codex: --cd /tmp/demo"),
            ("codex", "--git status"),
            ("codex", "✳ --codex: git status"),
            ("codex", "✳ --codex: --help"),
            ("codex", "Codex: ⠋ --one⠋--two"),
            ("codex", "✳ --Codex: --one⠋--two"),
            ("codex", "✳ --Codex: ✳ --help"),
        ):
            with self.subTest(agent=agent, title=title):
                self.assertIsNone(self.module.desired_title({"agent": agent, "terminal_title_stripped": title}))
        # The empty/default-title and display rules stay on the original chain.
        for agent, title, expected in (
            ("codex", "✳ --codex:", None),
            ("codex", "Codex: ✳ --Codex: Review patch", "Codex: --Review patch"),
            # A frame inside the title must not join two words into a fake flag.
            ("codex", "✳ --verbose⠋ fails", "Codex: --verbose⠋ fails"),
            # A task ending in a frame keeps its v0.1.5 display.
            ("codex", "Codex: Explain sh -lc ⠋", "Codex: Explain sh -lc ⠋"),
            # A frame inside a flag value breaks the value, so the title stays a task.
            ("codex", "✳ --verbose=on⠋fails", "Codex: --verbose=on⠋fails"),
        ):
            with self.subTest(agent=agent, title=title):
                self.assertEqual(self.module.desired_title({"agent": agent, "terminal_title_stripped": title}), expected)

    def test_flags_left_by_a_launch_command_are_not_titles(self) -> None:
        for agent, title in (("hermes", "Hermes --resume"), ("codex", "Codex: -h"), ("pi", "Pi: ⠋ ⠋ --help"), ("omp", "OMP --model x"),
            ("omp", "oh my pi --resume"), ("omp", "Oh My Pi --resume abc"), ("codex", "--model=x -v"),
        ):
            with self.subTest(title=title):
                self.assertIsNone(self.module.desired_title({"agent": agent, "terminal_title_stripped": title}))

    def test_removes_frames_behind_stacked_harness_names(self) -> None:
        for agent, title, expected in (
            ("omp", "omp: π ⠋ Review", "OMP: Review"),
            ("omp", "OMP | π ⣠ Review", "OMP: Review"),
            ("omp", "⠋ omp: π: ⠋ Review", "OMP: Review"),
            ("claude", "Claude: ✳ Claude: ⠋ Review", "Claude: Review"),
            ("omp", "OMP: Codex: rate limits", "OMP: Codex: rate limits"),
            ("omp", "OMP: Codex: ⠋ rate limits", "OMP: Codex: rate limits"),
            ("claude", "Claude: ✳ Codex: rate limits", "Claude: Codex: rate limits"),
            ("omp", "π > Codex --model flag ignored", "OMP: Codex --model flag ignored"),
            ("hermes", "Hermes: Claude --resume fails", "Hermes: Claude --resume fails"),
            ("omp", "π > Claude - Codex bridge", "OMP: Claude - Codex bridge"),
            ("codex", "Codex: Cursor - blinking bug", "Codex: Cursor - blinking bug"),
        ):
            with self.subTest(title=title):
                pane = {"agent": agent, "terminal_title_stripped": title}
                self.assertEqual(self.module.desired_title(pane), expected)

    def test_rejects_any_installed_command_with_at_most_one_argument(self) -> None:
        with tempfile.TemporaryDirectory() as bin_dir:
            for name in ("make", "just", "pytest", "lazygit", "sort", "find"):
                tool = Path(bin_dir) / name
                tool.write_text("#!/bin/sh\n")
                tool.chmod(0o755)
            with mock.patch.dict(os.environ, {"PATH": bin_dir}):
                for title in ("make test", "just lint", "pytest tests/unit", "lazygit", "⠋ just lint", "✳ make"):
                    with self.subTest(title=title):
                        self.assertIsNone(self.module.desired_title({"agent": "codex", "terminal_title": title}))
                for title in ("make login faster", "just lint the docs", "fix tests", "Make test", "review"):
                    with self.subTest(title=title):
                        self.assertEqual(
                            self.module.desired_title({"agent": "codex", "terminal_title": title}), f"Codex: {title}"
                        )
                # Behind a harness name the harness wrote the title, for example a typed prompt.
                for title, expected in (("π > sort imports", "OMP: sort imports"), ("omp: π ⠋ find bugs", "OMP: find bugs")):
                    with self.subTest(title=title):
                        self.assertEqual(self.module.desired_title({"agent": "omp", "terminal_title": title}), expected)
                # Session databases hold chat titles, so a short lowercase one is kept there.
                for title in ("sort imports", "find bugs", "Claude --resume fails"):
                    with self.subTest(fallback=title):
                        self.assertEqual(self.module.desired_title({"agent": "hermes"}, title), f"Hermes: {title}")

    def test_a_decorated_installed_command_with_a_flag_is_hidden(self) -> None:
        with tempfile.TemporaryDirectory() as bin_dir:
            tool = Path(bin_dir) / "f4ke"
            tool.write_text("#!/bin/sh\n")
            tool.chmod(0o755)
            with mock.patch.dict(os.environ, {"PATH": bin_dir}):
                self.module._is_installed.cache_clear()
                for title in ("✳ --f4ke test", "--f4ke test"):
                    with self.subTest(title=title):
                        self.assertIsNone(self.module.desired_title({"agent": "codex", "terminal_title": title}))

    def test_a_program_installed_later_counts_after_the_next_refresh(self) -> None:
        pane = {"agent": "codex", "terminal_title": "newtool run"}
        with tempfile.TemporaryDirectory() as bin_dir, mock.patch.dict(os.environ, {"PATH": bin_dir}):
            self.module._is_installed.cache_clear()
            self.assertEqual(self.module.desired_title(pane), "Codex: newtool run")
            tool = Path(bin_dir) / "newtool"
            tool.write_text("#!/bin/sh\n")
            tool.chmod(0o755)
            with mock.patch.object(self.module, "rpc", return_value={"panes": []}):
                self.module.reconcile("/tmp/herdr.sock", {})
            self.assertIsNone(self.module.desired_title(pane))

    def test_a_sentence_about_a_harness_flag_is_a_title(self) -> None:
        for agent, title, expected in (
            ("claude", "✳ Claude --resume fails on macOS", "Claude: Claude --resume fails on macOS"),
            ("codex", "Codex -m flag is ignored by resume", "Codex: Codex -m flag is ignored by resume"),
            ("hermes", "Hermes --resume loses the session title", "Hermes: Hermes --resume loses the session title"),
        ):
            with self.subTest(title=title):
                self.assertEqual(self.module.desired_title({"agent": agent, "terminal_title_stripped": title}), expected)
        # A real launch command still stays hidden, with any number of arguments.
        for title in ("✳ claude --resume", "codex --model example -c x=1", "Hermes --resume abc123", "OMP --model x --thinking high"):
            with self.subTest(title=title):
                self.assertIsNone(self.module.desired_title({"agent": "claude", "terminal_title_stripped": title}))

    def test_removes_any_frame_behind_a_foreign_harness_name(self) -> None:
        for title, expected in (
            ("omp: ✳ codex: ✳ test login", "OMP: codex: test login"),
            ("omp: ✳ Codex: ⠋ ✳ rate limits", "OMP: Codex: rate limits"),
            ("OMP: Codex: Claude: ⠋ Review", "OMP: Codex: Claude: Review"),
            ("OMP: Codex: OMP: ⠋ Review", "OMP: Codex: Review"),  # The pane's own name is noise anywhere.
        ):
            with self.subTest(title=title):
                self.assertEqual(self.module.desired_title({"agent": "omp", "terminal_title_stripped": title}), expected)

    def test_flag_shaped_database_titles_are_kept(self) -> None:
        for title in ("--verbose", "-fix login", "--dry-run output differs"):
            with self.subTest(title=title):
                self.assertEqual(self.module.desired_title({"agent": "hermes"}, title), f"Hermes: {title}")
        self.assertIsNone(self.module.desired_title({"agent": "hermes", "terminal_title_stripped": "--verbose"}))

    def test_long_stacked_titles_are_cleaned_quickly(self) -> None:
        import time
        for key, title in (
            ("terminal_title_stripped", "omp: " * 5000 + "Review"),
            ("terminal_title_stripped", "π ⠋ " * 5000 + "Review"),
            ("terminal_title_stripped", "x" * 200_000),
            ("terminal_title", "\x1b]" * 20_000),  # Unterminated escapes rescan the rest of the string.
            ("terminal_title", "\x1b]x" * 20_000),
        ):
            with self.subTest(key=key, length=len(title)):
                started = time.perf_counter()
                result = self.module.desired_title({"agent": "omp", key: title})
                self.assertLess(time.perf_counter() - started, 1.0)
                self.assertTrue(result is None or len(result) <= self.module.MAX_TITLE_CHARS)
        started = time.perf_counter()
        self.assertEqual(self.module.desired_title({"agent": "hermes"}, "Review " + "\x1b]" * 20_000)[:14], "Hermes: Review")
        self.assertLess(time.perf_counter() - started, 1.0)

    def test_the_pi_symbol_needs_no_separator_in_its_own_panes(self) -> None:
        for agent, title, expected in (
            ("omp", "omp: π Review", "OMP: Review"),
            ("omp", "omp: π ⠋ --dry-run fails", "OMP: --dry-run fails"),
            ("omp", "π Review the rollout", "OMP: Review the rollout"),
            ("omp", "π π Review", "OMP: Review"),
            ("omp", "π-calculus notes", "OMP: π-calculus notes"),
            ("omp", "omp: Codex: π approximation bug", "OMP: Codex: π approximation bug"),  # Behind a kept name π is text.
            ("pi", "Pi: π Plan the migration", "Pi: Plan the migration"),
            ("hermes", "Hermes: π-calculus notes", "Hermes: π-calculus notes"),
            ("claude", "Claude: π is 3.14", "Claude: π is 3.14"),
            ("claude", "π is 3.14", "Claude: π is 3.14"),
            ("codex", "codex: π approximation bug", "Codex: π approximation bug"),
        ):
            with self.subTest(agent=agent, title=title):
                self.assertEqual(self.module.desired_title({"agent": agent, "terminal_title_stripped": title}), expected)
        # Behind the symbol a command is still a command.
        for agent, title in (("omp", "omp: π git status"), ("omp", "π git status"), ("pi", "π git status"), ("omp", "omp: Codex: π git status"),
            ("omp", "omp: π ⠋ --help"), ("omp", "omp: π > --help"), ("pi", "pi: π | --resume")):
            with self.subTest(agent=agent, title=title):
                self.assertIsNone(self.module.desired_title({"agent": agent, "terminal_title_stripped": title}))

    def test_keeps_other_leading_symbols(self) -> None:
        pane = {"agent": "hermes", "terminal_title_stripped": "Hermes: 🚀 Launch review"}
        self.assertEqual(self.module.desired_title(pane), "Hermes: 🚀 Launch review")

    def test_rejects_shell_paths_commands_and_unknown_harnesses(self) -> None:
        rejected = (
            {
                "agent": "codex",
                "terminal_title_stripped": "user@host:~/projects/repo",
            },
            {
                "agent": "codex",
                "terminal_title_stripped": "exec /home/user/.local/bin/python3 -I",
            },
            {
                "agent": "omp",
                "terminal_title_stripped": "omp sh -lc",
            },
            {
                "agent": "hermes",
                "terminal_title_stripped": "Hermes: /home/user/project",
            },
            {
                "agent": "hermes",
                "terminal_title_stripped": "Hermes: ~/project",
            },
            {
                "agent": "hermes",
                "terminal_title_stripped": "Hermes: C:\\Users\\name\\repo",
            },
            {
                "agent": "hermes",
                "terminal_title_stripped": "Hermes: file:///tmp/project",
            },
            {
                "agent": "hermes",
                "terminal_title_stripped": "Hermes: ✳ /tmp/project",
            },
            {
                "agent": "hermes",
                "terminal_title_stripped": "Hermes: ✳ C:\\Users\\name\\repo",
            },
            {
                "agent": "agy",
                "terminal_title_stripped": "⠋ AGY",
            },
            {
                "label": "shell:repo",
                "terminal_title_stripped": "A useful looking title",
            },
        )
        for pane in rejected:
            with self.subTest(pane=pane):
                self.assertIsNone(self.module.desired_title(pane))

    def test_removes_controls_collapses_space_and_bounds_title(self) -> None:
        pane = {
            "agent": "pi",
            "terminal_title_stripped": "Pi: \x1b[31mPlan\n" + ("x" * 300),
        }
        title = self.module.desired_title(pane)
        self.assertIsNotNone(title)
        assert title is not None
        self.assertTrue(title.startswith("Pi: Plan "))
        self.assertNotIn("\x1b", title)
        self.assertNotIn("\n", title)
        self.assertEqual(len(title), 80)  # Herdr itself keeps only 80 characters.


class SyncTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.module = load_module()

    def test_reports_owned_metadata_once_and_clears_only_owned_title(self) -> None:
        calls: list[tuple[str, dict[str, object]]] = []

        def rpc(_path: str, method: str, params: dict[str, object]):
            calls.append((method, params))
            return {}

        managed: dict[str, str] = {}
        pane = {
            "pane_id": "w1:p1",
            "agent": "claude",
            "terminal_title_stripped": "Fix title propagation",
        }

        with mock.patch.object(self.module, "rpc", side_effect=rpc):
            self.module.sync_pane("/tmp/herdr.sock", pane, managed)
            self.module.sync_pane("/tmp/herdr.sock", pane, managed)
            self.module.sync_pane(
                "/tmp/herdr.sock",
                {"pane_id": "w1:p1", "agent": "claude"},
                managed,
            )
            self.module.sync_pane(
                "/tmp/herdr.sock",
                {"pane_id": "w1:p2", "agent": "claude"},
                managed,
            )

        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0][0], "pane.report_metadata")
        self.assertEqual(
            calls[0][1],
            {
                "pane_id": "w1:p1",
                "source": self.module.SOURCE,
                "title": "Claude: Fix title propagation",
                "tokens": {"harness_title_sync": self.module.SOURCE},
                "ttl_ms": self.module.TTL_MS,
            },
        )
        self.assertEqual(
            calls[1][1],
            {
                "pane_id": "w1:p1",
                "source": self.module.SOURCE,
                "clear_title": True,
                "tokens": {"harness_title_sync": None},
            },
        )
        self.assertEqual(managed, {})

    def test_harness_exit_clears_owned_title_without_renewing_manual_label(self) -> None:
        calls: list[dict[str, object]] = []

        def rpc(_path: str, _method: str, params: dict[str, object]):
            calls.append(params)
            return {}

        managed = {"w1:p1": "Claude: Fix title propagation"}
        pane = {
            "pane_id": "w1:p1",
            "label": "claude:homelab:manual",
            "terminal_title_stripped": "Claude: Fix title propagation",
        }

        with mock.patch.object(self.module, "rpc", side_effect=rpc):
            self.module.sync_pane("/tmp/herdr.sock", pane, managed, refresh=True)

        self.assertEqual(
            calls,
            [
                {
                    "pane_id": "w1:p1",
                    "source": self.module.SOURCE,
                    "clear_title": True,
                    "tokens": {"harness_title_sync": None},
                }
            ],
        )
        self.assertEqual(managed, {})

    def test_extracts_full_pane_from_update_event(self) -> None:
        pane = {"pane_id": "w1:p1", "terminal_title_stripped": "Topic"}
        self.assertEqual(
            self.module.pane_from_event(
                {
                    "event": "pane_updated",
                    "data": {"type": "pane_updated", "pane": pane},
                }
            ),
            pane,
        )
        self.assertIsNone(
            self.module.pane_from_event(
                {"event": "pane.focused", "data": {"pane_id": "w1:p1"}}
            )
        )

    def test_reads_hermes_title_by_reported_session_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            database = Path(tmp) / ".hermes" / "state.db"
            database.parent.mkdir()
            connection = sqlite3.connect(database)
            connection.execute(
                "create table sessions (id text primary key, session_key text, title text)"
            )
            connection.execute(
                "insert into sessions values (?, ?, ?)",
                ("hermes-42", "agent:main:local:42", "Plan durable recovery"),
            )
            connection.commit()
            connection.close()
            os.chmod(database, 0o400)

            pane = {
                "pane_id": "w1:p4",
                "agent": "hermes",
                "agent_session": {"kind": "id", "value": "hermes-42"},
            }
            with mock.patch.object(self.module, "home_dir", return_value=Path(tmp)):
                self.assertEqual(
                    self.module.fallback_title("/tmp/herdr.sock", pane),
                    "Plan durable recovery",
                )

    def test_hermes_fallback_requires_exact_reported_session_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            database = Path(tmp) / ".hermes" / "state.db"
            database.parent.mkdir()
            connection = sqlite3.connect(database)
            connection.execute(
                "create table sessions (id text primary key, session_key text, title text)"
            )
            connection.executemany(
                "insert into sessions values (?, ?, ?)",
                (
                    ("hermes-42", "agent:main:local:42", "Exact database id"),
                    ("other-id", "session-key-only", "Session key must not match"),
                ),
            )
            connection.commit()
            connection.close()
            os.chmod(database, 0o400)

            rejected_sessions = (
                None,
                {"kind": "key", "value": "hermes-42"},
                {"kind": "id", "value": ""},
                {"kind": "id", "value": "session-key-only"},
            )
            for index, session in enumerate(rejected_sessions):
                with self.subTest(session=session):
                    calls: list[dict[str, object]] = []

                    def rpc(_path: str, _method: str, params: dict[str, object]):
                        calls.append(params)
                        return {}

                    pane = {
                        "pane_id": f"w1:hermes-{index}",
                        "agent": "hermes",
                        "label": "hermes:manual-label",
                    }
                    if session is not None:
                        pane["agent_session"] = session
                    with (
                        mock.patch.object(
                            self.module, "home_dir", return_value=Path(tmp)
                        ),
                        mock.patch.object(self.module, "rpc", side_effect=rpc),
                    ):
                        self.module.sync_pane("/tmp/herdr.sock", pane, {})

                    self.assertEqual(calls, [])

    def test_rejects_prompts_commands_and_stock_names(self) -> None:
        for title in (
            "user@example: ~/projects/x", "user@example: /srv", "~", "src/secret/app.py",
            "vim /etc/passwd", "git push origin main", "sudo rm -rf /tmp/x", "ssh example",
            "python3 -B x.py", "node /usr/bin/claude", "make -j8", "find . -name x",
            "claude --dangerously-skip-permissions", "codex -p work", "npm run dev",
            "codex resume 0000-11 -m example-model -c x=1", "opencode run --model example Fix it",
            "✳ Claude Code", "Codex CLI", "OpenAI Codex",
            "user@example ~/projects/x", "example: ~/projects/x", "example: /srv/x", "user@example",
            "[user@example projects]$", "[example] codex ~/p/x", "[example] vim /srv/x", "[example] /srv/x", "[example] /",
            "[example] /srv/my dir", "[example] ~/my dir", "[example] vim ~/my dir", "~/my dir", "/srv/my dir",
            "codex ~/my dir", "vim /srv/my dir", "user@example: ~/my dir", "example: /srv/my dir", "codex ~",
            "codex resume 0000-11", "ENV=1 codex",
        ):
            with self.subTest(title=title):
                self.assertIsNone(self.module.desired_title({"agent": "codex", "terminal_title": title}))

    def test_rejects_every_bare_agent_id(self) -> None:
        for agent in self.module.BRANDS:
            with self.subTest(agent=agent):
                for title in (agent, f"✳ {agent}"):
                    self.assertIsNone(self.module.desired_title({"agent": agent, "terminal_title": title}))

    def test_keeps_task_titles_that_resemble_commands(self) -> None:
        for title in (
            "Git push fails in CI", "make login faster", "find the slow query",
            "Fix the --verbose flag", "Python 3.14 migration", "Review a/b testing",
            "go through open issues", "Claude Code hooks cleanup", "Codex resume loses -m flag",
            "[WIP] Fix parser", "https://example.com/a VS https://example.com/b", "CI/CD", "API: /users returns 500", "codex title sync",
        ):
            with self.subTest(title=title):
                self.assertEqual(
                    self.module.desired_title({"agent": "codex", "terminal_title": title}), f"Codex: {title}"
                )
        self.assertEqual(
            self.module.desired_title({"agent": "claude", "terminal_title": "Claude - Fix parser"}),
            "Claude: Fix parser",
        )

    def test_reads_devin_title_by_reported_session_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            database = (
                Path(tmp) / ".local" / "share" / "devin" / "cli" / "sessions.db"
            )
            database.parent.mkdir(parents=True)
            connection = sqlite3.connect(database)
            connection.execute(
                "create table sessions (id text primary key, title text)"
            )
            connection.execute(
                "insert into sessions values (?, ?)",
                ("button-dish", "Save a memorix gotcha note"),
            )
            connection.commit()
            connection.close()
            os.chmod(database, 0o400)

            pane = {
                "pane_id": "w1:p8",
                "agent": "devin",
                "agent_session": {"kind": "id", "value": "button-dish"},
            }
            with (
                mock.patch.object(self.module, "home_dir", return_value=Path(tmp)),
                mock.patch.dict(os.environ, {}, clear=False),
            ):
                os.environ.pop("XDG_DATA_HOME", None)
                self.assertEqual(
                    self.module.fallback_title("/tmp/herdr.sock", pane),
                    "Save a memorix gotcha note",
                )

    def test_devin_fallback_requires_exact_reported_session_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            database = (
                Path(tmp) / ".local" / "share" / "devin" / "cli" / "sessions.db"
            )
            database.parent.mkdir(parents=True)
            connection = sqlite3.connect(database)
            connection.execute(
                "create table sessions (id text primary key, title text)"
            )
            connection.execute(
                "insert into sessions values (?, ?)",
                ("button-dish", "Exact database id"),
            )
            connection.commit()
            connection.close()
            os.chmod(database, 0o400)

            rejected_sessions = (
                None,
                {"kind": "key", "value": "button-dish"},
                {"kind": "id", "value": ""},
                {"kind": "id", "value": "unknown-slug"},
            )
            pane_base = {"pane_id": "w1:p9", "agent": "devin"}
            with (
                mock.patch.object(self.module, "home_dir", return_value=Path(tmp)),
                mock.patch.dict(os.environ, {}, clear=False),
            ):
                os.environ.pop("XDG_DATA_HOME", None)
                for session in rejected_sessions:
                    with self.subTest(session=session):
                        pane = dict(pane_base)
                        if session is not None:
                            pane["agent_session"] = session
                        self.assertIsNone(
                            self.module.fallback_title("/tmp/herdr.sock", pane)
                        )

    def test_devin_fallback_honors_xdg_data_home(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            xdg_data = Path(tmp) / "xdg-data"
            database = xdg_data / "devin" / "cli" / "sessions.db"
            database.parent.mkdir(parents=True)
            connection = sqlite3.connect(database)
            connection.execute(
                "create table sessions (id text primary key, title text)"
            )
            connection.execute(
                "insert into sessions values (?, ?)",
                ("button-dish", "XDG data home title"),
            )
            connection.commit()
            connection.close()
            os.chmod(database, 0o400)

            pane = {
                "pane_id": "w1:p10",
                "agent": "devin",
                "agent_session": {"kind": "id", "value": "button-dish"},
            }
            with (
                # home_dir deliberately points at an empty tree: a hit proves
                # the lookup went through XDG_DATA_HOME, not the default.
                mock.patch.object(
                    self.module, "home_dir", return_value=Path(tmp) / "empty-home"
                ),
                mock.patch.dict(os.environ, {"XDG_DATA_HOME": str(xdg_data)}),
            ):
                self.assertEqual(
                    self.module.fallback_title("/tmp/herdr.sock", pane),
                    "XDG data home title",
                )

    def test_openclaw_launch_session_is_not_a_live_identity(self) -> None:
        pane = {"pane_id": "w1:p5", "agent": "openclaw"}
        with mock.patch.object(self.module, "rpc") as rpc:
            self.assertIsNone(self.module.fallback_title("/tmp/herdr.sock", pane))
        rpc.assert_not_called()

    def test_sync_uses_read_only_fallback_when_osc_title_is_missing(self) -> None:
        calls: list[dict[str, object]] = []

        def rpc(_path: str, _method: str, params: dict[str, object]):
            calls.append(params)
            return {}

        pane = {"pane_id": "w1:p7", "agent": "hermes"}
        with (
            mock.patch.object(self.module, "rpc", side_effect=rpc),
            mock.patch.object(
                self.module, "fallback_title", return_value="Repair provider routing"
            ),
        ):
            self.module.sync_pane("/tmp/herdr.sock", pane, {})
        self.assertEqual(calls[0]["title"], "Hermes: Repair provider routing")

    def test_sync_uses_fallback_when_osc_title_is_unusable(self) -> None:
        calls: list[dict[str, object]] = []

        def rpc(_path: str, _method: str, params: dict[str, object]):
            calls.append(params)
            return {}

        pane = {
            "pane_id": "w1:p8",
            "agent": "hermes",
            "terminal_title_stripped": "python -m hermes",
        }
        with (
            mock.patch.object(self.module, "rpc", side_effect=rpc),
            mock.patch.object(
                self.module, "fallback_title", return_value="Repair provider routing"
            ),
        ):
            self.module.sync_pane("/tmp/herdr.sock", pane, {})
        self.assertEqual(calls[0]["title"], "Hermes: Repair provider routing")

    def test_path_titles_use_the_database_fallback(self) -> None:
        path_titles = (
            "/home/user/project",
            "~/project",
            "./project",
            "../project",
            "{cwd}/project",
            "✳ /home/user/project",
            "Hermes: ✳ /home/user/project",
            r"C:\Users\name\repo",
            r"Hermes: ✳ C:\Users\name\repo",
            r"\\server\share",
            "file:///tmp/project",
        )
        for index, raw_title in enumerate(path_titles):
            with self.subTest(raw_title=raw_title):
                calls: list[dict[str, object]] = []

                def rpc(_path: str, _method: str, params: dict[str, object]):
                    calls.append(params)
                    return {}

                pane = {
                    "pane_id": f"w1:path-{index}",
                    "agent": "hermes",
                    "terminal_title_stripped": raw_title,
                }
                with (
                    mock.patch.object(self.module, "rpc", side_effect=rpc),
                    mock.patch.object(
                        self.module,
                        "fallback_title",
                        return_value="Repair provider routing",
                    ),
                ):
                    self.module.sync_pane("/tmp/herdr.sock", pane, {})
                self.assertEqual(
                    calls[0]["title"],
                    "Hermes: Repair provider routing",
                )

    def test_decorated_path_titles_use_the_database_fallback(self) -> None:
        path_titles = (
            "Hermes: ⠋ /tmp/project",
            r"Hermes: ⠋ C:\Users\name\repo",
            "Hermes: ⠋ file:///tmp/project",
            "⠋ Hermes: /tmp/project",
            r"⠋ Hermes: C:\Users\name\repo",
            "⠋ Hermes: file:///tmp/project",
        )
        for index, raw_title in enumerate(path_titles):
            with self.subTest(raw_title=raw_title):
                calls: list[dict[str, object]] = []

                def rpc(_path: str, _method: str, params: dict[str, object]):
                    calls.append(params)
                    return {}

                pane = {
                    "pane_id": f"w1:decorated-path-{index}",
                    "agent": "hermes",
                    "terminal_title_stripped": raw_title,
                }
                with (
                    mock.patch.object(self.module, "rpc", side_effect=rpc),
                    mock.patch.object(
                        self.module,
                        "fallback_title",
                        return_value="Repair provider routing",
                    ),
                ):
                    self.module.sync_pane("/tmp/herdr.sock", pane, {})
                self.assertEqual(calls[0]["title"], "Hermes: Repair provider routing")


class SocketTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.module = load_module()

    def test_accepts_only_current_user_private_unix_socket(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "herdr.sock"
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            try:
                sock.bind(str(path))
                os.chmod(path, 0o600)
                self.module.validate_socket(str(path))

                os.chmod(path, 0o660)
                with self.assertRaises(self.module.SyncError):
                    self.module.validate_socket(str(path))
            finally:
                sock.close()

    def test_rejects_regular_file_and_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            regular = Path(tmp) / "regular"
            regular.write_text("not a socket", encoding="utf-8")
            link = Path(tmp) / "link"
            link.symlink_to(regular)
            for path in (regular, link):
                with self.subTest(path=path):
                    with self.assertRaises(self.module.SyncError):
                        self.module.validate_socket(str(path))


if __name__ == "__main__":
    unittest.main()
