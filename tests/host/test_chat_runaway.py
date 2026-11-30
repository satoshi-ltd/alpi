from __future__ import annotations

import asyncio
import json
import shutil
import tempfile
from pathlib import Path

import pytest

from alpi.alp.keys import load_or_generate
from alpi.host import handlers as data_handlers
from alpi.host import server as host_server

ANSWER = "Con Addon no se puede devolver desde la extranet."
CUT = f"{ANSWER}\n\n[reply cut: the model started repeating itself]"


@pytest.fixture
def short_tmp() -> Path:
    d = Path(tempfile.mkdtemp(prefix="alp-runaway-", dir="/tmp"))
    try:
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)


@pytest.mark.integration
@pytest.mark.asyncio
async def test_a_looping_provider_reaches_the_host_stream_as_the_cut_reply(monkeypatch, short_tmp: Path) -> None:
    from alpi import config as cfg_mod
    from alpi.engine import Engine
    from alpi.host import chat as dc

    home = short_tmp / "h"
    home.mkdir()
    load_or_generate(home)
    sent = {"n": 0}

    def fake_stream(messages, tools, stop_when=None, **kwargs):
        yield {"text_delta": ANSWER + "\n\n"}
        while sent["n"] < 20000:
            sent["n"] += 1
            yield {"text_delta": ("Ok.\n", "Emit.\n", "Write.\n", "Final.\n", "Go.\n")[sent["n"] % 5]}
            if stop_when and stop_when():
                break
        yield {"final": True, "tool_calls": [], "input_tokens": 10, "output_tokens": 5, "cost_usd": 0.0,
               "finish_reason": "stopped"}

    monkeypatch.setattr("alpi.llm.stream", fake_stream)
    monkeypatch.setattr("alpi.engine._maybe_load_mcps", lambda _cfg: [])
    monkeypatch.setattr(Engine, "_build_system_prompt", lambda self: "you are alpi")
    monkeypatch.setattr("alpi.ctx_window.resolve", lambda _h, _c, _m: 400_000)
    monkeypatch.setattr("alpi.ledger.check", lambda *a, **kw: None)
    monkeypatch.setattr("alpi.ledger.record", lambda *a, **kw: None)
    monkeypatch.setattr(cfg_mod, "load", lambda h: cfg_mod.Config(home=h, model="gpt-5.4-mini", raw={}))
    monkeypatch.setattr(dc, "_resolve_home", lambda profile: home)
    srv = host_server.Server(home=home)
    data_handlers.register(srv)
    dc.register(srv)
    await srv.start()
    try:
        reader, writer = await asyncio.open_unix_connection(str(srv.socket_path()))
        writer.write((json.dumps({"id": "req", "method": "host.chat.send",
                                  "params": {"profile": "default", "text": "¿devolución con Addon?", "request_id": "req"}}) + "\n").encode())
        await writer.drain()
        frames = []
        while True:
            line = await asyncio.wait_for(reader.readline(), timeout=30)
            if not line:
                break
            frames.append(json.loads(line))
            if frames[-1].get("event") == "done":
                break
        writer.close()
        await writer.wait_closed()
    finally:
        await srv.stop()
    replies = [f for f in frames if f.get("event") == "reply"]
    assert replies and replies[-1]["text"] == CUT
    assert sent["n"] < 200
    deltas = "".join(f["text"] for f in frames if f.get("event") == "assistant_delta")
    assert deltas.endswith("[reply cut: the model started repeating itself]")
