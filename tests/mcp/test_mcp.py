"""Tests for the MCP subsystem — client, registry, tool wrapping.

We don't spawn real MCP servers. Instead, ``MCPClient`` is exercised
against a fake subprocess that speaks JSON-RPC via a pair of
``io.StringIO``-backed streams. That covers:

- Handshake (initialize → initialized → tools/list)
- tools/call with results + errors
- JSON-RPC error propagation
- Env-var ``env:VAR_NAME`` expansion
- Registry: config → spawned clients → wrapped Tool subclasses
  appearing in the shared registry with ``<server>:<tool>`` names
"""

from __future__ import annotations

import io
import json
import os
import queue
import signal
import sys
import threading
import time
import types
from pathlib import Path
from typing import Any

import pytest

from alpi.mcp import client as mcp_client
from alpi.mcp import registry as mcp_registry
from alpi.tools import _TOOLS


# --------------------------------------------------------------------
# Fake subprocess — just enough to pretend we're a well-behaved MCP
# --------------------------------------------------------------------


class _FakeServer:
    """Scripted MCP server. Responds to each request by looking up the
    method in ``self.handlers`` and returning its output as JSON on
    stdout."""

    def __init__(self) -> None:
        self.handlers: dict[str, Any] = {}
        # Pipes: we write responses to _stdout_buf, client reads them.
        # Client writes requests to _stdin_buf, our "server loop" reads.
        self._requests: list[dict] = []
        self._stdout_lines: list[str] = []
        self._lock = threading.Lock()
        self.mute = False
        self.flood: dict[str, int] = {}

    def handle(self, method: str, result: Any) -> None:
        self.handlers[method] = result

    def on_request(self, req: dict) -> dict | None:
        self._requests.append(req)
        if self.mute:
            return None   # takes the request, answers nothing, keeps stdout open
        method = req.get("method", "")
        if "id" not in req:
            # Notification — no response.
            return None
        handler = self.handlers.get(method)
        if handler is None:
            return {
                "jsonrpc": "2.0", "id": req["id"],
                "error": {"code": -32601, "message": f"method {method!r} not found"},
            }
        if callable(handler):
            result = handler(req.get("params") or {})
        else:
            result = handler
        if isinstance(result, dict) and result.get("__error__"):
            return {
                "jsonrpc": "2.0", "id": req["id"],
                "error": {"code": -1, "message": result.get("message", "boom")},
            }
        return {
            "jsonrpc": "2.0", "id": req["id"], "result": result,
        }


class _FakePopen:
    """Stand-in for subprocess.Popen: stdin/stdout are in-memory
    line-oriented streams; each write from the client gets picked up
    by the fake server, which writes the response to the stdout
    buffer synchronously."""

    def __init__(self, server: _FakeServer) -> None:
        self._server = server
        self._stdin = _BufferedStdin(server, self._on_request)
        self._stdout = _BufferedStdout()
        self._stderr = io.StringIO()
        self.returncode: int | None = None
        self.pid = 99999

    @property
    def stdin(self):
        return self._stdin

    @property
    def stdout(self):
        return self._stdout

    @property
    def stderr(self):
        return self._stderr

    def _on_request(self, req: dict) -> None:
        resp = self._server.on_request(req)
        if resp is not None:
            self._stdout.push(json.dumps(resp) + "\n")
        for n in range(self._server.flood.pop(req.get("method", ""), 0)):
            self._stdout.push(json.dumps({
                "jsonrpc": "2.0", "method": "notifications/progress", "params": {"n": n},
            }) + "\n")

    def poll(self):
        return self.returncode

    def terminate(self):
        self.returncode = 0

    def kill(self):
        self.returncode = -9

    def wait(self, timeout=None):
        return self.returncode or 0


# Every fake pipe ever opened, so no test can leak a descriptor into the ones that count them.
_OPEN_PIPES: list["_BufferedStdin"] = []


@pytest.fixture(autouse=True)
def _close_fake_pipes():
    yield
    while _OPEN_PIPES:
        _OPEN_PIPES.pop().dispose()


class _BufferedStdin:
    """A real pipe: the client writes to the fd under its own deadline, as it does in production."""

    def __init__(self, server: _FakeServer, on_request) -> None:
        self._server = server
        self._on_request = on_request
        self._read_fd, self._write_fd = os.pipe()
        self.closed = False
        self.deaf = False
        _OPEN_PIPES.append(self)
        threading.Thread(target=self._pump, daemon=True).start()

    def fileno(self) -> int:
        return self._write_fd

    def _pump(self) -> None:
        buf = b""
        while True:
            if self.deaf:                       # stops reading, exactly like a wedged server
                time.sleep(0.02)
                continue
            try:
                chunk = os.read(self._read_fd, 65536)
            except OSError:
                return
            if self.closed and not chunk:
                return
            if not chunk:
                return
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                if not line.strip():
                    continue
                try:
                    req = json.loads(line)
                except json.JSONDecodeError:
                    continue
                self._on_request(req)

    def write(self, data: str) -> int:
        return os.write(self._write_fd, data.encode())

    def flush(self):
        pass

    def close(self):
        self.closed = True
        self._shut("_write_fd")

    def dispose(self) -> None:
        self.deaf = False
        self.close()
        self._shut("_read_fd")

    def _shut(self, attr: str) -> None:
        # Invalidate before closing: a second close would land on whatever reused the number.
        fd = getattr(self, attr)
        if fd < 0:
            return
        setattr(self, attr, -1)
        try:
            os.close(fd)
        except OSError:
            pass


class _BufferedStdout:
    # A pipe, not a buffer: the client reads stdout on its own thread, so a readline() that
    # returned "" while the queue is empty would read as EOF and fail every handshake.

    def __init__(self) -> None:
        self._queue: queue.Queue[str | None] = queue.Queue()

    def push(self, s: str) -> None:
        self._queue.put(s)

    def close(self) -> None:
        self._queue.put(None)

    def pending(self) -> int:
        return self._queue.qsize()

    def readline(self) -> str:
        line = self._queue.get()
        if line is None:
            self._queue.put(None)
            return ""
        return line


@pytest.fixture
def server_and_patch(monkeypatch):
    server = _FakeServer()
    server.handle("initialize", {"protocolVersion": "2024-11-05"})
    server.spawn_kwargs = {}
    server.killpg_calls = []

    def factory(args, **kwargs):
        server.spawn_kwargs = kwargs
        server.popen = _FakePopen(server)
        return server.popen

    def fake_killpg(pgid, sig):
        server.killpg_calls.append((pgid, sig))
        # The group dying closes the pipe; without it the reader thread outlives the test.
        server.popen.stdout.close()

    monkeypatch.setattr(mcp_client.subprocess, "Popen", factory)
    monkeypatch.setattr(mcp_client.os, "killpg", fake_killpg)
    return server


# --------------------------------------------------------------------
# Client: handshake + tools/list + tools/call
# --------------------------------------------------------------------


def test_start_performs_handshake_and_lists_tools(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {
        "tools": [
            {"name": "create_issue", "description": "Create a GitHub issue",
             "inputSchema": {"type": "object", "properties": {"title": {"type": "string"}}}},
            {"name": "list_prs", "description": "List open PRs"},
        ],
    })
    c = mcp_client.MCPClient("github", "echo")
    c.start()
    try:
        assert c.is_running()
        tools = c.list_tools()
        assert [t.name for t in tools] == ["create_issue", "list_prs"]
        assert tools[0].description == "Create a GitHub issue"
        assert tools[0].input_schema["properties"]["title"]["type"] == "string"
    finally:
        c.stop()


def test_call_tool_returns_content(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": [{"name": "ping", "description": ""}]})
    server.handle("tools/call", {
        "content": [{"type": "text", "text": "pong"}],
        "isError": False,
    })
    c = mcp_client.MCPClient("x", "echo")
    c.start()
    try:
        result = c.call_tool("ping", {})
        assert result["content"][0]["text"] == "pong"
        assert result.get("isError") is False
    finally:
        c.stop()


def test_rpc_error_raises_mcp_error(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": []})
    server.handle("tools/call", {"__error__": True, "message": "bad args"})
    c = mcp_client.MCPClient("x", "echo")
    c.start()
    try:
        with pytest.raises(mcp_client.MCPError, match="bad args"):
            c.call_tool("ping", {})
    finally:
        c.stop()


def test_missing_command_raises_clean_error(monkeypatch) -> None:
    def failing(*a, **kw):
        raise FileNotFoundError(2, "no such file")

    monkeypatch.setattr(mcp_client.subprocess, "Popen", failing)
    c = mcp_client.MCPClient("nope", "doesntexist")
    with pytest.raises(mcp_client.MCPError, match="command not found"):
        c.start()


def test_start_spawns_in_new_session(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": []})
    c = mcp_client.MCPClient("github", "echo")
    c.start()
    try:
        assert server.spawn_kwargs.get("start_new_session") is True
    finally:
        c.stop()


def test_stop_skips_signals_when_process_already_reaped(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": []})
    c = mcp_client.MCPClient("github", "echo")
    c.start()
    c._proc.returncode = 0
    c.stop()
    assert server.killpg_calls == []
    assert not c.is_running()


def test_stop_closes_stdin_and_sends_no_signal_when_wrapper_exits(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": []})
    c = mcp_client.MCPClient("github", "echo")
    c.start()
    stdin = c._proc.stdin
    started = time.monotonic()
    c.stop()
    assert time.monotonic() - started < 1.0
    assert stdin.closed
    assert server.killpg_calls == []
    assert not c.is_running()


def test_stop_escalates_to_sigterm_then_sigkill_when_eof_is_ignored(server_and_patch, monkeypatch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": []})
    monkeypatch.setattr(mcp_client, "_STOP_GRACE_SECONDS", 0.05)
    monkeypatch.setattr(mcp_client, "_STOP_TERM_GRACE_SECONDS", 0.05)
    c = mcp_client.MCPClient("github", "echo")
    c.start()
    proc = c._proc

    def stubborn_wait(timeout=None):
        if (proc.pid, signal.SIGKILL) not in server.killpg_calls:
            raise mcp_client.subprocess.TimeoutExpired(cmd="wrapper", timeout=timeout)
        return -9

    proc.wait = stubborn_wait
    c.stop()
    assert server.killpg_calls == [(proc.pid, signal.SIGTERM), (proc.pid, signal.SIGKILL)]
    assert not c.is_running()


def test_stop_gives_sigterm_grace_before_sigkill_when_wrapper_dies_first(server_and_patch, monkeypatch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": []})
    monkeypatch.setattr(mcp_client, "_STOP_GRACE_SECONDS", 0.05)
    monkeypatch.setattr(mcp_client, "_STOP_TERM_GRACE_SECONDS", 0.2)
    c = mcp_client.MCPClient("github", "echo")
    c.start()
    proc = c._proc
    stamps: dict[int, float] = {}

    def killpg(pgid, sig):
        stamps[sig] = time.monotonic()
        server.killpg_calls.append((pgid, sig))

    monkeypatch.setattr(mcp_client.os, "killpg", killpg)

    def wrapper_dies_on_sigterm(timeout=None):
        if signal.SIGTERM not in stamps:
            raise mcp_client.subprocess.TimeoutExpired(cmd="wrapper", timeout=timeout)
        return 0

    proc.wait = wrapper_dies_on_sigterm
    c.stop()
    assert server.killpg_calls == [(proc.pid, signal.SIGTERM), (proc.pid, signal.SIGKILL)]
    assert stamps[signal.SIGKILL] - stamps[signal.SIGTERM] >= 0.2 * 0.9



def test_call_tool_gives_up_on_a_server_that_goes_silent(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": [{"name": "ping", "description": ""}]})
    c = mcp_client.MCPClient("mute", "echo")
    c.start(timeout=5)
    server.mute = True

    started = time.monotonic()
    with pytest.raises(mcp_client.MCPError) as excinfo:
        c.call_tool("ping", {}, timeout=0.3)
    elapsed = time.monotonic() - started

    assert 0.3 <= elapsed < 3.0, f"the deadline did not bound the wait ({elapsed:.2f}s)"
    message = str(excinfo.value)
    assert "mute" in message and "timeout" in message
    assert not c.is_running()
    assert server.popen.stdin.closed, "the silent server was left running"


def test_a_silent_server_is_not_reused_for_the_next_call(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": [{"name": "ping", "description": ""}]})
    c = mcp_client.MCPClient("mute", "echo")
    c.start(timeout=5)
    server.mute = True
    with pytest.raises(mcp_client.MCPError):
        c.call_tool("ping", {}, timeout=0.3)

    started = time.monotonic()
    with pytest.raises(mcp_client.MCPError, match="not running"):
        c.call_tool("ping", {}, timeout=30)
    assert time.monotonic() - started < 1.0


def test_a_flood_of_notifications_at_rest_stays_bounded(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": [{"name": "ping", "description": ""}]})
    server.handle("tools/call", {"content": [{"type": "text", "text": "pong"}]})
    c = mcp_client.MCPClient("chatty", "echo")
    c.start(timeout=5)

    flood = mcp_client._STDOUT_BUFFER_LINES * 3
    for n in range(flood):
        server.popen.stdout.push(json.dumps({
            "jsonrpc": "2.0", "method": "notifications/progress", "params": {"n": n},
        }) + "\n")

    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and server.popen.stdout.pending():
        time.sleep(0.01)
    # An empty pipe proves the reader never blocked for room; a bounded buffer proves it dropped.
    assert server.popen.stdout.pending() == 0
    assert c._lines.pending() <= mcp_client._STDOUT_BUFFER_LINES
    assert c._lines.dropped >= flood - mcp_client._STDOUT_BUFFER_LINES

    result = c.call_tool("ping", {}, timeout=5)
    assert result["content"][0]["text"] == "pong"
    c.stop()


def test_the_buffer_never_evicts_the_reply_it_was_told_to_expect() -> None:
    buf = mcp_client._LineBuffer(maxlen=8)
    buf.expect(7)
    buf.put(json.dumps({"jsonrpc": "2.0", "id": 7, "result": {"ok": True}}) + "\n")
    for n in range(100):
        buf.put(json.dumps({"jsonrpc": "2.0", "method": "notifications/progress",
                            "params": {"n": n}}) + "\n")

    drained = []
    while True:
        try:
            drained.append(json.loads(buf.get(timeout=0)))
        except queue.Empty:
            break
    assert any(m.get("id") == 7 for m in drained), "the reply was evicted by the notifications"
    assert len(drained) <= 8 + 1, "the reply must not cost the ring its bound"


def test_a_reply_survives_a_flood_that_arrives_behind_it(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": []})
    c = mcp_client.MCPClient("chatty", "echo")
    c.start(timeout=5)

    # The dangerous order: the tool ran, the reply is on the wire, the server keeps talking.
    c._lines.expect(99)
    pipe = server.popen.stdout
    pipe.push(json.dumps({"jsonrpc": "2.0", "id": 99, "result": {"ok": True}}) + "\n")
    for n in range(mcp_client._STDOUT_BUFFER_LINES * 2):
        pipe.push(json.dumps({"jsonrpc": "2.0", "method": "notifications/progress",
                              "params": {"n": n}}) + "\n")
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and pipe.pending():
        time.sleep(0.01)
    assert pipe.pending() == 0

    assert c._wait_for(99, timeout=1) == {"ok": True}
    c.stop()


def test_a_server_repeating_an_answered_id_cannot_grow_the_reply_buffer() -> None:
    buf = mcp_client._LineBuffer(maxlen=8)
    buf.expect(7)
    for n in range(500):
        buf.put(json.dumps({"jsonrpc": "2.0", "id": 7, "result": {"n": n}}) + "\n")

    assert buf.pending() <= mcp_client._REPLY_BUFFER_LINES
    assert json.loads(buf.get(timeout=0))["result"]["n"] == 0, "the first reply is the real one"


def test_a_malformed_id_cannot_classify_and_cannot_raise() -> None:
    buf = mcp_client._LineBuffer(maxlen=8)
    buf.expect(42)
    for bad in ('{"jsonrpc": "2.0", "id": [], "result": {}}',
                '{"jsonrpc": "2.0", "id": {}, "result": {}}',
                '{"jsonrpc": "2.0", "id": null, "result": {}}',
                '["id"]',
                '{"id"'):
        buf.put(bad + "\n")
    assert buf.pending() == 5


def test_a_malformed_id_does_not_cost_the_reply_behind_it(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": []})
    c = mcp_client.MCPClient("rude", "echo")
    c.start(timeout=5)

    c._lines.expect(42)
    pipe = server.popen.stdout
    # A raise here kills the reader thread, and every line behind it is lost in silence.
    pipe.push('{"jsonrpc": "2.0", "id": [], "result": {}}\n')
    pipe.push('{"jsonrpc": "2.0", "id": {}, "result": {}}\n')
    pipe.push(json.dumps({"jsonrpc": "2.0", "id": 42, "result": {"ok": True}}) + "\n")

    assert c._wait_for(42, timeout=2) == {"ok": True}
    c.stop()


def test_call_tool_registers_its_id_before_sending(server_and_patch, monkeypatch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": [{"name": "ping", "description": ""}]})
    server.handle("tools/call", {"content": [{"type": "text", "text": "pong"}]})
    server.flood["tools/call"] = mcp_client._STDOUT_BUFFER_LINES * 2
    c = mcp_client.MCPClient("chatty", "echo")
    c.start(timeout=5)

    original = mcp_client.MCPClient._wait_for

    def late_wait(self, rid, timeout, deadline=None):
        # Read only once the whole flood has landed — the scheduling that loses the reply.
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and server.popen.stdout.pending():
            time.sleep(0.01)
        return original(self, rid, timeout)

    monkeypatch.setattr(mcp_client.MCPClient, "_wait_for", late_wait)
    assert c.call_tool("ping", {}, timeout=5)["content"][0]["text"] == "pong"
    c.stop()


def test_an_id_stops_being_protected_once_its_call_is_over(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": [{"name": "ping", "description": ""}]})
    server.handle("tools/call", {"content": []})
    c = mcp_client.MCPClient("chatty", "echo")
    c.start(timeout=5)
    for _ in range(5):
        c.call_tool("ping", {}, timeout=5)

    # Left registered, the set grows for the life of the daemon and stale replies stay protected.
    assert c._lines._expected == set()
    c.stop()


def test_a_call_whose_server_was_stopped_mid_flight_fails_as_an_mcp_error(
    server_and_patch, monkeypatch,
) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": [{"name": "ping", "description": ""}]})
    c = mcp_client.MCPClient("shared", "echo")
    c.start(timeout=5)
    # Two turns share one client: this one's check passes, the other's timeout stops it.
    monkeypatch.setattr(c, "is_running", lambda: True)
    c.stop()

    with pytest.raises(mcp_client.MCPError) as excinfo:
        c.call_tool("ping", {}, timeout=5)
    assert "shared" in str(excinfo.value) and "not running" in str(excinfo.value)


def test_eof_reaches_every_waiter_not_only_the_first(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": []})
    c = mcp_client.MCPClient("gone", "echo")
    c.start(timeout=5)
    server.popen.stdout.close()

    started = time.monotonic()
    for rid in (900, 901):
        with pytest.raises(mcp_client.MCPError, match="closed stdout"):
            c._wait_for(rid, timeout=30)
    assert time.monotonic() - started < 3.0, "a later waiter sat out its whole timeout"


def test_restart_does_not_inherit_the_previous_pipes_eof(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": [{"name": "ping", "description": ""}]})
    c = mcp_client.MCPClient("flaky", "echo")
    c.start(timeout=5)
    server.popen.stdout.close()
    with pytest.raises(mcp_client.MCPError, match="closed stdout"):
        c.call_tool("ping", {}, timeout=5)

    c.stop()
    c.start(timeout=5)
    assert [t.name for t in c.list_tools()] == ["ping"]
    c.stop()


_WRAPPER = """
import subprocess, sys
leaf = subprocess.Popen([sys.executable, "-c", sys.argv[1], *sys.argv[2:]])
sys.exit(leaf.wait())
"""

_LEAF_RPC = """
import json, os, signal, sys, time
def serve():
    for line in sys.stdin:
        try:
            req = json.loads(line)
        except ValueError:
            continue
        if "id" not in req:
            continue
        method = req.get("method")
        if method == "initialize":
            result = {"protocolVersion": "2024-11-05", "capabilities": {},
                      "serverInfo": {"name": "leaf", "version": "0"}}
        elif method == "tools/list":
            result = {"tools": []}
        else:
            result = {}
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": req["id"], "result": result}) + "\\n")
        sys.stdout.flush()
"""

_SLOW_GRACEFUL_LEAF = _LEAF_RPC + """
open(sys.argv[1], "w").write(str(os.getpid()))
serve()
time.sleep(0.5)
open(sys.argv[2], "w").write("done")
"""

_STUBBORN_LEAF = _LEAF_RPC + """
signal.signal(signal.SIGTERM, signal.SIG_IGN)
open(sys.argv[1], "w").write(str(os.getpid()))
serve()
time.sleep(300)
"""


def _stop_leaf(leaf: str, tmp_path, monkeypatch, *, grace: float, term_grace: float) -> Path:
    monkeypatch.setattr(mcp_client, "_STOP_GRACE_SECONDS", grace)
    monkeypatch.setattr(mcp_client, "_STOP_TERM_GRACE_SECONDS", term_grace)
    pidfile = tmp_path / "leaf.pid"
    marker = tmp_path / "cleanup.done"
    c = mcp_client.MCPClient(
        "wrapper", sys.executable, ["-c", _WRAPPER, leaf, str(pidfile), str(marker)],
    )
    c.start(timeout=10)
    leaf_pid = int(pidfile.read_text())
    try:
        os.kill(leaf_pid, 0)
        c.stop()
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            try:
                os.kill(leaf_pid, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            pytest.fail(f"leaf {leaf_pid} survived stop()")
    finally:
        c.stop()
        try:
            os.kill(leaf_pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    return marker


_DEAF_LEAF = """
import json, os, sys, time
open(sys.argv[1], "w").write(str(os.getpid()))
for _ in range(3):
    req = json.loads(sys.stdin.readline())
    if "id" not in req:
        continue
    result = {"protocolVersion": "2024-11-05"} if req["method"] == "initialize" else {"tools": []}
    sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": req["id"], "result": result}) + "\\n")
    sys.stdout.flush()
time.sleep(300)
"""


@pytest.mark.integration
def test_a_server_that_stops_reading_cannot_wedge_the_send(tmp_path, monkeypatch) -> None:
    """The handshake completes, then the server never reads again and its input pipe fills."""
    monkeypatch.setattr(mcp_client, "_STOP_GRACE_SECONDS", 0.3)
    monkeypatch.setattr(mcp_client, "_STOP_TERM_GRACE_SECONDS", 0.3)
    pidfile = tmp_path / "leaf.pid"
    c = mcp_client.MCPClient(
        "deaf", sys.executable, ["-c", _WRAPPER, _DEAF_LEAF, str(pidfile)],
    )
    c.start(timeout=10)
    leaf_pid = int(pidfile.read_text())

    started = time.monotonic()
    with pytest.raises(mcp_client.MCPError) as excinfo:
        # Larger than any pipe buffer, so the write cannot complete in one go.
        c.call_tool("ping", {"blob": "x" * 4_000_000}, timeout=1.0)
    elapsed = time.monotonic() - started

    assert 1.0 <= elapsed < 15.0, f"the send was not bounded by the deadline ({elapsed:.2f}s)"
    message = str(excinfo.value)
    assert "deaf" in message and "stopped reading" in message
    assert not c.is_running(), "the wedged server was left running"

    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        try:
            os.kill(leaf_pid, 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    else:
        os.kill(leaf_pid, signal.SIGKILL)
        pytest.fail(f"leaf {leaf_pid} survived the send timeout")


def test_a_send_that_times_out_is_never_retried(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": [{"name": "ping", "description": ""}]})
    c = mcp_client.MCPClient("deaf", "echo")
    c.start(timeout=5)
    server.popen.stdin.deaf = True   # accepts no more input from here on

    with pytest.raises(mcp_client.MCPError, match="stopped reading"):
        c.call_tool("ping", {"blob": "x" * 4_000_000}, timeout=0.5)

    before = len(server._requests)
    with pytest.raises(mcp_client.MCPError, match="not running"):
        c.call_tool("ping", {}, timeout=5)
    # A partially delivered call may already have run: it is never sent again.
    assert len(server._requests) == before


def test_stop_does_not_block_closing_a_stdin_nobody_is_reading(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": []})
    c = mcp_client.MCPClient("deaf", "echo")
    c.start(timeout=5)
    server.popen.stdin.deaf = True

    started = time.monotonic()
    c.stop()
    assert time.monotonic() - started < 5.0, "stop() blocked flushing into a full pipe"
    assert server.popen.stdin.closed


def test_a_second_caller_waits_instead_of_interleaving_its_write(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": [{"name": "ping", "description": ""}]})
    server.handle("tools/call", {"content": [{"type": "text", "text": "pong"}]})
    c = mcp_client.MCPClient("busy", "echo")
    c.start(timeout=5)

    results: list[str] = []
    errors: list[str] = []

    def call(n: int) -> None:
        try:
            out = c.call_tool("ping", {"n": n, "pad": "y" * 200_000}, timeout=20)
            results.append(out["content"][0]["text"])
        except Exception as e:  # noqa: BLE001
            errors.append(str(e))

    threads = [threading.Thread(target=call, args=(n,)) for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    assert errors == []
    assert results == ["pong"] * 4
    ids = [r.get("id") for r in server._requests if "id" in r]
    assert len(ids) == len(set(ids)), "two calls shared an id"
    c.stop()


_SILENT_LEAF = """
import os, sys, time
open(sys.argv[1], "w").write(str(os.getpid()))
sys.stdin.readline()
time.sleep(300)
"""


@pytest.mark.integration
def test_start_gives_up_on_a_real_server_that_never_answers(tmp_path, monkeypatch) -> None:
    """The v0.14.50 shape: stdin is read, nothing is written, stdout stays open."""
    monkeypatch.setattr(mcp_client, "_STOP_GRACE_SECONDS", 0.3)
    monkeypatch.setattr(mcp_client, "_STOP_TERM_GRACE_SECONDS", 0.3)
    pidfile = tmp_path / "leaf.pid"
    c = mcp_client.MCPClient(
        "mute", sys.executable, ["-c", _WRAPPER, _SILENT_LEAF, str(pidfile)],
    )
    started = time.monotonic()
    with pytest.raises(mcp_client.MCPError) as excinfo:
        c.start(timeout=1.0)
    elapsed = time.monotonic() - started

    assert 1.0 <= elapsed < 15.0, f"unbounded wait ({elapsed:.2f}s)"
    assert "mute" in str(excinfo.value) and "timeout" in str(excinfo.value)

    leaf_pid = int(pidfile.read_text())
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        try:
            os.kill(leaf_pid, 0)
        except ProcessLookupError:
            break
        time.sleep(0.05)
    else:
        os.kill(leaf_pid, signal.SIGKILL)
        pytest.fail(f"leaf {leaf_pid} survived the timeout")


@pytest.mark.integration
def test_stop_lets_leaf_finish_cleanup_on_eof(tmp_path, monkeypatch) -> None:
    marker = _stop_leaf(_SLOW_GRACEFUL_LEAF, tmp_path, monkeypatch, grace=3.0, term_grace=0.3)
    assert marker.exists()


@pytest.mark.integration
def test_stop_escalates_to_sigkill_for_leaf_ignoring_eof_and_sigterm(tmp_path, monkeypatch) -> None:
    marker = _stop_leaf(_STUBBORN_LEAF, tmp_path, monkeypatch, grace=0.3, term_grace=0.3)
    assert not marker.exists()


# --------------------------------------------------------------------
# Env expansion
# --------------------------------------------------------------------


def test_env_ref_resolves_from_os_environ(monkeypatch) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_xxx")
    env = mcp_client._build_env({"GITHUB_TOKEN": "env:GITHUB_TOKEN"})
    assert env["GITHUB_TOKEN"] == "ghp_xxx"


def test_env_ref_unresolved_falls_back_to_empty(monkeypatch) -> None:
    monkeypatch.delenv("GHOST", raising=False)
    env = mcp_client._build_env({"GHOST": "env:GHOST"})
    assert env["GHOST"] == ""


def test_env_ref_resolves_from_profile_base_not_os_environ(monkeypatch) -> None:
    monkeypatch.delenv("BITBUCKET_URL", raising=False)
    env = mcp_client._build_env(
        {"BITBUCKET_URL": "env:BITBUCKET_URL"},
        base={"BITBUCKET_URL": "https://api.bitbucket.org/2.0"},
    )
    assert env["BITBUCKET_URL"] == "https://api.bitbucket.org/2.0"


def test_env_ref_base_takes_precedence_over_os_environ(monkeypatch) -> None:
    monkeypatch.setenv("TOKEN", "from-process")
    env = mcp_client._build_env(
        {"TOKEN": "env:TOKEN"}, base={"TOKEN": "from-profile"},
    )
    assert env["TOKEN"] == "from-profile"


def test_client_passes_env_base_to_resolution(monkeypatch) -> None:
    monkeypatch.delenv("BITBUCKET_PASSWORD", raising=False)
    client = mcp_client.MCPClient(
        name="bb", command="true",
        env={"BITBUCKET_PASSWORD": "env:BITBUCKET_PASSWORD"},
        env_base={"BITBUCKET_PASSWORD": "app-pw"},
    )
    resolved = mcp_client._build_env(client._env_spec, client._env_base)
    assert resolved["BITBUCKET_PASSWORD"] == "app-pw"


def test_literal_env_value_passes_through() -> None:
    env = mcp_client._build_env({"FOO": "literal"})
    assert env["FOO"] == "literal"


def test_undeclared_secrets_do_not_leak(monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret")
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "1234:abc")
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    env = mcp_client._build_env({"FOO": "literal"})
    assert "OPENAI_API_KEY" not in env
    assert "TELEGRAM_BOT_TOKEN" not in env
    # PATH is augmented (see _augmented_path); inherited PATH must still be
    # present somewhere in the result so original entries keep resolving.
    assert "/usr/bin:/bin" in env.get("PATH", "")


def test_safelist_keys_pass_through(monkeypatch) -> None:
    monkeypatch.setenv("HOME", "/tmp/h")
    monkeypatch.setenv("LANG", "en_US.UTF-8")
    env = mcp_client._build_env({})
    assert env.get("HOME") == "/tmp/h"
    assert env.get("LANG") == "en_US.UTF-8"


# --------------------------------------------------------------------
# PATH augmentation — daemons spawned by launchd / systemd inherit a
# minimal PATH that misses where users install Node / Python / Rust
# tools. _augmented_path() prepends user-tool locations that exist on
# disk so MCP servers (npx / uvx / …) can spawn from the daemon path.
# --------------------------------------------------------------------


def test_augmented_path_preserves_inherited(monkeypatch) -> None:
    """The daemon's PATH still appears in the augmented result."""
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    out = mcp_client._augmented_path()
    assert "/usr/bin:/bin" in out


def test_augmented_path_handles_empty_inherited(monkeypatch) -> None:
    """No inherited PATH still yields a non-empty augmented value if any
    user-tool dir exists on the host (otherwise empty string is fine)."""
    monkeypatch.delenv("PATH", raising=False)
    out = mcp_client._augmented_path()
    assert isinstance(out, str)


def test_augmented_path_only_includes_existing_dirs(monkeypatch, tmp_path) -> None:
    """Non-existent dirs are skipped; existing user-tool dirs land first."""
    fake_home = tmp_path
    real_local = fake_home / ".local" / "bin"; real_local.mkdir(parents=True)
    real_cargo = fake_home / ".cargo" / "bin"; real_cargo.mkdir(parents=True)

    real_expanduser = os.path.expanduser

    def fake_expanduser(p):
        if p.startswith("~/"):
            return str(fake_home / p[2:])
        return real_expanduser(p)

    monkeypatch.setattr(os.path, "expanduser", fake_expanduser)
    monkeypatch.setenv("PATH", "/usr/bin")

    out = mcp_client._augmented_path()
    parts = out.split(":")

    # Existing user dirs are present.
    assert str(real_local) in parts
    assert str(real_cargo) in parts
    # Non-existent paths are NOT.
    assert str(fake_home / ".bun" / "bin") not in parts
    assert str(fake_home / ".deno" / "bin") not in parts
    # User dirs precede inherited PATH so they win on duplicate names.
    assert parts.index(str(real_local)) < parts.index("/usr/bin")


def test_build_env_uses_augmented_path(monkeypatch) -> None:
    """_build_env replaces inherited PATH with the augmented one so MCP
    subprocesses spawned by a launchd-started daemon can find user tools."""
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    env = mcp_client._build_env({})
    # _augmented_path always returns at least the inherited PATH.
    assert env["PATH"] != ""
    assert "/usr/bin:/bin" in env["PATH"]


# --------------------------------------------------------------------
# Registry: config → tools registered with <server>:<tool> names
# --------------------------------------------------------------------


class _FakeConfig:
    def __init__(self, raw: dict, home: Path | None = None) -> None:
        self.raw = raw
        self.home = home or Path("/nonexistent-profile")


def test_registry_returns_prefixed_tools(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {
        "tools": [
            {"name": "create_issue", "description": "Create an issue",
             "inputSchema": {"type": "object", "properties": {}}},
        ],
    })
    cfg = _FakeConfig({
        "mcp": {"servers": {
            "github": {"command": "echo", "args": [], "env": {}},
        }},
    })
    try:
        tools = mcp_registry.mcp_tools_for(cfg)
        assert "github__create_issue" in tools
        cls = tools["github__create_issue"]
        assert cls.description == "Create an issue"
        assert cls.schema()["function"]["description"] == "Create an issue"
        assert "github__create_issue" not in _TOOLS
    finally:
        mcp_registry.shutdown_all()


def test_wrapped_tool_calls_delegates_to_client(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": [{"name": "ping", "description": ""}]})
    server.handle("tools/call", {"content": [{"type": "text", "text": "pong"}]})
    cfg = _FakeConfig({"mcp": {"servers": {"x": {"command": "echo"}}}})
    try:
        result = mcp_registry.mcp_tools_for(cfg)["x__ping"]().run(arg1="foo")
        assert result.ok is True
        assert result.output == "pong"
    finally:
        mcp_registry.shutdown_all()


def test_wrapped_tool_falls_back_to_structured_content(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": [{"name": "lookup", "description": ""}]})
    server.handle("tools/call", {
        "content": [],
        "structuredContent": {"city": "Lisbon", "temp_c": 21},
        "isError": False,
    })
    cfg = _FakeConfig({"mcp": {"servers": {"x": {"command": "echo"}}}})
    try:
        result = mcp_registry.mcp_tools_for(cfg)["x__lookup"]().run()
        assert result.ok is True
        assert json.loads(result.output) == {"city": "Lisbon", "temp_c": 21}
    finally:
        mcp_registry.shutdown_all()


def test_structured_content_survives_non_text_blocks(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": [{"name": "scan", "description": ""}]})
    server.handle("tools/call", {
        "content": [{"type": "image", "data": "abc", "mimeType": "image/png"}],
        "structuredContent": {"objects": ["invoice", "total"]},
        "isError": False,
    })
    cfg = _FakeConfig({"mcp": {"servers": {"x": {"command": "echo"}}}})
    try:
        result = mcp_registry.mcp_tools_for(cfg)["x__scan"]().run()
        assert result.ok is True
        assert "[image content omitted]" in result.output
        assert json.loads(result.output.split("\n", 1)[1]) == {"objects": ["invoice", "total"]}
    finally:
        mcp_registry.shutdown_all()


def test_real_text_suppresses_structured_duplicate(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": [{"name": "echo", "description": ""}]})
    server.handle("tools/call", {
        "content": [{"type": "text", "text": "pong"}],
        "structuredContent": {"reply": "pong"},
        "isError": False,
    })
    cfg = _FakeConfig({"mcp": {"servers": {"x": {"command": "echo"}}}})
    try:
        result = mcp_registry.mcp_tools_for(cfg)["x__echo"]().run()
        assert result.output == "pong"
    finally:
        mcp_registry.shutdown_all()


def test_env_ref_resolves_from_profile_dotenv(monkeypatch, tmp_path) -> None:
    """End-to-end: a server's env:VAR ref resolves from the profile's own
    .env (never loaded into os.environ) and reaches the spawned subprocess."""
    monkeypatch.delenv("BITBUCKET_TOKEN", raising=False)
    (tmp_path / ".env").write_text('BITBUCKET_TOKEN="secret-from-profile"\n')

    server = _FakeServer()
    server.handle("initialize", {"protocolVersion": "2024-11-05"})
    server.handle("tools/list", {"tools": [{"name": "list_prs", "description": ""}]})

    captured: dict[str, dict] = {}

    def factory(args, env=None, **kw):
        captured["env"] = env
        return _FakePopen(server)

    monkeypatch.setattr(mcp_client.subprocess, "Popen", factory)
    cfg = _FakeConfig(
        {"mcp": {"servers": {"bb": {
            "command": "echo",
            "env": {"BITBUCKET_TOKEN": "env:BITBUCKET_TOKEN"},
        }}}},
        home=tmp_path,
    )
    try:
        tools = mcp_registry.mcp_tools_for(cfg)
        assert captured["env"]["BITBUCKET_TOKEN"] == "secret-from-profile"
        assert "bb__list_prs" in tools
    finally:
        mcp_registry.shutdown_all()


def test_registry_isolates_failing_server(monkeypatch) -> None:
    """A server that fails to start must not abort the rest."""
    working_server = _FakeServer()
    working_server.handle("initialize", {"protocolVersion": "2024-11-05"})
    working_server.handle("tools/list", {"tools": [{"name": "ok", "description": ""}]})

    class _Factory:
        def __call__(self, args, **kw):
            if args[0] == "missing":
                raise FileNotFoundError(2, "boom")
            return _FakePopen(working_server)

    monkeypatch.setattr(mcp_client.subprocess, "Popen", _Factory())
    cfg = _FakeConfig({
        "mcp": {"servers": {
            "broken": {"command": "missing"},
            "works":  {"command": "echo"},
        }},
    })
    try:
        tools = mcp_registry.mcp_tools_for(cfg)
        assert "works__ok" in tools
        assert "broken__ok" not in tools
    finally:
        mcp_registry.shutdown_all()


def test_drain_stderr_survives_proc_nulled_mid_loop() -> None:
    c = mcp_client.MCPClient("x", "echo")
    lines = iter(["first\n", "second\n", ""])
    seen = {"calls": 0}

    class _Stderr:
        def readline(self) -> str:
            seen["calls"] += 1
            if seen["calls"] == 1:
                c._proc = None
            return next(lines)

    class _Proc:
        stderr = _Stderr()

    c._proc = _Proc()
    c._drain_stderr()
    assert seen["calls"] == 3
    assert "first" in c._stderr_buf and "second" in c._stderr_buf


def test_drain_stdout_reports_eof_when_readline_raises() -> None:
    class _Stdout:
        def readline(self) -> str:
            raise OSError("stream closed by stop()")

    class _Proc:
        stdout = _Stdout()

    buf = mcp_client._LineBuffer()
    mcp_client.MCPClient("x", "echo")._drain_stdout(_Proc(), buf)
    # Without the EOF a waiter sits out its whole timeout on a pipe that is already gone.
    assert buf.get(timeout=0) is None


def test_drain_stdout_reports_eof_when_there_is_no_pipe() -> None:
    class _Proc:
        stdout = None

    buf = mcp_client._LineBuffer()
    mcp_client.MCPClient("x", "echo")._drain_stdout(_Proc(), buf)
    assert buf.get(timeout=0) is None


def test_drain_stderr_returns_when_readline_raises_oserror() -> None:
    c = mcp_client.MCPClient("x", "echo")

    class _Stderr:
        def readline(self) -> str:
            raise OSError("stream closed by stop()")

    class _Proc:
        stderr = _Stderr()

    c._proc = _Proc()
    c._drain_stderr()
    assert c._stderr_buf == []


# --------------------------------------------------------------------
# Content rendering
# --------------------------------------------------------------------


def test_render_content_collapses_text_blocks() -> None:
    out = mcp_registry._render_content([
        {"type": "text", "text": "a"},
        {"type": "text", "text": "b"},
    ])
    assert out == "a\nb"


def test_render_content_marks_non_text_blocks() -> None:
    out = mcp_registry._render_content([
        {"type": "text", "text": "see attachment:"},
        {"type": "image", "data": "..."},
    ])
    assert "see attachment:" in out
    assert "image" in out.lower()


def test_render_content_handles_empty() -> None:
    assert mcp_registry._render_content([]) == ""


# --------------------------------------------------------------------
# Config default
# --------------------------------------------------------------------


def test_config_default_has_empty_mcp_servers(tmp_home_no_env: Path) -> None:
    from alpi import config
    cfg = config.load(tmp_home_no_env)
    assert cfg.raw.get("mcp", {}).get("servers", {}) == {}


@pytest.fixture
def clean_cache():
    mcp_registry.shutdown_all()
    yield
    mcp_registry.shutdown_all()


def _counting_factory(server: _FakeServer, counter: dict):
    def factory(args, **kw):
        counter["n"] += 1
        return _FakePopen(server)
    return factory


def _tool_server(tool_result: str | None = None) -> _FakeServer:
    server = _FakeServer()
    server.handle("initialize", {"protocolVersion": "2024-11-05"})
    server.handle("tools/list", {"tools": [{"name": "t", "description": ""}]})
    if tool_result is not None:
        server.handle("tools/call", {"content": [{"type": "text", "text": tool_result}]})
    return server


def _sig(servers: dict) -> str:
    return mcp_registry._config_signature(servers)


def _cached_clients(home: Path, servers: dict):
    return mcp_registry._CACHE[(str(home), _sig(servers))]["clients"]


def test_cache_reuses_clients_across_turns(monkeypatch, clean_cache):
    spawns = {"n": 0}
    monkeypatch.setattr(mcp_client.subprocess, "Popen", _counting_factory(_tool_server(), spawns))
    servers = {"s": {"command": "echo"}}
    cfg = _FakeConfig({"mcp": {"servers": servers}}, home=Path("/prof-a"))

    m1 = mcp_registry.mcp_tools_for(cfg)
    m2 = mcp_registry.mcp_tools_for(cfg)

    assert spawns["n"] == 1
    assert "s__t" in m1 and "s__t" in m2
    assert "s__t" not in _TOOLS


def test_cache_respawns_on_config_change_and_stops_old(monkeypatch, clean_cache):
    spawns = {"n": 0}
    monkeypatch.setattr(mcp_client.subprocess, "Popen", _counting_factory(_tool_server(), spawns))
    home = Path("/prof-b")
    servers1 = {"s": {"command": "echo"}}
    mcp_registry.mcp_tools_for(_FakeConfig({"mcp": {"servers": servers1}}, home=home))
    c_old = _cached_clients(home, servers1)[0]

    mcp_registry.mcp_tools_for(
        _FakeConfig({"mcp": {"servers": {"s": {"command": "echo", "args": ["--x"]}}}}, home=home)
    )
    assert spawns["n"] == 2
    assert not c_old.is_running()


def test_cache_respawns_a_dead_client(monkeypatch, clean_cache):
    spawns = {"n": 0}
    monkeypatch.setattr(mcp_client.subprocess, "Popen", _counting_factory(_tool_server(), spawns))
    servers = {"s": {"command": "echo"}}
    cfg = _FakeConfig({"mcp": {"servers": servers}}, home=Path("/prof-c"))
    mcp_registry.mcp_tools_for(cfg)
    _cached_clients(Path("/prof-c"), servers)[0].stop()
    mcp_registry.mcp_tools_for(cfg)
    assert spawns["n"] == 2


def test_prewarm_then_turn_reuses(monkeypatch, clean_cache):
    spawns = {"n": 0}
    monkeypatch.setattr(mcp_client.subprocess, "Popen", _counting_factory(_tool_server(), spawns))
    cfg = _FakeConfig({"mcp": {"servers": {"s": {"command": "echo"}}}}, home=Path("/prof-d"))

    mcp_registry.prewarm(cfg)
    assert spawns["n"] == 1

    m = mcp_registry.mcp_tools_for(cfg)
    assert spawns["n"] == 1
    assert "s__t" in m


def test_shutdown_all_stops_cached_clients(monkeypatch, clean_cache):
    spawns = {"n": 0}
    monkeypatch.setattr(mcp_client.subprocess, "Popen", _counting_factory(_tool_server(), spawns))
    servers = {"s": {"command": "echo"}}
    cfg = _FakeConfig({"mcp": {"servers": servers}}, home=Path("/prof-e"))
    mcp_registry.mcp_tools_for(cfg)
    client = _cached_clients(Path("/prof-e"), servers)[0]
    assert client.is_running()
    mcp_registry.shutdown_all()
    assert not client.is_running()
    assert mcp_registry._CACHE == {}


def test_run_chat_shuts_down_mcp_servers_before_exit(monkeypatch, tmp_path) -> None:
    from alpi import cli

    events: list[object] = []

    class _App:
        def __init__(self, **kwargs) -> None:
            pass

        def run(self) -> None:
            events.append("run")

    fake_tui = types.ModuleType("alpi.tui")
    fake_tui.AlpiApp = _App
    monkeypatch.setitem(sys.modules, "alpi.tui", fake_tui)
    monkeypatch.setattr(cli, "_bootstrap", lambda h: None)
    monkeypatch.setattr(cli, "_restore_terminal", lambda: events.append("restore"))
    monkeypatch.setattr(mcp_registry, "shutdown_all", lambda: events.append("shutdown_all"))

    class _Exit(BaseException):
        pass

    def fake_exit(code: int) -> None:
        events.append(("exit", code))
        raise _Exit

    monkeypatch.setattr(os, "_exit", fake_exit)
    with pytest.raises(_Exit):
        cli._run_chat(tmp_path)
    assert events == ["run", "restore", "shutdown_all", ("exit", 0)]


def test_two_profiles_do_not_share_mcp_tools(monkeypatch, clean_cache):
    from alpi.tools import execute, use_mcp_tools

    order = {"n": 0}

    def factory(args, **kw):
        order["n"] += 1
        return _FakePopen(_tool_server("from-X") if order["n"] == 1 else _tool_server("from-Y"))

    monkeypatch.setattr(mcp_client.subprocess, "Popen", factory)
    cfg_x = _FakeConfig({"mcp": {"servers": {"lobby": {"command": "echo"}}}}, home=Path("/pX"))
    cfg_y = _FakeConfig({"mcp": {"servers": {"lobby": {"command": "echo"}}}}, home=Path("/pY"))

    map_x = mcp_registry.mcp_tools_for(cfg_x)
    map_y = mcp_registry.mcp_tools_for(cfg_y)
    assert "lobby__t" in map_x and "lobby__t" in map_y
    assert "lobby__t" not in _TOOLS

    with use_mcp_tools(map_x):
        rx = execute("lobby__t", {})
    with use_mcp_tools(map_y):
        ry = execute("lobby__t", {})
    assert rx.output == "from-X"
    assert ry.output == "from-Y"


def test_removing_mcp_config_stops_cached_processes(monkeypatch, clean_cache):
    spawns = {"n": 0}
    monkeypatch.setattr(mcp_client.subprocess, "Popen", _counting_factory(_tool_server(), spawns))
    home = Path("/pRm")
    servers = {"s": {"command": "echo"}}
    mcp_registry.mcp_tools_for(_FakeConfig({"mcp": {"servers": servers}}, home=home))
    client = _cached_clients(home, servers)[0]
    assert client.is_running()

    empty = mcp_registry.mcp_tools_for(_FakeConfig({"mcp": {"servers": {}}}, home=home))
    assert empty == {}
    assert not client.is_running()
    assert all(k[0] != str(home) for k in mcp_registry._CACHE)


def test_engine_path_stops_mcp_when_config_emptied(monkeypatch, clean_cache):
    from alpi.engine import _maybe_load_mcps

    spawns = {"n": 0}
    monkeypatch.setattr(mcp_client.subprocess, "Popen", _counting_factory(_tool_server(), spawns))
    home = Path("/pEnginePath")
    servers = {"s": {"command": "echo"}}
    tools = _maybe_load_mcps(_FakeConfig({"mcp": {"servers": servers}}, home=home))
    assert "s__t" in tools
    client = _cached_clients(home, servers)[0]
    assert client.is_running()

    empty = _maybe_load_mcps(_FakeConfig({"mcp": {"servers": {}}}, home=home))
    assert empty == {}
    assert not client.is_running()
    assert all(k[0] != str(home) for k in mcp_registry._CACHE)


def test_failed_server_is_retried_next_call_without_config_change(monkeypatch, clean_cache):
    monkeypatch.setattr(mcp_registry, "_SPAWN_RETRY_BACKOFF_S", 0.0)
    working = _tool_server()

    class _Flaky:
        def __init__(self) -> None:
            self.fail = {"bcmd"}

        def __call__(self, args, **kw):
            if args[0] in self.fail:
                self.fail.discard(args[0])
                raise FileNotFoundError(2, "boom")
            return _FakePopen(working)

    monkeypatch.setattr(mcp_client.subprocess, "Popen", _Flaky())
    cfg = _FakeConfig(
        {"mcp": {"servers": {"a": {"command": "aok"}, "b": {"command": "bcmd"}}}},
        home=Path("/pFlaky"),
    )
    m1 = mcp_registry.mcp_tools_for(cfg)
    assert "a__t" in m1 and "b__t" not in m1

    m2 = mcp_registry.mcp_tools_for(cfg)
    assert "a__t" in m2 and "b__t" in m2


def test_a_running_server_reports_the_group_it_leads(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": []})
    c = mcp_client.MCPClient("gh", "echo")
    assert c.pid is None

    c.start(timeout=5)
    assert c.pid == server.popen.pid

    # Died on its own, with nobody to call stop(): the pid is reapable and may be reassigned.
    server.popen.returncode = -9
    assert c.pid is None

    server.popen.returncode = None
    c.stop()
    assert c.pid is None, "a stopped server must not be offered up for signalling"


def test_the_registry_lists_every_live_server_for_the_run_that_owns_it(monkeypatch) -> None:
    server = _FakeServer()
    server.handle("initialize", {"protocolVersion": "2024-11-05"})
    server.handle("tools/list", {"tools": [{"name": "ok", "description": ""}]})
    spawned: list[_FakePopen] = []

    def factory(args, **kw):
        popen = _FakePopen(server)
        spawned.append(popen)
        return popen

    monkeypatch.setattr(mcp_client.subprocess, "Popen", factory)
    cfg = _FakeConfig({"mcp": {"servers": {"one": {"command": "echo"}}}})
    try:
        mcp_registry.mcp_tools_for(cfg)
        assert mcp_registry.live_server_pids() == [spawned[0].pid]
    finally:
        mcp_registry.shutdown_all()
    assert mcp_registry.live_server_pids() == []


def test_a_server_inherits_the_stamp_of_the_process_that_spawned_it(monkeypatch) -> None:
    from alpi import runs

    monkeypatch.setattr(runs, "proc_starttime", lambda pid: f"start-{pid}")
    env = mcp_client._build_env({}, None)

    assert env["ALPI_SPAWNED_BY"] == runs.owner_stamp()


def test_delivery_and_answer_share_one_deadline(server_and_patch, monkeypatch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": [{"name": "ping", "description": ""}]})
    server.handle("tools/call", {"content": []})
    c = mcp_client.MCPClient("slow", "echo")
    c.start(timeout=5)

    seen: dict = {}
    original_send = mcp_client.MCPClient._send
    original_wait = mcp_client.MCPClient._wait_for

    def slow_send(self, obj, deadline):
        time.sleep(0.2)                      # delivery spends part of the caller's budget
        seen["send"] = deadline
        return original_send(self, obj, deadline)

    def record_wait(self, rid, timeout, deadline=None):
        seen["wait"] = deadline
        return original_wait(self, rid, timeout, deadline)

    monkeypatch.setattr(mcp_client.MCPClient, "_send", slow_send)
    monkeypatch.setattr(mcp_client.MCPClient, "_wait_for", record_wait)
    c.call_tool("ping", {}, timeout=5)

    # A fresh deadline for the answer would let one call outlive the timeout its caller asked for.
    assert seen["wait"] == seen["send"]
    c.stop()


def test_a_large_request_to_a_server_that_reads_still_goes_through(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": [{"name": "ping", "description": ""}]})
    server.handle("tools/call", {"content": [{"type": "text", "text": "pong"}]})
    c = mcp_client.MCPClient("healthy", "echo")
    c.start(timeout=5)

    # Several times any pipe buffer: the write must loop, not fail.
    out = c.call_tool("ping", {"blob": "x" * 4_000_000}, timeout=30)

    assert out["content"][0]["text"] == "pong"
    assert len(server._requests[-1]["params"]["arguments"]["blob"]) == 4_000_000
    c.stop()


def test_a_send_timeout_warns_that_the_call_may_have_taken_effect(server_and_patch) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": [{"name": "ping", "description": ""}]})
    c = mcp_client.MCPClient("deaf", "echo")
    c.start(timeout=5)
    server.popen.stdin.deaf = True

    with pytest.raises(mcp_client.MCPError) as excinfo:
        c.call_tool("ping", {"blob": "x" * 4_000_000}, timeout=0.5)

    message = str(excinfo.value)
    assert "deaf" in message
    assert "may already have taken effect" in message
    assert "not retried" in message


def test_a_pipe_past_fd_setsize_is_still_writable() -> None:
    import fcntl
    import resource

    floor = 1100         # select() cannot name a descriptor at or beyond FD_SETSIZE (1024)
    soft, _hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    if soft <= floor:
        pytest.skip(f"descriptor limit {soft} cannot reach {floor}")
    read_fd, write_fd = os.pipe()
    # F_DUPFD takes the lowest free number at or above the floor; dup2 would evict whoever holds it.
    high = fcntl.fcntl(write_fd, fcntl.F_DUPFD, floor)
    os.close(write_fd)
    assert high >= floor
    os.set_blocking(high, False)

    class _Stdin:
        def fileno(self) -> int:
            return high

    class _Proc:
        stdin = _Stdin()

        def poll(self):
            return None

    try:
        c = mcp_client.MCPClient("high", "echo")
        c._proc = _Proc()
        c._send({"jsonrpc": "2.0", "id": 1, "method": "ping", "params": {}},
                deadline=time.monotonic() + 5)
        assert b'"ping"' in os.read(read_fd, 65536)
    finally:
        for fd in (high, read_fd):
            try:
                os.close(fd)
            except OSError:
                pass


def test_start_refuses_when_the_input_cannot_be_made_non_blocking(
    server_and_patch, monkeypatch,
) -> None:
    server = server_and_patch
    server.handle("tools/list", {"tools": []})

    def refuse(fd, flag):
        raise OSError("cannot set O_NONBLOCK")

    monkeypatch.setattr(mcp_client.os, "set_blocking", refuse)
    c = mcp_client.MCPClient("stuck", "echo")

    # Starting anyway would restore the unbounded write this path exists to prevent.
    with pytest.raises(mcp_client.MCPError, match="non-blocking"):
        c.start(timeout=5)

    assert not c.is_running()
    assert server.popen.stdin.closed, "the server was left running behind the refusal"


def test_disposing_a_fake_pipe_twice_cannot_close_a_reused_descriptor() -> None:
    pipe = _BufferedStdin(_FakeServer(), lambda req: None)
    pipe.close()
    stand_in = os.open(os.devnull, os.O_RDONLY)   # may well land on the number just freed
    try:
        pipe.dispose()
        os.fstat(stand_in)                        # still open: the second close missed it
    finally:
        try:
            os.close(stand_in)
        except OSError:
            pass


def test_a_tool_the_server_declares_read_only_may_overlap_and_the_rest_may_not(server_and_patch) -> None:
    from alpi.mcp import registry

    server = server_and_patch
    server.handle("tools/list", {"tools": [
        {"name": "get_issue", "description": "", "annotations": {"readOnlyHint": True}},
        {"name": "create_issue", "description": "", "annotations": {"readOnlyHint": False}},
        {"name": "unmarked", "description": ""},
        {"name": "says_yes", "description": "", "annotations": {"readOnlyHint": "yes"}},
    ]})
    c = mcp_client.MCPClient("github", "echo")
    c.start()
    try:
        safe = {spec.name: registry._make_tool_class(c, spec).is_parallel_safe({}) for spec in c.list_tools()}
    finally:
        c.stop()

    assert safe == {"get_issue": True, "create_issue": False, "unmarked": False, "says_yes": False}


def test_two_calls_to_one_server_from_two_threads_each_get_their_own_answer(server_and_patch) -> None:
    import threading

    server = server_and_patch
    server.handle("tools/list", {"tools": [{"name": "ping", "description": "", "annotations": {"readOnlyHint": True}}]})
    server.handle("tools/call", {"content": [{"type": "text", "text": "pong"}], "isError": False})
    c = mcp_client.MCPClient("x", "echo")
    c.start()
    answers: list[str] = []
    try:
        threads = [threading.Thread(target=lambda: answers.append(c.call_tool("ping", {})["content"][0]["text"])) for _ in range(6)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=10)
    finally:
        c.stop()

    assert answers == ["pong"] * 6
