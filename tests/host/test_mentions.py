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
                                    request_id=str(id(frames)), **options), None, collect)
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
    frames = await send("@bob second", sid)
    delta, reply, error, done = frames[-4:]
    assert delta == {"event": "assistant_delta", "text": "pong"}
    assert reply["event"] == "reply" and reply["text"] == "pong"
    assert error["event"] == "error" and error["code"] == "save_failed"
    assert "not saved" in error["text"] and done["event"] == "done"
    assert "/private/path" not in str(frames)
    assert calls == ["second"]
    if resume:
        assert await read(sid) == before
