from __future__ import annotations

import base64
import shutil
import tempfile
from pathlib import Path

import pytest
from click.testing import CliRunner

from alpi.host import server as host_server
from alpi.host import transcribe
from alpi.tools import stt


@pytest.fixture
def home(monkeypatch):
    d = Path(tempfile.mkdtemp(prefix="alp-tr-", dir="/tmp"))
    from alpi import home as home_mod
    monkeypatch.setattr(home_mod, "_ROOT", d)
    monkeypatch.setattr(home_mod, "home_for", lambda profile: d)
    try:
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _server(home: Path) -> host_server.Server:
    srv = host_server.Server(home=home)
    transcribe.register(srv)
    return srv


async def _call(srv, method, params):
    return await srv._dispatch({"id": "r", "method": method, "params": params})


@pytest.mark.asyncio
async def test_status_says_whether_the_daemon_can_transcribe(home, monkeypatch) -> None:
    srv = _server(home)
    monkeypatch.setattr(stt.Stt, "check", classmethod(lambda cls: (False, "faster-whisper not installed")))
    assert (await _call(srv, "host.transcribe.status", {"profile": "default"}))["result"] == {"available": False, "reason": "faster-whisper not installed"}
    monkeypatch.setattr(stt.Stt, "check", classmethod(lambda cls: (True, "")))
    assert (await _call(srv, "host.transcribe.status", {"profile": "default"}))["result"] == {"available": True, "reason": ""}


@pytest.mark.asyncio
async def test_transcribes_the_recording_with_the_profile_model_and_leaves_no_audio_behind(home, monkeypatch) -> None:
    srv = _server(home)
    monkeypatch.setattr(stt.Stt, "check", classmethod(lambda cls: (True, "")))
    seen = {}

    def fake(path, model, language, timeout=600):
        seen.update(path=path, model=model, language=language, existed=path.exists(), suffix=path.suffix, timeout=timeout)
        return {"text": " book the lab ", "language": "en"}, ""

    monkeypatch.setattr(stt, "_transcribe", fake)
    data = base64.b64encode(b"\x1a\x45\xdf\xa3 fake webm").decode()
    resp = await _call(srv, "host.transcribe", {"profile": "default", "mime": "audio/webm;codecs=opus", "data_base64": data})
    assert resp["result"] == {"text": "book the lab", "language": "en"}
    assert seen["existed"] and seen["suffix"] == ".webm" and seen["model"] == "base"
    assert seen["timeout"] == transcribe.WORKER_TIMEOUT_S < 360
    assert not seen["path"].parent.exists()
    assert not str(seen["path"]).startswith(str(home))


@pytest.mark.asyncio
async def test_refuses_bad_input_before_touching_the_model(home, monkeypatch) -> None:
    srv = _server(home)
    monkeypatch.setattr(stt.Stt, "check", classmethod(lambda cls: (True, "")))
    monkeypatch.setattr(stt, "_transcribe", lambda *a: pytest.fail("model must not run"))
    ok_audio = base64.b64encode(b"x").decode()
    for params in (
        {"mime": "image/png", "data_base64": ok_audio},
        {"mime": "audio/webm", "data_base64": "not base64!!"},
        {"mime": "audio/webm", "data_base64": ""},
        {"mime": "audio/webm", "data_base64": "A" * (transcribe.MAX_AUDIO_BYTES // 3 * 4 + 12)},
    ):
        resp = await _call(srv, "host.transcribe", {"profile": "default", **params})
        assert resp["error"]["code"] == -32602, params


@pytest.mark.asyncio
async def test_reports_an_unavailable_engine_and_a_failed_run(home, monkeypatch) -> None:
    srv = _server(home)
    data = base64.b64encode(b"x").decode()
    monkeypatch.setattr(stt.Stt, "check", classmethod(lambda cls: (False, "faster-whisper not installed")))
    assert (await _call(srv, "host.transcribe", {"profile": "default", "mime": "audio/mp4", "data_base64": data}))["error"]["code"] == -32010
    monkeypatch.setattr(stt.Stt, "check", classmethod(lambda cls: (True, "")))
    seen = {}

    def crash(path, *a, **k):
        seen["path"] = path
        return None, f"cannot decode {path}"

    monkeypatch.setattr(stt, "_transcribe", crash)
    resp = await _call(srv, "host.transcribe", {"profile": "default", "mime": "audio/mp4", "data_base64": data})
    assert resp["error"]["code"] == -32011
    assert resp["error"]["data"]["detail"] == "cannot decode <audio>/audio.m4a"
    assert not seen["path"].parent.exists()


@pytest.mark.asyncio
async def test_answers_busy_instead_of_queueing_and_holds_the_slot_until_a_cancelled_run_really_ends(home, monkeypatch) -> None:
    import asyncio
    import threading

    srv = _server(home)
    monkeypatch.setattr(stt.Stt, "check", classmethod(lambda cls: (True, "")))
    gate = threading.Event()
    started = threading.Event()

    def slow(path, *a, **k):
        started.set()
        gate.wait(5)
        return {"text": "late", "language": "en"}, ""

    monkeypatch.setattr(stt, "_transcribe", slow)
    data = base64.b64encode(b"x").decode()
    params = {"profile": "default", "mime": "audio/mp4", "data_base64": data}
    first = asyncio.ensure_future(_call(srv, "host.transcribe", params))
    await asyncio.to_thread(started.wait, 5)
    assert (await _call(srv, "host.transcribe", params))["error"]["code"] == -32012
    first.cancel()
    await asyncio.sleep(0)
    assert (await _call(srv, "host.transcribe", params))["error"]["code"] == -32012
    gate.set()
    for _ in range(100):
        if not transcribe._BUSY.locked():
            break
        await asyncio.sleep(0.01)
    assert not transcribe._BUSY.locked()


def test_console_transcribes_a_file(home, monkeypatch, tmp_path) -> None:
    from alpi import cli
    monkeypatch.delenv("ALPI_HOME", raising=False)
    monkeypatch.delenv("ALPI_PROFILE", raising=False)
    monkeypatch.setattr(stt.Stt, "check", classmethod(lambda cls: (True, "")))
    monkeypatch.setattr(stt, "_transcribe", lambda path, model, language, timeout=600: ({"text": "hola", "language": "es"}, ""))
    audio = tmp_path / "note.m4a"
    audio.write_bytes(b"x")
    res = CliRunner().invoke(cli.main, ["transcribe", str(audio)])
    assert res.exit_code == 0, res.output
    assert res.output.strip() == "hola"


def test_pyav_stays_below_the_release_that_breaks_faster_whisper_decoding():
    import tomllib
    from packaging.requirements import Requirement
    from packaging.version import Version

    root = Path(__file__).resolve().parents[2]
    deps = tomllib.loads((root / "pyproject.toml").read_text())["project"]["dependencies"]
    av = next(Requirement(d) for d in deps if Requirement(d).name == "av")
    assert Version("17.0.1") in av.specifier
    assert Version("19.0.0") not in av.specifier
