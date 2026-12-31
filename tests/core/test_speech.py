from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import subprocess
import sys
import wave
from pathlib import Path

import httpx
import pytest
from click.testing import CliRunner

from alpi import speech
from alpi.speech import engine as engine_mod
from alpi.speech.engine import Engine, SpeechError, decode

REPO = Path(__file__).resolve().parents[2]
needs_engine = pytest.mark.skipif(not speech.available()[0], reason="no speech engine for this machine")


def _wav(path: Path, seconds: float = 1.0, rate: int = 44_100) -> Path:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\0\0\0\0" * int(seconds * rate))
    return path


def test_every_shipped_binary_was_built_from_the_source_in_the_tree():
    spec = importlib.util.spec_from_file_location("build_speech", REPO / "scripts" / "build_speech.py")
    build = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build)
    recorded = json.loads(build.RECORD.read_text())
    assert recorded == build.record(), "speech/ or a binary changed: run python3 scripts/build_speech.py"
    names = "\n".join(recorded["files"])
    for part in ("libalpispeech-macos.dylib", "linux-arm64.so", "linux-x86_64.so", "arm64-v8a", "x86_64/libalpispeech.so", "ios-arm64/", "simulator"):
        assert part in names


def test_the_library_is_chosen_by_platform_and_missing_ones_are_named(monkeypatch):
    for system, machine, name in (("darwin", "x86_64", "libalpispeech-macos.dylib"), ("linux", "aarch64", "libalpispeech-linux-arm64.so"), ("linux", "x86_64", "libalpispeech-linux-x86_64.so")):
        monkeypatch.setattr(sys, "platform", system)
        monkeypatch.setattr("platform.machine", lambda m=machine: m)
        assert speech.library().name == name
    monkeypatch.setattr("platform.machine", lambda: "riscv64")
    assert speech.available() == (False, "no speech engine for linux riscv64")


@needs_engine
def test_the_engine_plans_a_language_and_refuses_one_without_a_model(tmp_path, monkeypatch):
    fetched = []
    monkeypatch.setattr(Engine, "_fetch", lambda self, file: fetched.append(file["name"]))
    engine = Engine(tmp_path)
    assert engine.ensure("es") == "es"
    assert fetched == ["silero_vad.onnx", "tinylid.bin", "en-es-it-pt.tzf"]
    with pytest.raises(SpeechError, match='no speech model for language "ca"'):
        engine.ensure("ca")


class _Stream:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def raise_for_status(self) -> None:
        pass

    def iter_bytes(self):
        yield self.body


@needs_engine
def test_a_download_is_retried_then_refused_when_its_checksum_is_wrong(tmp_path, monkeypatch):
    tries = []

    def stream(method, url, **_):
        tries.append(url)
        if len(tries) < 3:
            raise httpx.ConnectError("offline")
        return _Stream(gzip.compress(b"tampered"))

    monkeypatch.setattr(engine_mod.httpx, "stream", stream)
    with pytest.raises(SpeechError, match="(?i)checksum|damaged|expected"):
        Engine(tmp_path).ensure("es")
    assert len(tries) == 3
    assert not [p for p in tmp_path.rglob("*") if p.is_file()]

    tries.clear()
    monkeypatch.setattr(engine_mod.httpx, "stream", lambda *a, **k: (tries.append(1), (_ for _ in ()).throw(httpx.ConnectError("offline")))[1])
    with pytest.raises(SpeechError, match="cannot download the speech model silero_vad.onnx: ConnectError$"):
        Engine(tmp_path).ensure("es")
    assert len(tries) == engine_mod.DOWNLOAD_ATTEMPTS


def test_audio_is_decoded_to_sixteen_kilohertz_mono_floats(tmp_path):
    assert sum(len(b) for b in decode(_wav(tmp_path / "a.wav"))) == pytest.approx(16_000 * 4, abs=400)


def test_a_worker_failure_comes_back_as_one_line(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "Traceback\n  File x\nthe model is damaged\n"))
    assert speech.transcribe(tmp_path / "a.wav") == (None, "the model is damaged")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, -11, "", ""))
    assert speech.transcribe(tmp_path / "a.wav") == (None, "speech worker exited with -11")

    def slow(*a, **k):
        raise subprocess.TimeoutExpired("worker", 3)

    monkeypatch.setattr(subprocess, "run", slow)
    assert speech.transcribe(tmp_path / "a.wav", timeout=3) == (None, "speech worker timed out after 3 s")


@pytest.mark.integration
@needs_engine
def test_the_worker_reports_an_unreadable_file_without_a_traceback(tmp_path):
    bad = tmp_path / "a.wav"
    bad.write_bytes(b"not audio")
    (tmp_path / "models").mkdir()
    proc = subprocess.run([sys.executable, "-m", "alpi.speech.worker", str(tmp_path / "models"), str(bad), "ca"], capture_output=True, text=True, timeout=60)
    assert proc.returncode == 1
    assert proc.stderr.strip() == 'no speech model for language "ca"'


def test_the_cli_uses_the_profile_language_unless_one_is_given(tmp_path, monkeypatch):
    from alpi import cli

    home = tmp_path / "home"
    home.mkdir()
    (home / "config.yaml").write_text("tools:\n  stt:\n    language: es\n")
    audio = _wav(tmp_path / "a.wav", 0.1)
    seen = []
    monkeypatch.setattr(speech, "available", lambda: (True, ""))
    monkeypatch.setattr(speech, "transcribe", lambda path, language="", **_: (seen.append((path, language)), ({"text": "hola", "language": "es"}, ""))[1])
    monkeypatch.setenv("ALPI_HOME", str(home))
    for args in ([], ["--language", "en"]):
        out = CliRunner().invoke(cli.main, ["transcribe", str(audio), *args])
        assert (out.exit_code, out.output) == (0, "hola\n")
    assert seen == [(audio, "es"), (audio, "en")]


def test_the_daemon_no_longer_offers_transcription():
    from alpi import service

    assert "host.transcribe" not in Path(service.__file__).read_text()


def test_a_retired_model_setting_is_ignored_and_leaves_the_file_on_save(tmp_path):
    from alpi import config

    (tmp_path / "config.yaml").write_text("tools:\n  stt:\n    model: small\n    language: es\n")
    cfg = config.load(tmp_path)
    assert cfg.tools.stt.language == "es"
    config.save(cfg)
    assert "small" not in (tmp_path / "config.yaml").read_text()
