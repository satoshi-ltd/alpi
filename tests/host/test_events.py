"""Tests for ``host.events.subscribe``."""

from __future__ import annotations

import asyncio
import json
import shutil
import tempfile
from pathlib import Path

import pytest

from alpi.host import server as host_server
from alpi.alp.keys import load_or_generate
from alpi.host import events as data_events


@pytest.fixture
def short_tmp() -> Path:
    d = Path(tempfile.mkdtemp(prefix="alp-events-", dir="/tmp"))
    try:
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_emit_with_no_subscribers_is_noop(short_tmp: Path) -> None:
    data_events.emit("session_changed", {"id": "x"})


@pytest.mark.asyncio
async def test_subscribe_receives_emitted_events(short_tmp: Path) -> None:
    home = short_tmp / "h"
    home.mkdir()
    load_or_generate(home)

    srv = host_server.Server(home=home)
    data_events.register(srv)
    await srv.start()

    try:
        reader, writer = await asyncio.open_unix_connection(str(srv.socket_path()))
        writer.write(
            (json.dumps({"id": "r", "method": "host.events.subscribe"}) + "\n").encode()
        )
        await writer.drain()

        first = json.loads(await reader.readline())
        assert first["event"] == "subscribed"

        data_events.emit("session_changed", {"id": "abc"})

        second = json.loads(await asyncio.wait_for(reader.readline(), timeout=2.0))
        assert second["event"] == "session_changed"
        assert second["data"] == {"id": "abc"}

        writer.close()
        await writer.wait_closed()
    finally:
        await srv.stop()


@pytest.mark.asyncio
async def test_subscribe_filters_by_kinds(short_tmp: Path) -> None:
    home = short_tmp / "h"
    home.mkdir()
    load_or_generate(home)

    srv = host_server.Server(home=home)
    data_events.register(srv)
    await srv.start()

    try:
        reader, writer = await asyncio.open_unix_connection(str(srv.socket_path()))
        writer.write((json.dumps({
            "id": "r",
            "method": "host.events.subscribe",
            "params": {"kinds": ["workgroup_message"]},
        }) + "\n").encode())
        await writer.drain()

        first = json.loads(await reader.readline())
        assert first["event"] == "subscribed"

        data_events.emit("session_changed", {"id": "ignored"})
        data_events.emit("workgroup_message", {"id": "kept"})

        line = await asyncio.wait_for(reader.readline(), timeout=2.0)
        frame = json.loads(line)
        assert frame["event"] == "workgroup_message"
        assert frame["data"]["id"] == "kept"

        writer.close()
        await writer.wait_closed()
    finally:
        await srv.stop()


@pytest.mark.asyncio
async def test_idle_subscriber_receives_keepalive_ping(
    short_tmp: Path, monkeypatch,
) -> None:
    monkeypatch.setattr(data_events, "PING_PERIOD_S", 0.05)
    home = short_tmp / "h"
    home.mkdir()
    load_or_generate(home)

    srv = host_server.Server(home=home)
    data_events.register(srv)
    await srv.start()

    try:
        reader, writer = await asyncio.open_unix_connection(str(srv.socket_path()))
        writer.write(
            (json.dumps({"id": "r", "method": "host.events.subscribe"}) + "\n").encode()
        )
        await writer.drain()

        first = json.loads(await reader.readline())
        assert first["event"] == "subscribed"

        ping = json.loads(await asyncio.wait_for(reader.readline(), timeout=2.0))
        assert ping["event"] == "ping"

        data_events.emit("session_changed", {"id": "after-ping"})
        nxt = json.loads(await asyncio.wait_for(reader.readline(), timeout=2.0))
        while nxt["event"] == "ping":
            nxt = json.loads(await asyncio.wait_for(reader.readline(), timeout=2.0))
        assert nxt["event"] == "session_changed"

        writer.close()
        await writer.wait_closed()
    finally:
        await srv.stop()


@pytest.mark.asyncio
async def test_a_subscriber_that_overflows_is_told_to_subscribe_again(monkeypatch) -> None:
    assert data_events.SUBSCRIBER_QUEUE_MAX < data_events.HISTORY_MAX
    monkeypatch.setattr(data_events, "SUBSCRIBER_QUEUE_MAX", 4)
    sent: list[dict] = []
    reading = asyncio.Event()

    async def slow_reader(frame: dict) -> None:
        sent.append(frame)
        if frame.get("event") == "probe":
            await reading.wait()

    feed = asyncio.create_task(data_events._subscribe_handler({}, None, slow_reader))
    await asyncio.wait_for(_until(lambda: bool(sent)), timeout=2)
    data_events.emit("probe", {"n": 0}, history=False)
    await asyncio.wait_for(_until(lambda: len(sent) == 2), timeout=2)
    for n in range(1, 12):
        data_events.emit("probe", {"n": n}, history=False)
    await asyncio.sleep(0.05)
    reading.set()

    with pytest.raises(host_server.HandlerError) as ended:
        await asyncio.wait_for(feed, timeout=2)
    assert ended.value.code == data_events.SUBSCRIBER_OVERFLOW and ended.value.message == "subscriber-overflow"
    delivered = [frame["data"]["n"] for frame in sent if frame.get("event") == "probe"]
    assert delivered and delivered == sorted(delivered) and len(delivered) < 12
    assert not data_events._subscribers


async def _until(reached) -> None:
    while not reached():
        await asyncio.sleep(0.01)


@pytest.mark.asyncio
async def test_the_overflow_reaches_a_client_as_an_error_frame(short_tmp: Path, monkeypatch) -> None:
    home = short_tmp / "h"
    home.mkdir()
    load_or_generate(home)
    monkeypatch.setattr(data_events, "SUBSCRIBER_QUEUE_MAX", 2)
    srv = host_server.Server(home=home)
    data_events.register(srv)
    await srv.start()
    try:
        reader, writer = await asyncio.open_unix_connection(str(srv.socket_path()))
        writer.write((json.dumps({"id": "s", "method": "host.events.subscribe", "params": {}}) + "\n").encode())
        await writer.drain()
        assert json.loads(await asyncio.wait_for(reader.readline(), timeout=2))["event"] == "subscribed"
        for n in range(400):
            data_events.emit("probe", {"n": n, "pad": "x" * 2000}, history=False)
        frames = []
        while True:
            line = await asyncio.wait_for(reader.readline(), timeout=5)
            if not line:
                break
            frames.append(json.loads(line))
        assert frames[-1]["error"]["message"] == "subscriber-overflow" and frames[-1]["id"] == "s"
        writer.close()
    finally:
        await srv.stop()


def test_the_clients_backfill_as_much_as_the_daemon_keeps() -> None:
    import re

    repo = Path(__file__).resolve().parents[2]
    desktop = int(re.search(r"BACKFILL_LIMIT: u64 = (\d+);", (repo / "desktop/src-tauri/src/event_dispatch.rs").read_text()).group(1))
    mobile = int(re.search(r"BACKFILL_LIMIT = (\d+)", (repo / "mobile/src/hooks/useEvents.jsx").read_text()).group(1))

    assert desktop >= data_events.HISTORY_MAX and mobile >= data_events.HISTORY_MAX
    assert "BACKFILL_LIMIT" in (repo / "desktop/src-tauri/src/lib.rs").read_text()
