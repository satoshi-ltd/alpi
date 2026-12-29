import asyncio
from types import SimpleNamespace

import pytest

from alpi import home
from alpi.alp import mention
from alpi.host import chat, handlers, sessions
from alpi.host.connection_context import ConnectionContext, use


@pytest.fixture
def peer(tmp_path, monkeypatch):
    monkeypatch.setattr(home, "_ROOT", tmp_path)
    monkeypatch.setattr(mention, "parse", lambda text, home: (
        SimpleNamespace(peer_id="bob", prompt=text[5:]) if text.startswith("@bob ") else None
    ))
    calls = []

    async def stream(home, peer_id, prompt, **kwargs):
        calls.append(prompt)
        if prompt == "hold":
            entered.set()
            await release.wait()
        if prompt == "fail":
            raise RuntimeError("peer failed")
        yield {"kind": "final", "text": "pong"}

    entered, release = asyncio.Event(), asyncio.Event()
    monkeypatch.setattr(mention, "execute_stream", stream)
    with use(ConnectionContext("app", "dev", "remote", "member")):
        yield calls, entered, release


async def send(text, sid=None, **options):
    frames = []

    async def collect(frame):
        frames.append(frame)

    await chat._data_chat_send(dict(profile="default", session_id=sid, text=text,
                                    request_id=options.pop("request_id", str(id(frames))), **options), None, collect)
    return frames


async def read(sid):
    return await handlers._session_read({"profile": "default", "id": sid}, None)


@pytest.mark.asyncio
async def test_exclusive_mention(peer, tmp_path, monkeypatch):
    tmp_path = tmp_path / "profiles" / "owner" / ".alpi"
    tmp_path.mkdir(parents=True)
    monkeypatch.setattr(home, "_ROOT", tmp_path)
    calls, entered, release = peer
    sid = (await send("@bob first"))[-1]["session_id"]
    task = asyncio.create_task(send("@bob hold", sid))
    try:
        await asyncio.wait_for(entered.wait(), 3)
        assert (await read(sid))["in_flight"]
        for text in ("@bob conflict", "ordinary"):
            error, = await send(text, sid)
            assert error["event"] == "error" and error["code"] == "busy"
        assert (await send("@bob independent"))[-1]["event"] == "done"
    finally:
        release.set()
        await task
    with chat.claim_idle_session("default", sid) as claimed:
        assert claimed
        assert (await send("@bob conflict", sid))[0]["code"] == "busy"
    await send("@bob conflict", sid)
    assert calls == ["first", "hold", "independent", "conflict"]
    row = await read(sid)
    assert not row["in_flight"]
    assert [t["user"] for t in row["session"]["turns"]] == ["@bob first", "@bob hold", "@bob conflict"]
    assert sessions.session_owner(tmp_path, sid) == ("app", "dev")


@pytest.mark.asyncio
async def test_mention_releases_claim_on_error_and_cancellation(peer):
    _, entered, _ = peer
    sid = (await send("@bob first"))[-1]["session_id"]
    with pytest.raises(RuntimeError, match="peer failed"):
        await send("@bob fail", sid)
    task = asyncio.create_task(send("@bob hold", sid))
    await asyncio.wait_for(entered.wait(), 3)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert (await send("@bob retry", sid))[-1]["event"] == "done"


@pytest.mark.asyncio
async def test_cancel_during_save_keeps_claim_until_write_finishes(peer, monkeypatch):
    import threading
    from alpi.session import Session

    sid = (await send("@bob first"))[-1]["session_id"]
    entered, release = threading.Event(), threading.Event()
    original = Session.save

    def save(session):
        entered.set()
        assert release.wait(5)
        return original(session)

    monkeypatch.setattr(Session, "save", save)
    task = asyncio.create_task(send("@bob write", sid))
    try:
        assert await asyncio.to_thread(entered.wait, 3)
        task.cancel()
        await asyncio.sleep(0)
        task.cancel()
        assert (await read(sid))["in_flight"]
        assert (await send("@bob conflict", sid))[0]["code"] == "busy"
    finally:
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
    assert not (await read(sid))["in_flight"]


@pytest.mark.asyncio
@pytest.mark.parametrize("resume", [False, True])
async def test_failed_mention_save_preserves_answer(peer, monkeypatch, resume):
    from alpi.session import Session

    calls, _, _ = peer
    first = await send("@bob first")
    assert "not saved" not in first[-2]["text"]
    sid = first[-1]["session_id"] if resume else None
    before = await read(sid) if resume else None
    calls.clear()

    def fail(session):
        raise OSError("/private/path")

    monkeypatch.setattr(Session, "save", fail)
    frames = await send("@bob second", sid, rewrite_from_turn=0)
    delta, reply, error, done = frames[-4:]
    assert delta == {"event": "assistant_delta", "text": "pong"}
    assert reply["event"] == "reply" and reply["text"] == "pong"
    assert error["event"] == "error" and error["code"] == "save_failed"
    assert "not saved" in error["text"] and done["event"] == "done"
    assert "/private/path" not in str(frames)
    assert calls == ["second"]
    if resume:
        assert await read(sid) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("index", [0, 1, None])
async def test_edit_into_mention_keeps_only_local_prefix(peer, index):
    calls, _, _ = peer
    sid = (await send("@bob first"))[-1]["session_id"]
    for word in ("middle", "last"):
        await send("@bob " + word, sid)
    calls.clear()
    await send("@bob replacement", sid, rewrite_from_turn=index)
    assert calls == ["replacement"]
    row = await read(sid)
    assert [turn["user"] for turn in row["session"]["turns"]] == [
        *["@bob first", "@bob middle", "@bob last"][:index], "@bob replacement",
    ]


@pytest.mark.asyncio
async def test_edit_plain_message_into_mention(peer, monkeypatch):
    from alpi.engine import Engine

    def run(engine, text, **kwargs):
        engine.session.log_turn(user=text, assistant="ok", tools=[])

    monkeypatch.setattr(Engine, "run_turn", run)
    sid = (await send("ordinary"))[-1]["session_id"]
    await send("@bob replacement", sid, rewrite_from_turn=0)
    assert [turn["user"] for turn in (await read(sid))["session"]["turns"]] == ["@bob replacement"]


@pytest.mark.asyncio
@pytest.mark.parametrize("disconnect", ["assistant_delta", "tool_end", "stall", None])
async def test_peer_answer_survives_disconnect(peer, tmp_path, monkeypatch, disconnect):
    from alpi.host import activity

    sid = (await send("@bob first"))[-1]["session_id"]
    events, calls = [], []

    async def stream(home, peer_id, prompt, **kwargs):
        calls.append(prompt)
        yield {"kind": "chunk", "text": "par"}
        yield {"kind": "final", "text": "complete"}

    async def collect(frame):
        events.append(frame["event"])
        if disconnect == frame["event"]:
            raise BrokenPipeError()
        if disconnect == "stall" and frame["event"] == "assistant_delta":
            await asyncio.Event().wait()

    monkeypatch.setattr(mention, "execute_stream", stream)
    monkeypatch.setattr(chat, "SEND_FRAME_TIMEOUT_SECONDS", 0.1)
    params = {"profile": "default", "request_id": "drop", "session_id": sid, "text": "@bob next"}
    await asyncio.wait_for(chat._data_chat_send(params, None, collect), 3)
    assert calls == ["next"]
    order = ["tool_start", "assistant_delta", "tool_end", "reply", "done"]
    assert events == order[:{None: 5, "tool_end": 3}.get(disconnect, 2)]
    row = await read(sid)
    assert [turn["assistant"] for turn in row["session"]["turns"]] == ["pong", "complete"]
    assert not row["in_flight"]
    assert sessions.session_owner(tmp_path, sid) == ("app", "dev")
    assert ("default", f"mention:{sid}") not in activity._runs


@pytest.mark.asyncio
async def test_lost_socket_before_dispatch_does_not_contact_peer(peer):
    calls, _, _ = peer

    async def disconnected(frame):
        raise BrokenPipeError()

    params = {"profile": "default", "request_id": "closed", "text": "@bob next"}
    await chat._data_chat_send(params, None, disconnected)
    assert not calls


@pytest.mark.asyncio
@pytest.mark.parametrize("disconnect", ["before", "after", None])
async def test_cancel_pending_mention_checks_owner_and_closes_peer(peer, tmp_path, monkeypatch, disconnect):
    import json
    from alpi.host import activity, server

    sid = (await send("@bob first"))[-1]["session_id"]
    waiting, closed = asyncio.Event(), asyncio.Event()
    frames = []

    async def stream(*args, **kwargs):
        try:
            yield {"kind": "chunk", "text": "partial"}
            waiting.set()
            await asyncio.Event().wait()
        finally:
            closed.set()

    async def collect(frame):
        if (disconnect == "before" and frame["event"] == "assistant_delta") or (
            disconnect == "after" and closed.is_set()
        ):
            raise BrokenPipeError()
        frames.append(frame)

    monkeypatch.setattr(mention, "execute_stream", stream)
    srv = server.Server(tmp_path)
    chat.register(srv)
    params = {"profile": "default", "request_id": "stop", "session_id": sid, "text": "@bob wait"}
    task = asyncio.create_task(chat._data_chat_send(params, srv, collect))
    cancel = {"request_id": "stop"}
    try:
        await asyncio.wait_for(waiting.wait(), 3)
        for caller in (
            ConnectionContext("other", "dev", "remote", "member"),
            ConnectionContext("app", "sibling", "remote", "member", session_scope="device"),
            ConnectionContext("app", "dev", "remote", "member", profile_scope=("other",)),
        ):
            with use(caller):
                assert await chat._data_chat_cancel({**cancel, "profile": "other"}, srv) == {"cancelled": False}
        assert not closed.is_set()
        for text in ("@bob conflict", "ordinary"):
            duplicate = (await send(text, request_id="stop"))[-1]
            assert duplicate["code"] == "busy"
        replies = []

        async def receive(reply):
            replies.append(reply)

        auth = server.AuthMeta(True, "member", ["default"], "app", "dev", session_scope="device")
        body = {"id": 2, "method": "host.chat.cancel", "params": cancel}
        await srv._handle_request(json.dumps(body), receive, require_token=True, authenticated=auth)
        assert replies[0].get("result") == {"cancelled": True}, replies
        await asyncio.wait_for(task, 3)
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
    assert closed.is_set()
    if not disconnect:
        assert any(f["event"] == "interrupted" for f in frames)
    assert ("default", f"mention:{sid}") not in activity._runs
    assert not (await read(sid))["in_flight"]
    assert await chat._data_chat_cancel(cancel, srv) == {"cancelled": False}


@pytest.mark.asyncio
async def test_stop_after_final_does_not_discard_peer_answer(peer, monkeypatch):
    closing, release = asyncio.Event(), asyncio.Event()

    async def stream(*args, **kwargs):
        try:
            yield {"kind": "final", "text": "finished"}
        finally:
            closing.set()
            await release.wait()

    monkeypatch.setattr(mention, "execute_stream", stream)
    task = asyncio.create_task(send("@bob hello", request_id="late"))
    try:
        await asyncio.wait_for(closing.wait(), 3)
        result = await chat._data_chat_cancel({"request_id": "late"}, None)
    finally:
        release.set()
        frames = await task
    assert result == {"cancelled": False}
    assert frames[-2]["text"] == "finished"
    assert (await read(frames[-1]["session_id"]))["session"]["turns"][0]["assistant"] == "finished"


@pytest.mark.asyncio
@pytest.mark.parametrize("second", ["ordinary", "@bob other"])
async def test_two_connections_can_use_one_request_number(peer, monkeypatch, second):
    from alpi.engine import Engine, AgentEvent
    from alpi.host import activity

    _, entered, release = peer
    other = ConnectionContext("other", "dev2", "remote", "member")

    def run(engine, text, emit, **kwargs):
        engine.session.log_turn(user=text, assistant="answer", tools=[])
        emit(AgentEvent(kind="assistant_done", text="answer", final=True))

    monkeypatch.setattr(Engine, "run_turn", run)
    task = asyncio.create_task(send("@bob hold", request_id=1))
    try:
        await asyncio.wait_for(entered.wait(), 3)
        with use(other):
            result = await send(second, request_id=1)
            assert result[-1]["event"] == "done", result
            assert (await read(result[-1]["session_id"]))["session"]["turns"][0]["user"] == second
            assert await chat._data_chat_cancel({"request_id": 1}, None) == {"cancelled": False}
        assert any(row["connection_id"] == "app" for row in activity._runs.values())
        assert await chat._data_chat_cancel({"request_id": 1}, None) == {"cancelled": True}
    finally:
        release.set()
        frames = await task
    assert any(frame["event"] == "interrupted" for frame in frames)


@pytest.mark.asyncio
@pytest.mark.parametrize("resume", [False, True])
@pytest.mark.parametrize("partial", ["", "part"])
async def test_stopped_mention_is_saved_before_done(peer, tmp_path, monkeypatch, resume, partial):
    sid = (await send("@bob first"))[-1]["session_id"] if resume else None
    entered = asyncio.Event()
    calls = []

    async def stream(home, peer_id, prompt, **kwargs):
        calls.append(prompt)
        if prompt == "wait":
            if partial:
                yield {"kind": "chunk", "text": partial}
            entered.set()
            await asyncio.Event().wait()
        yield {"kind": "final", "text": "finished"}

    monkeypatch.setattr(mention, "execute_stream", stream)
    task = asyncio.create_task(send("@bob wait", sid, request_id="cancel-me"))
    await asyncio.wait_for(entered.wait(), 3)
    assert await chat._data_chat_cancel({"request_id": "cancel-me"}, None) == {"cancelled": True}
    frames = await asyncio.wait_for(task, 3)
    assert [f["event"] for f in frames[-2:]] == ["interrupted", "done"]
    saved_id = frames[-1]["session_id"]
    if resume:
        assert saved_id == sid
    else:
        assert frames[-3] == {"event": "session_start", "session_id": saved_id}
    turns = (await read(saved_id))["session"]["turns"]
    assert len(turns) == 1 + resume
    assert turns[-1]["interrupted"] and turns[-1]["user"] == "@bob wait"
    assert turns[-1]["assistant"] == partial
    assert sessions.session_owner(tmp_path, saved_id) == ("app", "dev")
    assert (await send("@bob next", saved_id))[-1]["session_id"] == saved_id
    assert calls == ["wait", "next"]
    assert len((await read(saved_id))["session"]["turns"]) == len(turns) + 1


@pytest.mark.asyncio
async def test_failed_stop_save_never_advertises_missing_session(peer, monkeypatch):
    from alpi.session import Session

    calls, entered, _ = peer

    def fail(session):
        raise OSError("/private/path")

    monkeypatch.setattr(Session, "save", fail)
    task = asyncio.create_task(send("@bob hold", request_id="save-stop"))
    await asyncio.wait_for(entered.wait(), 3)
    await chat._data_chat_cancel({"request_id": "save-stop"}, None)
    frames = await asyncio.wait_for(task, 3)
    assert any(frame.get("code") == "save_failed" for frame in frames)
    assert not any(frame.get("session_id") for frame in frames)
    assert "/private/path" not in str(frames)
    assert calls == ["hold"]
