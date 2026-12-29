from __future__ import annotations

import asyncio
import json
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from alpi.alp.keys import load_or_generate
from alpi.host import _chat_events as chat_events
from alpi.host import chat as data_chat
from alpi.host import handlers as data_handlers
from alpi.host import server as host_server
from alpi.host.connection_context import ConnectionContext, use


@pytest.fixture
def home() -> Path:
    d = Path(tempfile.mkdtemp(prefix="alp-follow-", dir="/tmp"))
    h = d / "h"
    h.mkdir()
    try:
        yield h
    finally:
        shutil.rmtree(d, ignore_errors=True)


@pytest.fixture(autouse=True)
def _clean_registries():
    yield
    with data_chat._active_lock:
        data_chat._active.clear()
        data_chat._session_active.clear()


class _Collector:
    def __init__(self) -> None:
        self.frames: list[dict] = []

    async def __call__(self, frame: dict) -> None:
        self.frames.append(frame)

    def events(self) -> list[str]:
        return [f.get("event") for f in self.frames if f.get("event") != "heartbeat"]


def _run(monkeypatch, home: Path, session_id: str, request_id: str) -> object:
    monkeypatch.setattr(data_chat, "_resolve_home", lambda profile: home)
    engine = object()
    with data_chat._active_lock:
        data_chat._active[("host", request_id)] = engine
        data_chat._session_active[data_chat.session_key("default", session_id)] = engine
    return engine


def _finish(session_id: str, request_id: str) -> None:
    with data_chat._active_lock:
        data_chat._active.pop(("host", request_id), None)
        data_chat._session_active.pop(data_chat.session_key("default", session_id), None)


def test_read_tail_returns_only_whole_new_lines_and_reports_a_truncated_file(home: Path) -> None:
    chat_events.reset_for_turn(home, "s", "rid")
    chat_events.append(home, "s", "rid", {"event": "assistant_delta", "text": "a"})
    first = chat_events.read_tail(home, "s", 0)
    assert [r.get("seq") for r in first["records"]] == [0, 1]
    assert first["truncated"] is False

    path = home / "sessions" / "_events_s.jsonl"
    with path.open("a", encoding="utf-8") as fh:
        fh.write('{"seq": 2, "request_id": "rid", "frame": {"event": "assistant_del')
    partial = chat_events.read_tail(home, "s", first["offset"])
    assert partial == {"records": [], "offset": first["offset"], "truncated": False}

    with path.open("a", encoding="utf-8") as fh:
        fh.write('ta", "text": "b"}}\n')
    whole = chat_events.read_tail(home, "s", first["offset"])
    assert [r["frame"]["text"] for r in whole["records"]] == ["b"]

    chat_events.reset_for_turn(home, "s", "rid-2")
    assert chat_events.read_tail(home, "s", whole["offset"])["truncated"] is True
    chat_events.purge(home, "s")
    assert chat_events.read_tail(home, "s", whole["offset"])["truncated"] is True
    assert chat_events.read_tail(home, "s", 0) == {"records": [], "offset": 0, "truncated": False}


@pytest.mark.asyncio
async def test_follow_replays_the_turn_so_far_then_streams_it_live_until_done(monkeypatch, home: Path) -> None:
    _run(monkeypatch, home, "s1", "rid-1")
    chat_events.reset_for_turn(home, "s1", "rid-1")
    chat_events.append(home, "s1", "rid-1", {"event": "session_start", "session_id": "s1"})
    chat_events.append(home, "s1", "rid-1", {"event": "tool_start", "tool_id": "t1", "name": "terminal"})
    out = _Collector()
    task = asyncio.create_task(data_chat._data_chat_follow({"profile": "default", "session_id": "s1"}, None, out))
    for _ in range(100):
        if "tool_start" in out.events():
            break
        await asyncio.sleep(0.01)
    assert out.events() == ["follow_start", "session_start", "tool_start"]
    assert out.frames[0] == {"event": "follow_start", "request_id": "rid-1", "session_id": "s1"}
    assert [f["seq"] for f in out.frames[1:3]] == [1, 2]
    assert not task.done()

    await asyncio.to_thread(chat_events.append, home, "s1", "rid-1", {"event": "assistant_delta", "text": "hi"})
    await asyncio.to_thread(chat_events.append, home, "s1", "rid-1", {"event": "done", "session_id": "s1"})
    await asyncio.wait_for(task, timeout=3)
    assert out.events() == ["follow_start", "session_start", "tool_start", "assistant_delta", "done"]
    assert out.frames[-2]["text"] == "hi"
    assert isinstance(out.frames[-1]["ts"], float)
    assert chat_events._watchers == {}


@pytest.mark.asyncio
async def test_follow_skips_frames_the_client_already_has(monkeypatch, home: Path) -> None:
    _run(monkeypatch, home, "s2", "rid")
    chat_events.reset_for_turn(home, "s2", "rid")
    for text in ("a", "b", "c"):
        chat_events.append(home, "s2", "rid", {"event": "assistant_delta", "text": text})
    chat_events.append(home, "s2", "rid", {"event": "done"})
    out = _Collector()
    await asyncio.wait_for(
        data_chat._data_chat_follow(
            {"profile": "default", "session_id": "s2", "after_seq": 2, "turn_request_id": "rid"}, None, out,
        ),
        timeout=1,
    )
    assert [(f["event"], f.get("text")) for f in out.frames[1:]] == [("assistant_delta", "c"), ("done", None)]


@pytest.mark.asyncio
async def test_follow_of_an_idle_session_ends_at_once_without_replaying_the_last_turn(monkeypatch, home: Path) -> None:
    monkeypatch.setattr(data_chat, "_resolve_home", lambda profile: home)
    chat_events.reset_for_turn(home, "s3", "old")
    chat_events.append(home, "s3", "old", {"event": "assistant_delta", "text": "finished long ago"})
    chat_events.append(home, "s3", "old", {"event": "done"})
    out = _Collector()
    await asyncio.wait_for(data_chat._data_chat_follow({"profile": "default", "session_id": "s3"}, None, out), timeout=1)
    assert out.frames == [{"event": "follow_end", "in_flight": False}]


@pytest.mark.asyncio
async def test_follow_waits_out_the_previous_turns_sidecar_while_the_next_turn_is_prepared(monkeypatch, home: Path) -> None:
    monkeypatch.setattr(data_chat, "_resolve_home", lambda profile: home)
    chat_events.reset_for_turn(home, "s4", "old")
    chat_events.append(home, "s4", "old", {"event": "assistant_delta", "text": "stale"})
    chat_events.append(home, "s4", "old", {"event": "done"})
    key = data_chat.session_key("default", "s4")
    with data_chat._active_lock:
        data_chat._session_active[key] = data_chat._CLAIMING
    out = _Collector()
    task = asyncio.create_task(data_chat._data_chat_follow({"profile": "default", "session_id": "s4"}, None, out))
    await asyncio.sleep(0.15)
    assert out.events() == []

    _run(monkeypatch, home, "s4", "new")
    await asyncio.sleep(0.15)
    assert out.events() == []

    await asyncio.to_thread(chat_events.reset_for_turn, home, "s4", "new")
    await asyncio.to_thread(chat_events.append, home, "s4", "new", {"event": "assistant_delta", "text": "fresh"})
    await asyncio.to_thread(chat_events.append, home, "s4", "new", {"event": "done"})
    await asyncio.wait_for(task, timeout=2)
    assert out.events() == ["follow_start", "assistant_delta", "done"]
    assert out.frames[0]["request_id"] == "new"
    assert "stale" not in json.dumps(out.frames)


@pytest.mark.asyncio
async def test_follow_ends_when_the_turn_stops_without_a_done_frame(monkeypatch, home: Path) -> None:
    _run(monkeypatch, home, "s5", "rid")
    chat_events.reset_for_turn(home, "s5", "rid")
    chat_events.append(home, "s5", "rid", {"event": "assistant_delta", "text": "half"})
    out = _Collector()
    task = asyncio.create_task(data_chat._data_chat_follow({"profile": "default", "session_id": "s5"}, None, out))
    await asyncio.sleep(0.1)
    _finish("s5", "rid")
    await asyncio.wait_for(task, timeout=2.5)
    assert out.events() == ["follow_start", "assistant_delta", "follow_end"]
    assert out.frames[-1] == {"event": "follow_end", "in_flight": False}


@pytest.mark.asyncio
async def test_follow_never_crosses_into_the_next_turn_of_the_session(monkeypatch, home: Path) -> None:
    _run(monkeypatch, home, "s6", "one")
    chat_events.reset_for_turn(home, "s6", "one")
    chat_events.append(home, "s6", "one", {"event": "assistant_delta", "text": "first turn"})
    out = _Collector()
    task = asyncio.create_task(data_chat._data_chat_follow({"profile": "default", "session_id": "s6"}, None, out))
    await asyncio.sleep(0.1)
    _finish("s6", "one")
    _run(monkeypatch, home, "s6", "two")
    chat_events.reset_for_turn(home, "s6", "two")
    for _ in range(40):
        chat_events.append(home, "s6", "two", {"event": "assistant_delta", "text": "second turn " * 8})
    await asyncio.wait_for(task, timeout=2.5)
    assert out.events()[-1] == "follow_end"
    assert "second turn" not in json.dumps(out.frames)


@pytest.mark.asyncio
async def test_follow_keeps_the_stream_alive_while_a_tool_is_silent(monkeypatch, home: Path) -> None:
    monkeypatch.setattr(data_chat, "_HEARTBEAT_PERIOD_S", 0.05)
    monkeypatch.setattr(data_chat, "_FOLLOW_IDLE_WAIT_S", 0.02)
    _run(monkeypatch, home, "s7", "rid")
    chat_events.reset_for_turn(home, "s7", "rid")
    out = _Collector()
    task = asyncio.create_task(data_chat._data_chat_follow({"profile": "default", "session_id": "s7"}, None, out))
    await asyncio.sleep(0.3)
    assert [f["event"] for f in out.frames].count("heartbeat") >= 2
    chat_events.append(home, "s7", "rid", {"event": "done"})
    await asyncio.wait_for(task, timeout=1)


@pytest.mark.asyncio
async def test_a_sibling_device_cannot_follow_another_devices_turn(monkeypatch, home: Path) -> None:
    _run(monkeypatch, home, "s8", "rid")
    chat_events.reset_for_turn(home, "s8", "rid", "conn-1", "device-a")
    chat_events.append(home, "s8", "rid", {"event": "assistant_delta", "text": "private"})
    chat_events.append(home, "s8", "rid", {"event": "done"})
    out = _Collector()
    with use(ConnectionContext("conn-1", "device-b", "remote", "member", session_scope="device")):
        with pytest.raises(host_server.HandlerError) as denied:
            await data_chat._data_chat_follow({"profile": "default", "session_id": "s8"}, None, out)
    assert denied.value.code == -32004
    assert out.frames == []
    with use(ConnectionContext("conn-2", "device-a", "remote", "admin")):
        with pytest.raises(host_server.HandlerError):
            await data_chat._data_chat_follow({"profile": "default", "session_id": "s8"}, None, out)
    with use(ConnectionContext("conn-1", "device-a", "remote", "member", session_scope="device")):
        await asyncio.wait_for(data_chat._data_chat_follow({"profile": "default", "session_id": "s8"}, None, out), timeout=1)
    assert "private" in json.dumps(out.frames)


@pytest.mark.asyncio
async def test_follow_requires_a_session_id(monkeypatch, home: Path) -> None:
    monkeypatch.setattr(data_chat, "_resolve_home", lambda profile: home)
    with pytest.raises(host_server.HandlerError) as bad:
        await data_chat._data_chat_follow({"profile": "default"}, None, _Collector())
    assert bad.value.code == -32602


@pytest.mark.asyncio
async def test_a_second_connection_follows_a_turn_whose_first_client_disconnected(monkeypatch, home: Path) -> None:
    load_or_generate(home)

    class _SlowEngine:
        def __init__(self, *, home: Path, cfg) -> None:  # noqa: ANN001
            self.session = SimpleNamespace(id="sess-follow", subdir="sessions")

        def run_turn(self, text, emit, **kwargs) -> None:  # noqa: ANN001
            import time as _t

            from alpi.engine import AgentEvent

            emit(AgentEvent(kind="assistant_delta", text="early "))
            _t.sleep(0.4)
            emit(AgentEvent(kind="assistant_delta", text="late"))
            emit(AgentEvent(kind="assistant_done", text="early late", final=True))

        def request_interrupt(self, reason: str = "unknown") -> None:
            return None

        def save_session(self) -> None:
            return None

    import alpi.cli as cli_mod
    import alpi.engine
    from alpi import config as cfg_mod

    monkeypatch.setattr(cfg_mod, "load", lambda h: SimpleNamespace(model="x"))
    monkeypatch.setattr(alpi.engine, "Engine", _SlowEngine)
    monkeypatch.setattr(data_chat, "_resolve_home", lambda profile: home)
    monkeypatch.setattr(cli_mod, "_continue_specific_session", lambda *a, **kw: True)

    srv = host_server.Server(home=home)
    data_handlers.register(srv)
    data_chat.register(srv)
    await srv.start()
    frames: list[dict] = []
    try:
        reader, writer = await asyncio.open_unix_connection(str(srv.socket_path()))
        writer.write((json.dumps({
            "id": "first", "method": "host.chat.send",
            "params": {"profile": "default", "text": "x", "request_id": "first", "session_id": "sess-follow"},
        }) + "\n").encode())
        await writer.drain()
        while True:
            frame = json.loads(await reader.readline())
            if frame.get("event") == "assistant_delta":
                break
        writer.close()
        await writer.wait_closed()

        reader, writer = await asyncio.open_unix_connection(str(srv.socket_path()))
        writer.write((json.dumps({
            "id": "second", "method": "host.chat.follow",
            "params": {"profile": "default", "session_id": "sess-follow"},
        }) + "\n").encode())
        await writer.drain()
        while True:
            line = await asyncio.wait_for(reader.readline(), timeout=3)
            if not line:
                break
            frame = json.loads(line)
            if frame.get("event"):
                frames.append(frame)
            if frame.get("event") in ("done", "follow_end") or frame.get("done") is True:
                break
        writer.close()
        await writer.wait_closed()
    finally:
        await srv.stop()

    kinds = [f["event"] for f in frames if f["event"] != "heartbeat"]
    assert kinds[0] == "follow_start"
    assert frames[0]["request_id"] == "first"
    assert kinds[-2:] == ["reply", "done"]
    text = "".join(f.get("text", "") for f in frames if f["event"] == "assistant_delta")
    assert text == "early late"
    assert all(f["id"] == "second" for f in frames)


@pytest.mark.asyncio
async def test_a_cursor_from_another_turn_is_ignored_so_the_new_turn_arrives_whole(monkeypatch, home: Path) -> None:
    _run(monkeypatch, home, "s9", "turn-b")
    chat_events.reset_for_turn(home, "s9", "turn-b")
    for text in ("a", "b", "c"):
        chat_events.append(home, "s9", "turn-b", {"event": "assistant_delta", "text": text})
    chat_events.append(home, "s9", "turn-b", {"event": "done"})
    for params in ({"after_seq": 5, "turn_request_id": "turn-a"}, {"after_seq": 5}, {"after_seq": 1e999}):
        out = _Collector()
        await asyncio.wait_for(
            data_chat._data_chat_follow({"profile": "default", "session_id": "s9", **params}, None, out), timeout=1,
        )
        assert out.frames[0]["request_id"] == "turn-b"
        assert [f.get("text") for f in out.frames if f["event"] == "assistant_delta"] == ["a", "b", "c"], params
