from __future__ import annotations

import json
import shutil
import socketserver
import tempfile
import threading
from pathlib import Path

import pytest
from click.testing import CliRunner

from alpi import cli


@pytest.fixture
def host(monkeypatch):
    root = Path(tempfile.mkdtemp(prefix="alp-cli-fol-", dir="/tmp"))
    (root / "host").mkdir()
    monkeypatch.setenv("ALPI_HOME", str(root))
    state: dict = {"frames": [], "requests": []}

    class Handler(socketserver.StreamRequestHandler):
        def handle(self) -> None:
            body = json.loads(self.rfile.readline())
            state["requests"].append(body)
            for frame in state["frames"]:
                self.wfile.write((json.dumps({"id": body["id"], **frame}) + "\n").encode())

    server = socketserver.ThreadingUnixStreamServer(str(root / "host" / "host.sock"), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()
        shutil.rmtree(root, ignore_errors=True)


def test_runs_follow_prints_the_steps_then_the_reply(host) -> None:
    host["frames"] = [
        {"event": "follow_start", "request_id": "r1", "session_id": "s1"},
        {"event": "session_start", "seq": 1},
        {"event": "heartbeat"},
        {"event": "tool_start", "name": "terminal", "preview": "ls -la", "seq": 2},
        {"event": "assistant_delta", "text": "partial", "seq": 3},
        {"event": "tool_end", "name": "terminal", "ok": True, "duration_s": 1.2, "seq": 4},
        {"event": "reply", "text": "All done.", "seq": 5},
        {"event": "done", "seq": 6},
    ]
    result = CliRunner().invoke(cli.main, ["runs", "follow", "s1"])
    assert result.exit_code == 0, result.output
    assert result.output.splitlines() == ["→ terminal ls -la", "✓ terminal · 1.2s", "All done."]
    assert host["requests"] == [{
        "id": "cli-follow", "method": "host.chat.follow", "params": {"profile": "default", "session_id": "s1"},
    }]


def test_runs_follow_says_when_nothing_is_running(host) -> None:
    host["frames"] = [{"event": "follow_end", "in_flight": False}]
    result = CliRunner().invoke(cli.main, ["runs", "follow", "s1"])
    assert result.exit_code == 0, result.output
    assert result.output.strip() == "no turn is running in that session"


def test_runs_follow_explains_an_older_daemon_and_a_missing_session(host) -> None:
    host["frames"] = [{"error": {"code": -32601, "message": "method-not-found"}}]
    result = CliRunner().invoke(cli.main, ["runs", "follow", "s1"])
    assert result.exit_code == 1
    assert "older than this command" in result.output
    host["frames"] = [{"error": {"code": -32004, "message": "not-found", "data": {"detail": "session not found"}}}]
    result = CliRunner().invoke(cli.main, ["runs", "follow", "nope"])
    assert result.exit_code == 1
    assert "session not found" in result.output


def test_follow_line_marks_a_failed_tool_and_an_error() -> None:
    assert cli.follow_line({"event": "tool_end", "name": "browser", "ok": False}) == "✗ browser"
    assert cli.follow_line({"event": "error", "text": "provider down"}) == "error: provider down"
    assert cli.follow_line({"event": "reasoning_delta", "text": "thinking"}) is None


def test_runs_follow_prints_the_whole_answer_when_the_stored_reply_was_clipped(host) -> None:
    whole = "word " * 3000
    host["frames"] = [
        {"event": "follow_start", "request_id": "r1"},
        {"event": "assistant_delta", "text": "let me look"},
        {"event": "tool_calls_pending"},
        {"event": "tool_start", "name": "terminal", "preview": ""},
        {"event": "tool_end", "name": "terminal", "ok": True},
        {"event": "assistant_delta", "text": whole[:7000]},
        {"event": "assistant_delta", "text": whole[7000:]},
        {"event": "reply", "text": whole[:8000] + "…"},
        {"event": "done"},
    ]
    result = CliRunner().invoke(cli.main, ["runs", "follow", "s1"])
    assert result.exit_code == 0, result.output
    assert result.output.splitlines()[-1] == whole.strip()
    assert "let me look" not in result.output.splitlines()[-1]


def test_runs_follow_keeps_a_reply_that_is_legitimately_shorter_than_what_streamed(host) -> None:
    host["frames"] = [
        {"event": "follow_start", "request_id": "r1"},
        {"event": "assistant_delta", "text": "All set, I think that covers it."},
        {"event": "assistant_delta", "text": "Done: 3 files changed."},
        {"event": "reply", "text": "Done: 3 files changed."},
        {"event": "done"},
    ]
    result = CliRunner().invoke(cli.main, ["runs", "follow", "s1"])
    assert result.output.splitlines() == ["Done: 3 files changed."]
    host["frames"] = [
        {"event": "follow_start", "request_id": "r1"},
        {"event": "assistant_delta", "text": "half an ans"},
        {"event": "error", "text": "provider down"},
        {"event": "reply", "text": ""},
        {"event": "done"},
    ]
    result = CliRunner().invoke(cli.main, ["runs", "follow", "s1"])
    assert result.output.splitlines() == ["error: provider down"]
