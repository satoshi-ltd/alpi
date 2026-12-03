from __future__ import annotations

import asyncio
import base64
import shutil
import tempfile
from pathlib import Path
from typing import Any

from alpi.host import server as host_server

MAX_AUDIO_BYTES = 20 * 1024 * 1024
# Below the clients' 360 s read window, so a slow run fails here before the app gives up on it.
WORKER_TIMEOUT_S = 300
AUDIO_TYPES = {
    "audio/webm": ".webm", "audio/ogg": ".ogg", "audio/mp4": ".m4a", "audio/m4a": ".m4a",
    "audio/x-m4a": ".m4a", "audio/aac": ".aac", "audio/wav": ".wav", "audio/x-wav": ".wav",
    "audio/mpeg": ".mp3", "video/webm": ".webm", "video/mp4": ".m4a",
}
_BUSY = asyncio.Lock()


def register(server: host_server.Server) -> None:
    server.register("host.transcribe.status", _status)
    server.register("host.transcribe", _transcribe)


def _resolve_home(profile: str) -> Path:
    from alpi.host.handlers import _resolve_home as _r
    return _r(profile)


def available() -> tuple[bool, str]:
    from alpi.tools.stt import Stt
    return Stt.check()


def audio_suffix(mime: str) -> str | None:
    return AUDIO_TYPES.get(mime.split(";", 1)[0].strip().lower())


def transcribe_file(home: Path, path: Path, language: str = "", timeout: int = 600) -> dict[str, str]:
    from alpi import config as cfg_mod
    from alpi.tools import stt

    cfg = cfg_mod.load(home)
    model = (cfg.tools.stt.model or "base").strip()
    lang = (language or cfg.tools.stt.language or "").strip()
    data, err = stt._transcribe(path, model, lang, timeout=timeout)
    if err:
        raise RuntimeError(err)
    return {"text": str((data or {}).get("text") or "").strip(), "language": str((data or {}).get("language") or "")}


def _transcribe_bytes(home: Path, audio: bytes, suffix: str, language: str) -> dict[str, str]:
    work = Path(tempfile.mkdtemp(prefix="alpi-transcribe-"))
    try:
        path = work / f"audio{suffix}"
        path.write_bytes(audio)
        return transcribe_file(home, path, language, timeout=WORKER_TIMEOUT_S)
    except RuntimeError as e:
        raise RuntimeError(str(e).replace(str(work), "<audio>")) from None
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _settle(job: asyncio.Future) -> None:
    _BUSY.release()
    if not job.cancelled():
        job.exception()


async def _status(params: dict[str, Any], _server: host_server.Server) -> dict[str, Any]:
    _resolve_home(str(params.get("profile") or "default"))
    ok, reason = available()
    return {"available": ok, "reason": "" if ok else reason}


async def _transcribe(params: dict[str, Any], _server: host_server.Server) -> dict[str, Any]:
    profile = str(params.get("profile") or "default")
    suffix = audio_suffix(str(params.get("mime") or ""))
    if suffix is None:
        raise host_server.HandlerError(-32602, "invalid-params", data={"detail": "unsupported audio type"})
    data_b64 = str(params.get("data_base64") or "")
    if len(data_b64) > MAX_AUDIO_BYTES // 3 * 4 + 8:
        raise host_server.HandlerError(-32602, "invalid-params", data={"detail": f"audio exceeds the {MAX_AUDIO_BYTES}-byte cap"})
    try:
        audio = base64.b64decode(data_b64, validate=True)
    except Exception as e:  # noqa: BLE001
        raise host_server.HandlerError(-32602, "invalid-params", data={"detail": "invalid base64 audio"}) from e
    if not audio:
        raise host_server.HandlerError(-32602, "invalid-params", data={"detail": "empty audio"})
    home = _resolve_home(profile)
    ok, reason = available()
    if not ok:
        raise host_server.HandlerError(-32010, "unavailable", data={"detail": reason})
    if _BUSY.locked():
        raise host_server.HandlerError(-32012, "busy", data={"detail": "another transcription is running"})
    await _BUSY.acquire()
    # The worker owns the lock until it really ends, even when this request is cancelled first.
    job = asyncio.ensure_future(asyncio.to_thread(_transcribe_bytes, home, audio, suffix, str(params.get("language") or "")))
    job.add_done_callback(_settle)
    try:
        return await asyncio.shield(job)
    except RuntimeError as e:
        raise host_server.HandlerError(-32011, "transcription-failed", data={"detail": str(e)[:200]}) from e


__all__ = ["register", "transcribe_file", "available", "audio_suffix", "MAX_AUDIO_BYTES", "WORKER_TIMEOUT_S"]
