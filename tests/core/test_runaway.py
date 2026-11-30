from __future__ import annotations

from alpi.runaway import LENGTH_NOTE, LINE_WINDOW, LOOP_NOTE, LoopGuard


def _feed(guard: LoopGuard, text: str, step: int = 7) -> bool:
    tripped = False
    for i in range(0, len(text), step):
        tripped = guard.feed(text[i:i + step]) or tripped
    return tripped


import random

import pytest

INTRO = "Con Addon no se puede devolver desde la extranet.\n\nFuentes: Payment gateway information\n"


def test_a_cycle_of_short_lines_trips_and_keeps_the_text_before_it() -> None:
    guard = LoopGuard()
    assert _feed(guard, INTRO + "Ok.\nEmit.\nWrite.\nFinal.\nGo.\n" * 40)
    assert guard.kept() == INTRO.rstrip() and guard.note() == LOOP_NOTE


@pytest.mark.parametrize("loop", [
    "Ok.\nEmit.\nWrite.\nFinal.\nGo.\nDone.\n" * 30,
    "I will now write the final answer.\nLet me produce it.\n" * 60,
    "Ok.\nOk!\nOK.\nok\n" * 40,
    "Producing… Writing… Producing… Writing… " * 120,
    "Let me write the answer now and then emit it. " * 60,
    "好的。" * 400,
])
def test_variants_of_a_loop_trip(loop: str) -> None:
    guard = LoopGuard()
    assert _feed(guard, INTRO + loop)
    assert guard.kept() == INTRO.rstrip()


def _labels(n: int) -> str:
    rnd = random.Random(7)
    return "".join(rnd.choice(("Sí.", "No.")) + "\n" for _ in range(n))


@pytest.mark.parametrize("reply", [
    _labels(100),
    "| Hotel | A | B |\n|---|---|---|\n" + "| | | |\n" * 80,
    ",,,\n" * 80,
    "- [ ]\n" * 80,
    ("0 " * 20 + "\n") * 20,
    "".join(" ".join("1" if i == j else "0" for j in range(20)) + "\n" for i in range(20)),
    "[" + ", ".join(["0"] * 400) + "]",
    "\n".join(f"- Paso {i}: abre la ficha {i} y revisa la tarifa" for i in range(200)) + "\n",
    "\n".join(f"Hotel {i}: Sí" for i in range(200)) + "\n",
])
def test_legitimate_replies_do_not_trip(reply: str) -> None:
    guard = LoopGuard()
    assert not _feed(guard, reply), guard.kept()[-80:]


def test_one_line_repeated_needs_a_longer_run() -> None:
    guard = LoopGuard()
    assert not _feed(guard, "Intro.\n" + "Sí.\n" * 100)
    assert _feed(guard, "Sí.\n" * 40)
    assert guard.kept() == "Intro."


def test_a_reply_past_the_character_cap_is_cut_with_the_length_note() -> None:
    guard = LoopGuard(max_chars=1000)
    assert _feed(guard, "palabra distinta " + " ".join(f"w{i}" for i in range(400)))
    assert len(guard.kept()) <= 1000 and guard.note() == LENGTH_NOTE


def test_after_tripping_later_text_is_ignored() -> None:
    guard = LoopGuard()
    _feed(guard, "Hola.\n" + "Go.\nNow.\n" * (LINE_WINDOW + 5))
    kept = guard.kept()
    assert guard.feed("más texto que no debe quedar\n")
    assert guard.kept() == kept == "Hola."


def test_stream_stops_the_provider_when_asked_and_estimates_the_cost(monkeypatch) -> None:
    from types import SimpleNamespace as NS

    import alpi.llm as llm

    pulled = {"n": 0}

    def provider(_kw):
        def gen():
            while pulled["n"] < 200:
                pulled["n"] += 1
                yield NS(choices=[NS(delta=NS(content="Go.\n", reasoning_content=None, reasoning=None, tool_calls=None),
                                     finish_reason=None)], usage=None)
        return gen()

    monkeypatch.setattr(llm, "_completion_silenced", provider)
    monkeypatch.setattr(llm, "_openrouter_pricing", lambda: {"vendor/m": (1e-6, 2e-6)})
    seen = {"n": 0}

    def stop() -> bool:
        seen["n"] += 1
        return seen["n"] >= 10

    rt = NS(first_byte_timeout_s=0, stream_idle_timeout_s=0, stream_max_duration_s=0, max_retries=0, retry_backoff_s=0)
    out = list(llm.stream(model="openrouter/vendor/m", messages=[{"role": "user", "content": "hola"}], rt=rt, stop_when=stop))
    final = out[-1]
    assert final["final"] and final["finish_reason"] == "stopped" and final["tool_calls"] == []
    assert final["cost_source"] == "estimate" and final["output_tokens"] == 10 and final["cost_usd"] > 0
    assert pulled["n"] <= 12


def test_a_runaway_turn_keeps_the_answer_says_it_was_cut_and_stops_the_stream(monkeypatch, tmp_path) -> None:
    from alpi.config import Config, ToolsConfig
    from alpi.engine import Engine

    home = tmp_path / "h"
    home.mkdir()
    monkeypatch.setattr("alpi.engine._maybe_load_mcps", lambda _cfg: [])
    monkeypatch.setattr(Engine, "_build_system_prompt", lambda self: "you are alpi")
    monkeypatch.setattr("alpi.ctx_window.resolve", lambda _h, _c, _m: 400_000)
    monkeypatch.setattr("alpi.ledger.check", lambda *a, **kw: None)
    monkeypatch.setattr("alpi.ledger.record", lambda *a, **kw: None)
    sent = {"n": 0, "stopped": False}

    def fake_stream(messages, tools, stop_when=None, **kwargs):
        yield {"text_delta": "Con Addon no se puede devolver desde la extranet.\n\n"}
        while sent["n"] < 5000:
            sent["n"] += 1
            yield {"text_delta": ("Ok.", "Emit.", "Write.", "Final.", "Go.")[sent["n"] % 5] + "\n"}
            if stop_when and stop_when():
                sent["stopped"] = True
                break
        yield {"final": True, "tool_calls": [], "input_tokens": 10, "output_tokens": 5, "cost_usd": 0.0,
               "finish_reason": "stopped"}

    monkeypatch.setattr("alpi.llm.stream", fake_stream)
    engine = Engine(home=home, cfg=Config(home=home, model="gpt-5.4-mini", tools=ToolsConfig(max_steps_per_turn=4), raw={}))
    events = []
    engine.run_turn("¿se puede devolver con Addon?", emit=events.append)
    expected = "Con Addon no se puede devolver desde la extranet.\n\n[reply cut: the model started repeating itself]"
    done = [e for e in events if e.kind == "assistant_done" and e.final]
    assert done and done[-1].text == expected
    assert engine.session.messages[-1]["content"] == expected
    assert sent["stopped"] and sent["n"] < 100
    deltas = "".join(e.text for e in events if e.kind == "assistant_delta")
    assert deltas.endswith("[reply cut: the model started repeating itself]")


def test_a_reply_cut_at_the_output_limit_says_so(monkeypatch, tmp_path) -> None:
    from alpi.config import Config, ToolsConfig
    from alpi.engine import Engine

    home = tmp_path / "h"
    home.mkdir()
    monkeypatch.setattr("alpi.engine._maybe_load_mcps", lambda _cfg: [])
    monkeypatch.setattr(Engine, "_build_system_prompt", lambda self: "you are alpi")
    monkeypatch.setattr("alpi.ctx_window.resolve", lambda _h, _c, _m: 400_000)
    monkeypatch.setattr("alpi.ledger.check", lambda *a, **kw: None)
    monkeypatch.setattr("alpi.ledger.record", lambda *a, **kw: None)

    def fake_stream(messages, tools, **kwargs):
        yield {"text_delta": "Primera parte de un documento largo"}
        yield {"final": True, "tool_calls": [], "input_tokens": 10, "output_tokens": 5, "cost_usd": 0.0,
               "finish_reason": "length"}

    monkeypatch.setattr("alpi.llm.stream", fake_stream)
    engine = Engine(home=home, cfg=Config(home=home, model="gpt-5.4-mini", tools=ToolsConfig(max_steps_per_turn=4), raw={}))
    events = []
    engine.run_turn("escribe", emit=events.append)
    done = [e for e in events if e.kind == "assistant_done" and e.final]
    assert done[-1].text == "Primera parte de un documento largo\n\n[reply cut: it reached the output limit]"


def test_the_output_cap_is_sent_only_when_configured(monkeypatch) -> None:
    from types import SimpleNamespace as NS

    import alpi.llm as llm

    sent = []
    monkeypatch.setattr(llm, "_completion_silenced", lambda kw: (sent.append(kw), iter([]))[1])
    monkeypatch.setattr(llm, "_compute_cost_detail", lambda *a, **k: (0.0, "none"))
    base = dict(first_byte_timeout_s=0, stream_idle_timeout_s=0, stream_max_duration_s=0, max_retries=0, retry_backoff_s=0)
    list(llm.stream(model="openai/gpt-x", messages=[], rt=NS(**base)))
    list(llm.stream(model="openai/gpt-x", messages=[], rt=NS(**base, max_output_tokens=8000)))
    assert "max_tokens" not in sent[0]
    assert sent[1]["max_tokens"] == 8000


@pytest.mark.integration
@pytest.mark.parametrize("model", ["openai/m", "openrouter/vendor/m", "deepseek/m"])
def test_stopping_a_real_stream_closes_the_provider_connection(model: str, monkeypatch) -> None:
    import json
    import threading
    import time
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from types import SimpleNamespace as NS

    import alpi.llm as llm

    state = {"sent": 0, "closed": False}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_a):
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers.get("content-length") or 0))
            self.send_response(200)
            self.send_header("content-type", "text/event-stream")
            self.send_header("transfer-encoding", "chunked")
            self.end_headers()
            try:
                while state["sent"] < 5000:
                    state["sent"] += 1
                    body = {"id": "x", "object": "chat.completion.chunk", "created": 0, "model": "m",
                            "choices": [{"index": 0, "delta": {"content": ("Go.\n", "Now.\n")[state["sent"] % 2]}, "finish_reason": None}]}
                    data = f"data: {json.dumps(body)}\n\n".encode()
                    self.wfile.write(f"{len(data):x}\r\n".encode() + data + b"\r\n")
                    self.wfile.flush()
                    time.sleep(0.005)
            except (BrokenPipeError, ConnectionResetError):
                state["closed"] = True

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        guard = LoopGuard()
        rt = NS(first_byte_timeout_s=10, stream_idle_timeout_s=10, stream_max_duration_s=60, max_retries=0, retry_backoff_s=0)
        monkeypatch.setenv("OPENROUTER_API_KEY", "k")
        monkeypatch.setenv("DEEPSEEK_API_KEY", "k")
        for chunk in llm.stream(model=model, messages=[{"role": "user", "content": "hi"}],
                                api_base=f"http://127.0.0.1:{server.server_address[1]}/v1", api_key="k",
                                rt=rt, stop_when=lambda: guard.tripped):
            if chunk.get("final"):
                assert chunk["finish_reason"] == "stopped"
                break
            guard.feed(chunk.get("text_delta") or "")
        at_stop = state["sent"]
        for _ in range(40):
            if state["closed"]:
                break
            time.sleep(0.05)
        assert state["closed"], f"still streaming: {at_stop} → {state['sent']}"
        assert state["sent"] - at_stop < 50
    finally:
        server.shutdown()
        server.server_close()


def _guarded_engine(monkeypatch, tmp_path, fake_stream, **runtime):
    from alpi.config import Config, RuntimeConfig, ToolsConfig
    from alpi.engine import Engine

    home = tmp_path / "h"
    home.mkdir()
    monkeypatch.setattr("alpi.engine._maybe_load_mcps", lambda _cfg: [])
    monkeypatch.setattr(Engine, "_build_system_prompt", lambda self: "you are alpi")
    monkeypatch.setattr("alpi.ctx_window.resolve", lambda _h, _c, _m: 400_000)
    monkeypatch.setattr("alpi.ledger.check", lambda *a, **kw: None)
    monkeypatch.setattr("alpi.ledger.record", lambda *a, **kw: None)
    monkeypatch.setattr("alpi.llm.stream", fake_stream)
    cfg = Config(home=home, model="gpt-5.4-mini", tools=ToolsConfig(max_steps_per_turn=4), runtime=RuntimeConfig(**runtime), raw={})
    return Engine(home=home, cfg=cfg)


def _final(**over):
    return {"final": True, "tool_calls": [], "input_tokens": 10, "output_tokens": 5, "cost_usd": 0.0, **over}


def test_a_loop_from_the_first_character_falls_back_to_the_empty_reply_retry(monkeypatch, tmp_path) -> None:
    calls = {"n": 0}

    def fake_stream(messages, tools, stop_when=None, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            for _ in range(500):
                yield {"text_delta": "Go.\nNow.\n"}
                if stop_when and stop_when():
                    break
            yield _final(finish_reason="stopped")
        else:
            yield {"text_delta": "Respuesta buena."}
            yield _final()

    engine = _guarded_engine(monkeypatch, tmp_path, fake_stream)
    events = []
    engine.run_turn("hola", emit=events.append)
    assert calls["n"] == 2
    assert [e.text for e in events if e.kind == "assistant_done" and e.final] == ["Respuesta buena."]


def test_an_empty_reply_cut_at_the_limit_gets_no_note_and_is_retried(monkeypatch, tmp_path) -> None:
    calls = {"n": 0}

    def fake_stream(messages, tools, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            yield {"reasoning_delta": "pensando mucho"}
            yield _final(finish_reason="length")
        else:
            yield {"text_delta": "Ya."}
            yield _final()

    engine = _guarded_engine(monkeypatch, tmp_path, fake_stream)
    events = []
    engine.run_turn("hola", emit=events.append)
    assert calls["n"] == 2
    assert [e.text for e in events if e.kind == "assistant_done" and e.final] == ["Ya."]


def test_a_retried_attempt_starts_with_a_fresh_guard(monkeypatch, tmp_path) -> None:
    def fake_stream(messages, tools, stop_when=None, **kwargs):
        for _ in range(40):
            yield {"text_delta": "Go.\nNow.\n"}
        yield {"retry_reset": True}
        yield {"text_delta": "Respuesta limpia.\n"}
        for _ in range(20):
            yield {"text_delta": "Go.\nNow.\n"}
        yield _final()

    engine = _guarded_engine(monkeypatch, tmp_path, fake_stream)
    events = []
    engine.run_turn("hola", emit=events.append)
    done = [e.text for e in events if e.kind == "assistant_done" and e.final]
    assert done and done[-1].startswith("Respuesta limpia.") and "[reply cut" not in done[-1]


def test_a_reasoning_loop_stops_the_call(monkeypatch, tmp_path) -> None:
    seen = {"stopped": False, "n": 0}

    def fake_stream(messages, tools, stop_when=None, **kwargs):
        seen["n"] += 1
        if seen["n"] == 1:
            for _ in range(500):
                yield {"reasoning_delta": "Producing. Writing. "}
                if stop_when and stop_when():
                    seen["stopped"] = True
                    break
            yield _final(finish_reason="stopped")
        else:
            yield {"text_delta": "Hecho."}
            yield _final()

    engine = _guarded_engine(monkeypatch, tmp_path, fake_stream)
    events = []
    engine.run_turn("hola", emit=events.append)
    assert seen["stopped"]
    assert sum(len(e.text) for e in events if e.kind == "reasoning_delta") < 20 * 400


def test_the_reply_character_cap_is_configurable(monkeypatch, tmp_path) -> None:
    def fake_stream(messages, tools, stop_when=None, **kwargs):
        for i in range(400):
            yield {"text_delta": f"palabra{i} "}
            if stop_when and stop_when():
                break
        yield _final(finish_reason="stopped")

    engine = _guarded_engine(monkeypatch, tmp_path, fake_stream, max_reply_chars=500)
    events = []
    engine.run_turn("escribe", emit=events.append)
    done = [e.text for e in events if e.kind == "assistant_done" and e.final][-1]
    assert done.endswith("[reply cut: it reached the output limit]") and len(done) < 600


def test_runtime_output_limits_load_and_save(tmp_path) -> None:
    from alpi import config as cfg_mod

    home = tmp_path / "h"
    home.mkdir()
    (home / "config.yaml").write_text("model: openai/gpt-x\nruntime:\n  max_output_tokens: 9000\n  max_reply_chars: 1234\n")
    cfg = cfg_mod.load(home)
    assert (cfg.runtime.max_output_tokens, cfg.runtime.max_reply_chars) == (9000, 1234)
    assert cfg_mod.RuntimeConfig().max_reply_chars == 80000


@pytest.mark.parametrize("reply", [
    "No data available\n" * 30,
    "<span>Item</span>\n" * 70,
    "| N/A | N/A | N/A |\n" * 30,
])
def test_one_line_repeated_fewer_than_120_times_does_not_trip_on_characters(reply: str) -> None:
    guard = LoopGuard()
    assert not _feed(guard, reply)


def test_the_cost_estimate_counts_an_image_as_a_fixed_part() -> None:
    import alpi.llm as llm

    image = {"type": "image_url", "image_url": {"url": "data:image/png;base64," + "A" * 3_000_000}}
    final = llm._stopped_final("gpt-x", [{"role": "user", "content": [{"type": "text", "text": "mira"}, image]}], 400, None)
    assert final["input_tokens"] < 2000 and final["output_tokens"] == 100


def test_litellm_repetition_error_becomes_a_stop(monkeypatch) -> None:
    from types import SimpleNamespace as NS

    import alpi.llm as llm

    def provider(_kw):
        def gen():
            yield NS(choices=[NS(delta=NS(content="Respuesta.\n", reasoning_content=None, reasoning=None, tool_calls=None),
                                 finish_reason=None)], usage=None)
            raise RuntimeError("The model is repeating the same chunk = Go.")
        return gen()

    monkeypatch.setattr(llm, "_completion_silenced", provider)
    rt = NS(first_byte_timeout_s=0, stream_idle_timeout_s=0, stream_max_duration_s=0, max_retries=0, retry_backoff_s=0)
    out = list(llm.stream(model="openai/m", messages=[], rt=rt, stop_when=lambda: False))
    assert out[-1]["final"] and out[-1]["finish_reason"] == "repetition" and out[-1]["repeated_chunk"] == "Go"
    assert out[0]["text_delta"] == "Respuesta.\n"


def test_a_loop_from_the_first_character_twice_delivers_the_note(monkeypatch, tmp_path) -> None:
    def fake_stream(messages, tools, stop_when=None, **kwargs):
        for _ in range(600):
            yield {"text_delta": "hola "}
            if stop_when and stop_when():
                break
        yield _final(finish_reason="stopped")

    engine = _guarded_engine(monkeypatch, tmp_path, fake_stream)
    events = []
    engine.run_turn("repite hola", emit=events.append)
    assert [e.text for e in events if e.kind == "assistant_done" and e.final] == [LOOP_NOTE]


def test_a_litellm_repetition_stop_cuts_the_repeated_lines_in_the_reply(monkeypatch, tmp_path) -> None:
    from types import SimpleNamespace as NS

    import alpi.llm as llm
    from alpi.config import Config, ToolsConfig
    from alpi.engine import Engine

    def provider(_kw):
        def gen():
            yield NS(choices=[NS(delta=NS(content="Respuesta correcta.\n", reasoning_content=None, reasoning=None,
                                          tool_calls=None), finish_reason=None)], usage=None)
            for _ in range(100):
                yield NS(choices=[NS(delta=NS(content="Go.\n", reasoning_content=None, reasoning=None, tool_calls=None),
                                     finish_reason=None)], usage=None)
            raise RuntimeError("litellm.InternalServerError: The model is repeating the same chunk = Go.\n.")
        return gen()

    home = tmp_path / "h"
    home.mkdir()
    monkeypatch.setattr(llm, "_completion_silenced", provider)
    monkeypatch.setattr("alpi.engine._maybe_load_mcps", lambda _cfg: [])
    monkeypatch.setattr(Engine, "_build_system_prompt", lambda self: "you are alpi")
    monkeypatch.setattr("alpi.ctx_window.resolve", lambda _h, _c, _m: 400_000)
    monkeypatch.setattr("alpi.ledger.check", lambda *a, **kw: None)
    monkeypatch.setattr("alpi.ledger.record", lambda *a, **kw: None)
    engine = Engine(home=home, cfg=Config(home=home, model="openai/m", tools=ToolsConfig(max_steps_per_turn=4), raw={}))
    events = []
    engine.run_turn("hola", emit=events.append)
    done = [e.text for e in events if e.kind == "assistant_done" and e.final]
    assert done == [f"Respuesta correcta.\n\n{LOOP_NOTE}"]
    assert not [e for e in events if e.kind == "error"]
