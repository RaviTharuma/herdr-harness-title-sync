#!/usr/bin/env python3
"""Mirror trusted harness terminal titles into Herdr pane metadata."""

from __future__ import annotations

import fcntl
import functools
import hashlib
import json
import os
import re
import shutil
import signal
import socket
import sqlite3
import stat
import subprocess
import sys
import time
import unicodedata
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote

PLUGIN_ID = "ravitharuma.harness-title-sync"
SOURCE = f"plugin:{PLUGIN_ID}"
TTL_MS = 60_000
REFRESH_SECONDS = 20
GIVE_UP_SECONDS = 30
MAX_TITLE_CHARS = 80  # Herdr keeps only the first 80 characters of a reported title.
# Only the start of a title matters; the bound keeps peeling thousands of stacked prefixes fast.
MAX_SOURCE_CHARS = 512
OWNER_TOKEN = "harness_title_sync"  # Tokens are pane-wide, so the key is namespaced.
MAX_LINE_BYTES = 512 * 1024

BRANDS = {
    "agy": "AGY",
    "amp": "Amp",
    "antigravity": "AGY",
    "claude": "Claude",
    "codex": "Codex",
    "cursor": "Cursor",
    "cursor-agent": "Cursor",
    "devin": "Devin",
    "grok": "Grok",
    "hermes": "Hermes",
    "oh-my-openagent": "Oh My OpenAgent",
    "oh-my-pi": "OMP",
    "omo": "Oh My OpenAgent",
    "omo-native": "OmO Native",
    "omp": "OMP",
    "openclaw": "OpenClaw",
    "opencode": "OpenCode",
    "pi": "Pi",
    "pi-agent": "Pi",
    "prime": "Prime",
}

HARNESS_NAMES = (
    r"(?:agy|amp|antigravity|claude|codex|cursor(?: agent)?|devin|grok|hermes|"
    r"oh[- ]?my[- ]?openagent|oh[- ]?my[- ]?pi|omo(?: native)?|omp|"
    r"openclaw|opencode|oc|pi|prime|π)"
)
# Dashes are a separator only before space, another separator or the end; "-1" and "--verbose" are title text.
PREFIX_RE = re.compile(
    rf"^(?P<name>{HARNESS_NAMES})\s*(?:(?:[:|>–—\u2800-\u28ff]|-+(?=[\s:|>–—\u2800-\u28ff]|$))\s*)+", re.IGNORECASE
)
# A harness name followed only by flags, each with at most one value; "Claude --resume fails on macOS" is prose.
LAUNCH_RE = re.compile(rf"{HARNESS_NAMES}(?:\s+--?[A-Za-z][\w-]*(?:=\S*)?(?:\s+[^\s-]\S*)?)+", re.IGNORECASE)
# OMP and Pi print their symbol right before the task, as in "π Review", with no separator.
PI_SYMBOL_RE = re.compile(r"^π\s+")
FLAGS_ONLY_RE = re.compile(r"(?:--?[A-Za-z][\w-]*(?:=\S*)?(?:\s+|$))+")
# Braille frames animate while a harness works; a copied frame would freeze in the pane title.
SPINNER_RE = re.compile(r"^(?:(?:✳️?|[\u2800-\u28ff])\s*)+")
# Undecoration strips a leading ✳ or emoji but keeps the dashes of a flag, as in "✳ --help".
DECORATION_RE = re.compile(r"^(?:[^\wπ./~{\\-]|-+(?![\w-]))+", re.UNICODE)
# The aggressive form strips the dashes too, so a decorated "✳ --cd /tmp/demo" still exposes "cd /tmp/demo".
AGGRESSIVE_UNDECORATION_RE = re.compile(r"^[^\wπ./~{\\]+", re.UNICODE)
# v0.1.5 removed a frame together with the space behind it, joining the words around it.
FRAME_JOIN_RE = re.compile(r"[\u2800-\u28ff]\s*")
# The flags-only view keeps the words apart, so "--verbose⠋ fails" cannot read as one flag.
FRAME_SPACE_RE = re.compile(r"\s*[\u2800-\u28ff]+\s*")
# Every spinner symbol anywhere in a title, ✳ and braille alike; a value must not swallow one.
FRAME_ANY_RE = re.compile(r"(?:✳️?|[\u2800-\u28ff])")
ANSI_RE = re.compile(r"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\))")
# Default prompt titles of common shells: user@host first, "host: path", or a trailing home path.
PROMPT_RE = re.compile(
    r"^\[?[\w.-]+@[\w.-]+(?:[\s:\]]|$)|^[a-z0-9.-]+:\s*(?:~|/(?!/))|(?:^|\s)~(?:/\S*)?$|^\[[^\]\s]+\] (?:\S+ )?[~/]"
)
PATH_PREFIX_RE = re.compile(
    r"^(?:file://|[A-Za-z]:[\\/]|\\\\|/|~/|\./|\.\./|\{)", re.IGNORECASE
)
DEFAULT_TITLE_KEYS = {
    re.sub(r"[-_ ]+", "-", title.casefold())
    for title in (
        *BRANDS, *BRANDS.values(), "oc", "π",
        "claude code", "codex cli", "openai codex", "cursor cli", "grok cli", "hermes agent",
    )
}
# Chat titles rarely start with these exact lowercase words; hiding one beats leaking a command.
COMMANDS = frozenset(
    "awk bash brew bun bunx cargo cd chmod chown cp curl deno docker exec fish gh git grep helm htop "
    "journalctl jq kubectl ln ls mkdir mise mosh mv nano node npm npx nvim pip pip3 pnpm psql python "
    "python3 rg rm rsync scp sed sh ssh su sudo systemctl tail tar tmux tssh uv uvx vi vim wget yarn zsh".split()
)
# A harness binary, or any other lowercase word, followed by a flag or path argument.
COMMAND_ARGUMENT_RE = re.compile(r"^[a-z][a-z0-9_.+-]*\s+(?:--?[A-Za-z]|~?/|\.{1,2}(?:/|\s|$))")


class SyncError(RuntimeError):
    """Local transport or protocol failure."""


class LineSocket:
    """Bounded NDJSON Unix-socket connection."""

    def __init__(self, path: str) -> None:
        validate_socket(path)
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.buffer = b""
        try:
            self.sock.settimeout(5)
            self.sock.connect(path)
        except OSError as exc:
            self.sock.close()
            raise SyncError(f"connect failed: {exc}") from exc

    def close(self) -> None:
        self.sock.close()

    def send(self, payload: dict[str, Any]) -> None:
        data = (json.dumps(payload, separators=(",", ":")) + "\n").encode()
        if len(data) > MAX_LINE_BYTES:
            raise SyncError("request exceeds line limit")
        try:
            self.sock.sendall(data)
        except OSError as exc:
            raise SyncError(f"send failed: {exc}") from exc

    def read(self, timeout: float, *, required: bool = False) -> dict[str, Any] | None:
        self.sock.settimeout(max(0.05, timeout))
        while b"\n" not in self.buffer:
            try:
                chunk = self.sock.recv(min(64 * 1024, MAX_LINE_BYTES))
            except socket.timeout:
                if required:
                    raise SyncError("timeout waiting for Herdr")
                return None
            except OSError as exc:
                raise SyncError(f"read failed: {exc}") from exc
            if not chunk:
                raise SyncError("Herdr socket closed")
            self.buffer += chunk
            if len(self.buffer) > MAX_LINE_BYTES:
                raise SyncError("response exceeds line limit")
        line, self.buffer = self.buffer.split(b"\n", 1)
        try:
            value = json.loads(line)
        except json.JSONDecodeError as exc:
            raise SyncError(f"invalid Herdr JSON: {exc}") from exc
        if not isinstance(value, dict):
            raise SyncError("Herdr response is not an object")
        return value


def home_dir() -> Path:
    return Path(os.path.expanduser("~"))


def validate_socket(path: str) -> None:
    try:
        details = os.lstat(path)
    except OSError as exc:
        raise SyncError(f"socket unavailable: {exc}") from exc
    if stat.S_ISLNK(details.st_mode) or not stat.S_ISSOCK(details.st_mode):
        raise SyncError("Herdr path is not a direct Unix socket")
    if details.st_mode & 0o077:
        raise SyncError("Herdr socket must not be accessible by group or others")
    if hasattr(os, "getuid") and details.st_uid != os.getuid():
        raise SyncError("Herdr socket belongs to a different user")


def rpc(path: str, method: str, params: dict[str, Any]) -> Any:
    connection = LineSocket(path)
    try:
        request_id = f"title-sync-{time.monotonic_ns()}"
        connection.send({"id": request_id, "method": method, "params": params})
        response = connection.read(5, required=True)
        assert response is not None
        if response.get("id") != request_id:
            raise SyncError("Herdr response id mismatch")
        error = response.get("error")
        if error is not None:
            raise SyncError(str(error))
        return response.get("result")
    finally:
        connection.close()


def _brand(pane: dict[str, Any]) -> str | None:
    agent = str(pane.get("agent") or "").strip().lower()
    return BRANDS.get(agent)


def _normalize(text: str) -> str:
    # Escape stripping rescans after an unterminated sequence, so bound the raw text before any regex runs.
    text = ANSI_RE.sub("", text[: 4 * MAX_SOURCE_CHARS])
    text = "".join(" " if unicodedata.category(char).startswith("C") else char for char in text)
    return " ".join(text.split())[:MAX_SOURCE_CHARS].strip()


def _names_brand(name: str, brand: str) -> bool:
    key = re.sub(r"[- ]+", "-", name.casefold())
    return BRANDS.get(key) == brand or (key, brand) in {("π", "OMP"), ("π", "Pi"), ("oc", "OpenCode")}


def _clean(text: str, brand: str | None = None) -> str:
    text = _normalize(text)
    kept = ""  # Foreign harness names are title text, as in "OMP: Codex: rate limits".
    first = True
    while True:  # Harness names can stack, as in "omp: π ⠋ Review".
        previous = text
        text = SPINNER_RE.sub("", text).strip()
        decoration = AGGRESSIVE_UNDECORATION_RE.match(text)
        symbols = re.sub(r"[\u2800-\u28ff]+\s*", "", decoration[0]) if decoration else ""
        rest = text[decoration.end() :] if decoration else text
        match = PREFIX_RE.match(rest)
        if match:
            # Past the first name only the pane's own harness is peeled; frames behind a kept name still go.
            if not (first or brand is None or _names_brand(match["name"], brand)):
                kept += symbols + re.sub(r"\s*[\u2800-\u28ff]+", "", match[0]).rstrip() + " "
                symbols = ""
            first = False
            rest = rest[match.end() :]
        elif not kept and brand is not None and _names_brand("π", brand) and PI_SYMBOL_RE.match(rest):
            first = False
            rest = PI_SYMBOL_RE.sub("", rest)
        text = (symbols + rest).strip()
        if text == previous:
            return (kept + text).strip()


def _classification_chain(text: str, undecoration: re.Pattern[str], brand: str | None,
                           frames: re.Pattern[str] = FRAME_JOIN_RE, frame_repl: str = "") -> list[str]:
    """Every form of the title while decoration and harness prefixes are peeled off."""
    titles = [text]
    while True:
        undecorated = undecoration.sub("", titles[-1])
        peeled = PREFIX_RE.sub("", undecorated).strip()
        # One layer per pass, so the flags check still sees "--help" in "omp: π ⠋ --help".
        if peeled == undecorated and brand is not None and _names_brand("π", brand):
            peeled = PI_SYMBOL_RE.sub("", peeled)
        if peeled == titles[-1]:
            return titles
        # A launch command is only recognizable while its harness name is still there.
        titles += [undecorated, frames.sub(frame_repl, undecorated), peeled]


def _classification_titles(text: str, brand: str | None = None) -> list[str]:
    """The original forms: the last one still feeds the empty and default-title checks."""
    return _classification_chain(_normalize(text), AGGRESSIVE_UNDECORATION_RE, brand)


def _flag_forms(text: str, brand: str | None = None) -> list[str]:
    """Frame-free forms of both chains: a flag view never lets a frame join two words or hide in a value."""
    forms: list[str] = []
    for chain in (
        _classification_chain(_normalize(text), AGGRESSIVE_UNDECORATION_RE, brand, FRAME_SPACE_RE, " "),
        _classification_chain(_normalize(text), DECORATION_RE, brand, FRAME_SPACE_RE, " "),
    ):
        for title in chain:
            view = " ".join(FRAME_ANY_RE.sub(" ", title).split())
            if view and view not in forms:
                forms.append(view)
    return forms


@functools.lru_cache(maxsize=512)
def _is_installed(program: str) -> bool:
    return shutil.which(program) is not None


def _is_default_title(text: str) -> bool:
    return re.sub(r"[-_ ]+", "-", text.casefold()) in DEFAULT_TITLE_KEYS


def _is_shell_title(text: str) -> bool:
    lowered = text.casefold()
    if not text or PROMPT_RE.search(text) or PATH_PREFIX_RE.match(text):
        return True
    if text.split()[0] in COMMANDS or COMMAND_ARGUMENT_RE.match(text):
        return True
    if text.split()[0] in BRANDS and re.search(r"\s--?[A-Za-z]|^\S+ (?:exec|resume|run)\b", text):
        return True  # A harness launch command such as "codex resume ID -m MODEL".
    if re.match(r"[A-Z_][A-Z0-9_]*=", text):
        return True
    if "/" in text and " " not in text and not text.isupper():
        return True
    if lowered.endswith((" sh -lc", " bash -lc", " zsh -lc")):
        return True
    return lowered in COMMANDS


def _is_installed_command(text: str) -> bool:
    """An installed program with at most one argument, such as "make test"; longer titles are usually prose."""
    program = re.fullmatch(r"([a-z][a-z0-9_.+-]*)(?: \S+)?", text)
    return bool(program and _is_installed(program[1]))


def desired_title(pane: dict[str, Any], fallback: str | None = None) -> str | None:
    brand = _brand(pane)
    if brand is None:
        return None
    raw = str(
        pane.get("terminal_title_stripped")
        or pane.get("terminal_title")
        or fallback
        or ""
    )
    # A session database holds chat titles, never shell output, so "sort imports" there is a task.
    from_database = fallback is not None and not (pane.get("terminal_title_stripped") or pane.get("terminal_title"))
    normalized = _normalize(raw)
    cleaned = _clean(normalized, brand)
    classified = _classification_titles(normalized, brand)
    if any(map(_is_shell_title, filter(None, classified))) or not classified[-1] or any(
        map(_is_default_title, (re.sub(r"^\W+", "", normalized), classified[-1], cleaned))
    ):
        return None
    # Only a bare title can be a shell's; behind a harness name, as in "π > test login", the harness wrote it.
    bare = AGGRESSIVE_UNDECORATION_RE.sub("", normalized)
    if not from_database and (_is_installed_command(bare) or LAUNCH_RE.fullmatch(bare)):
        return None  # Such as "make test" or "Hermes --resume".
    if not from_database and any(
        FLAGS_ONLY_RE.fullmatch(title) for title in classified + _flag_forms(normalized, brand)
    ):
        return None  # Flags left over from a launch command, such as "omp: π ✳ --help".
    available = MAX_TITLE_CHARS - len(brand) - 2
    cleaned = cleaned[:available].rstrip()
    return f"{brand}: {cleaned}" if cleaned else None


def _database_title(path: Path, query: str, values: tuple[str, ...]) -> str | None:
    try:
        details = path.lstat()
        if stat.S_ISLNK(details.st_mode) or not stat.S_ISREG(details.st_mode):
            return None
        if hasattr(os, "getuid") and details.st_uid != os.getuid():
            return None
        uri = f"file:{quote(str(path))}?mode=ro"
        connection = sqlite3.connect(uri, uri=True, timeout=1)
        try:
            connection.execute("pragma query_only=on")
            row = connection.execute(query, values).fetchone()
        finally:
            connection.close()
    except (OSError, sqlite3.Error):
        return None
    if row is None or not isinstance(row[0], str):
        return None
    title = _clean(row[0])
    return title or None


def _session_database(brand: str | None) -> Path | None:
    if brand == "Hermes":
        return home_dir() / ".hermes" / "state.db"
    if brand == "Devin":
        data_home = os.environ.get("XDG_DATA_HOME")
        base = Path(data_home) if data_home else home_dir() / ".local" / "share"
        return base / "devin" / "cli" / "sessions.db"
    return None


def fallback_title(_path: str, pane: dict[str, Any]) -> str | None:
    database = _session_database(_brand(pane))
    session = pane.get("agent_session")
    if database is None or not isinstance(session, dict) or session.get("kind") != "id":
        return None
    value = session.get("value")
    if not isinstance(value, str) or not value:
        return None
    return _database_title(
        database, "select title from sessions where id = ? limit 1", (value,)
    )


def sync_pane(
    path: str,
    pane: dict[str, Any],
    managed: dict[str, str],
    *,
    refresh: bool = False,
) -> None:
    pane_id = str(pane.get("pane_id") or "")
    if not pane_id:
        return
    title = desired_title(pane)
    if title is None:
        title = desired_title(
            {**pane, "terminal_title_stripped": "", "terminal_title": ""},
            fallback_title(path, pane),
        )
    if title is not None:
        if managed.get(pane_id) == title and not refresh:
            return
        rpc(
            path,
            "pane.report_metadata",
            {
                "pane_id": pane_id,
                "source": SOURCE,
                "title": title,
                "tokens": {OWNER_TOKEN: SOURCE},
                "ttl_ms": TTL_MS,
            },
        )
        managed[pane_id] = title
    elif pane_id in managed:
        rpc(
            path,
            "pane.report_metadata",
            {"pane_id": pane_id, "source": SOURCE, "clear_title": True, "tokens": {OWNER_TOKEN: None}},
        )
        managed.pop(pane_id, None)


def list_panes(path: str) -> list[dict[str, Any]]:
    result = rpc(path, "pane.list", {})
    panes = result.get("panes") if isinstance(result, dict) else None
    if not isinstance(panes, list):
        raise SyncError("pane.list returned no pane list")
    return panes


def reconcile(path: str, managed: dict[str, str]) -> None:
    _is_installed.cache_clear()  # A program installed since the last refresh counts from now on.
    panes = list_panes(path)
    seen: set[str] = set()
    for pane in panes:
        if not isinstance(pane, dict):
            continue
        pane_id = str(pane.get("pane_id") or "")
        if pane_id:
            seen.add(pane_id)
        tokens = pane.get("tokens")
        if pane_id and isinstance(tokens, dict) and tokens.get(OWNER_TOKEN) == SOURCE:
            managed.setdefault(pane_id, "")
        sync_pane(path, pane, managed, refresh=True)
    for pane_id in set(managed) - seen:
        managed.pop(pane_id, None)


def pane_from_event(event: dict[str, Any]) -> dict[str, Any] | None:
    if event.get("event") != "pane_updated":  # Subscribed as "pane.updated".
        return None
    data = event.get("data")
    if not isinstance(data, dict):
        return None
    pane = data.get("pane")
    return pane if isinstance(pane, dict) else None


def subscribe(path: str) -> LineSocket:
    connection = LineSocket(path)
    request_id = f"title-subscribe-{time.monotonic_ns()}"
    try:
        connection.send(
            {
                "id": request_id,
                "method": "events.subscribe",
                "params": {"subscriptions": [{"type": "pane.updated"}]},
            }
        )
        response = connection.read(5, required=True)
        assert response is not None
        if response.get("id") != request_id or response.get("error") is not None:
            raise SyncError("Herdr rejected the pane update subscription")
    except (OSError, SyncError):
        connection.close()
        raise
    return connection


def get_plugin_root(path: str) -> Path | None:
    result = rpc(path, "plugin.list", {})
    plugins = result.get("plugins") if isinstance(result, dict) else None
    if not isinstance(plugins, list):
        raise SyncError("plugin.list returned no plugin list")
    for plugin in plugins:
        if isinstance(plugin, dict) and plugin.get("plugin_id") == PLUGIN_ID:
            if plugin.get("enabled") is False:
                return None
            root = plugin.get("plugin_root")
            if plugin.get("enabled") is not True or not isinstance(root, str) or not os.path.isabs(root):
                raise SyncError("plugin.list returned an invalid plugin entry")
            return Path(root)
    return None


def clear_titles(path: str, managed: dict[str, str]) -> None:
    # Recover ownership after exec or a crash without clearing other sources.
    try:
        for pane in list_panes(path):
            if not isinstance(pane, dict):
                continue
            tokens = pane.get("tokens")
            if isinstance(tokens, dict) and tokens.get(OWNER_TOKEN) == SOURCE and pane.get("pane_id"):
                managed.setdefault(pane["pane_id"], "")
    except (OSError, SyncError):
        pass  # Known titles can still be cleared; TTL covers an unavailable server.
    for pane_id in managed:
        try:
            rpc(
                path,
                "pane.report_metadata",
                {"pane_id": pane_id, "source": SOURCE, "clear_title": True, "tokens": {OWNER_TOKEN: None}},
            )
        except (OSError, SyncError):
            continue


def run(path: str, stopped: Path, script: Path, lock_fd: int) -> None:
    terminating = False

    def terminate(_signum: int, _frame: Any) -> None:
        nonlocal terminating
        terminating = True

    signal.signal(signal.SIGTERM, terminate)
    signal.signal(signal.SIGINT, terminate)

    def should_stop() -> bool:
        return terminating or stopped.exists()

    # A start during cleanup removes the marker: serve again instead of exiting.
    while serve(path, script, lock_fd, should_stop) and not should_stop():
        pass


def serve(path: str, script: Path, lock_fd: int, should_stop: Callable[[], bool]) -> bool:
    """Mirror titles until told to stop. Return False when the server or plugin is gone."""
    managed: dict[str, str] = {}
    stream: LineSocket | None = None
    last_error = ""
    failing_since: float | None = None
    try:
        next_refresh = 0.0
        while not should_stop():
            try:
                if time.monotonic() >= next_refresh:
                    root = get_plugin_root(path)
                    if root is None:
                        return False
                    if should_stop():
                        break
                    new_script = (root / "title-sync.py").resolve()
                    if new_script != script:
                        if stream is not None:
                            stream.close()
                            stream = None
                        # Keep the singleton held across exec, including the new script's startup.
                        os.set_inheritable(lock_fd, True)
                        try:
                            os.execve(sys.executable, [sys.executable, "-B", str(new_script), "_worker", str(lock_fd)],
                                      {**os.environ, "HERDR_PLUGIN_ROOT": str(root)})
                        finally:
                            os.set_inheritable(lock_fd, False)
                    if stream is None:
                        stream = subscribe(path)
                    reconcile(path, managed)
                    next_refresh = time.monotonic() + REFRESH_SECONDS
                    last_error = ""
                    failing_since = None
                event = stream.read(min(0.25, next_refresh - time.monotonic()))
                if event is not None and not should_stop():
                    pane = pane_from_event(event)
                    if pane is not None:
                        sync_pane(path, pane, managed)
            except (OSError, SyncError) as exc:
                if stream is not None:
                    stream.close()
                    stream = None
                message = str(exc)
                if message != last_error:
                    print(f"herdr-title-sync: {message}", file=sys.stderr, flush=True)
                    last_error = message
                failing_since = failing_since or time.monotonic()
                if not os.path.lexists(path) or time.monotonic() - failing_since > GIVE_UP_SECONDS:
                    return False  # The server is gone; its next startup launches a new worker.
                for _ in range(8):
                    if should_stop():
                        break
                    time.sleep(0.25)
                next_refresh = 0.0
        return True
    finally:
        if stream is not None:
            stream.close()
        clear_titles(path, managed)


def session_state_dir(socket_path: str) -> Path:
    """Private state for one Herdr session; Herdr shares the plugin directory."""
    base = Path(os.environ.get("HERDR_PLUGIN_STATE_DIR", ""))
    if not base.is_absolute():
        raise SyncError("HERDR_PLUGIN_STATE_DIR must be an absolute path")
    if not os.path.isabs(socket_path):
        raise SyncError("HERDR_SOCKET_PATH must be an absolute path")
    state = base / hashlib.sha256(os.fsencode(socket_path)).hexdigest()[:16]
    for directory in (base, state):
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
            raise SyncError("Herdr plugin state must be a user-owned directory")
        directory.chmod(0o700)
    return state


def take_lock(lock_fd: int, wait: float, mode: int = fcntl.LOCK_EX) -> bool:
    """Try the worker lock; a start waits briefly for a worker that is exiting."""
    deadline = time.monotonic() + wait
    while True:
        try:
            fcntl.flock(lock_fd, mode | fcntl.LOCK_NB)
            return True
        except BlockingIOError:
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.02)


def open_state_file(path: Path, flags: int) -> int:
    return os.open(path, flags | os.O_CREAT | os.O_NOFOLLOW, 0o600)


def main() -> int:
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if action not in {"start", "watchdog", "stop", "status", "_worker"}:
        print("usage: title-sync.py {start|stop|status}", file=sys.stderr)
        return 2
    try:
        path = os.environ.get("HERDR_SOCKET_PATH", "")
        state = session_state_dir(path)
        stopped = state / "stopped"
        pid = state / "worker.pid"
        if action == "stop":
            os.close(open_state_file(stopped, os.O_WRONLY))
            return 0
        if action == "_worker":
            lock_fd = int(sys.argv[2])
            os.set_inheritable(lock_fd, False)
            try:
                with os.fdopen(open_state_file(pid, os.O_WRONLY | os.O_TRUNC), "w") as file:
                    file.write(f"{os.getpid()}\n")
                run(path, stopped, Path(sys.argv[0]).resolve(), lock_fd)
            finally:
                pid.unlink(missing_ok=True)
                os.close(lock_fd)
            return 0

        if action == "start":
            stopped.unlink(missing_ok=True)
        if action == "watchdog" and stopped.exists():
            return 0
        lock_fd = open_state_file(state / "worker.lock", os.O_RDWR)
        try:
            if action == "status":
                # Shared, so simultaneous checks do not mistake each other for the worker.
                print("stopped" if take_lock(lock_fd, 0, fcntl.LOCK_SH) else "running")
                return 0
            if not take_lock(lock_fd, wait=0.5 if action == "start" else 0.1):
                return 0
            if not stopped.exists():
                validate_socket(path)
                script = Path(sys.argv[0]).resolve()
                with os.fdopen(open_state_file(state / "worker.log", os.O_WRONLY | os.O_APPEND), "ab") as log:
                    subprocess.Popen(
                        [sys.executable, "-B", str(script), "_worker", str(lock_fd)],
                        cwd=state, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                        start_new_session=True, close_fds=True, pass_fds=(lock_fd,),
                    )
        finally:
            os.close(lock_fd)
        return 0
    except (OSError, SyncError) as exc:
        print(f"herdr-title-sync: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
