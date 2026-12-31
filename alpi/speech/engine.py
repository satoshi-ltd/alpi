from __future__ import annotations

import ctypes
import json
import os
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import httpx

from alpi import speech

DOWNLOAD_ATTEMPTS = 3


class SpeechError(RuntimeError):
    pass


def _load() -> ctypes.CDLL:
    path = speech.library()
    if path is None:
        raise SpeechError(speech.available()[1])
    lib = ctypes.CDLL(str(path))
    text, handle = ctypes.c_char_p, ctypes.c_void_p
    for name, result, args in (
        ("plan", handle, [text, text, text]),
        ("install", handle, [text, text, text]),
        ("start", handle, [text, text, ctypes.c_int32, ctypes.c_uint32, ctypes.c_int32]),
        ("push", None, [handle, ctypes.c_char_p, ctypes.c_size_t]),
        ("finish", None, [handle]),
        ("retry", None, [handle]),
        ("next", handle, [handle, ctypes.c_uint32]),
        ("free", None, [handle]),
        ("text_free", None, [handle]),
    ):
        fn = getattr(lib, f"alpi_speech_{name}")
        fn.restype, fn.argtypes = result, args
    return lib


class Engine:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.lib = _load()
        root.mkdir(parents=True, exist_ok=True)

    def _text(self, pointer: int | None) -> str | None:
        if not pointer:
            return None
        try:
            return ctypes.string_at(pointer).decode()
        finally:
            self.lib.alpi_speech_text_free(pointer)

    def ensure(self, language: str) -> str:
        plan = json.loads(self._text(self.lib.alpi_speech_plan(os.fsencode(self.root), language.encode(), b"")) or "{}")
        if "error" in plan:
            raise SpeechError(plan["error"])
        for file in plan["files"]:
            self._fetch(file)
        return plan["language"]

    def _fetch(self, file: dict[str, Any]) -> None:
        with tempfile.TemporaryDirectory(prefix="download-", dir=self.root) as tmp:
            target = Path(tmp) / "file.gz"
            for attempt in range(1, DOWNLOAD_ATTEMPTS + 1):
                try:
                    with httpx.stream("GET", file["url"], follow_redirects=True, timeout=30) as r, target.open("wb") as out:
                        r.raise_for_status()
                        for chunk in r.iter_bytes():
                            out.write(chunk)
                            if out.tell() > file["bytes"]:
                                break
                    break
                except httpx.HTTPError as e:
                    if attempt == DOWNLOAD_ATTEMPTS:
                        # Never the error's own text: it carries the redirected, signed address.
                        reason = f"status {e.response.status_code}" if isinstance(e, httpx.HTTPStatusError) else type(e).__name__
                        raise SpeechError(f"cannot download the speech model {file['name']}: {reason}") from None
            error = self._text(self.lib.alpi_speech_install(os.fsencode(self.root), file["name"].encode(), os.fsencode(target)))
        if error:
            raise SpeechError(error)

    def transcribe(self, chunks: Iterable[bytes], language: str = "", *, live: bool = False) -> dict[str, str]:
        start = self.ensure(language)
        handle = self.lib.alpi_speech_start(os.fsencode(self.root), start.encode(), bool(language), 16_000, live)
        if not handle:
            raise SpeechError("the speech engine did not start")
        try:
            for pcm in chunks:
                self.lib.alpi_speech_push(handle, pcm, len(pcm) // 4)
            self.lib.alpi_speech_finish(handle)
            while True:
                event = json.loads(self._text(self.lib.alpi_speech_next(handle, 1000)) or "{}")
                kind = event.get("type")
                if kind == "done":
                    return {"text": event["text"], "language": event["language"]}
                if kind == "need":
                    self.ensure(event["language"])
                    self.lib.alpi_speech_retry(handle)
                elif kind in ("error", "end"):
                    raise SpeechError(event.get("detail") or "the speech engine stopped unexpectedly")
        finally:
            self.lib.alpi_speech_free(handle)


def decode(path: Path) -> Iterable[bytes]:
    import av

    with av.open(str(path)) as container:
        if not container.streams.audio:
            raise SpeechError("the file has no audio")
        resampler = av.AudioResampler(format="flt", layout="mono", rate=16_000)
        for frame in container.decode(audio=0):
            for out in resampler.resample(frame):
                yield bytes(out.planes[0])[: out.samples * 4]
        for out in resampler.resample(None):
            yield bytes(out.planes[0])[: out.samples * 4]
