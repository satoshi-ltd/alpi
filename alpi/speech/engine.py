from __future__ import annotations

import ctypes
import json
import os
from collections.abc import Iterable
from pathlib import Path

from alpi import speech


class SpeechError(RuntimeError):
    pass


def _load() -> ctypes.CDLL:
    path = speech.library()
    if path is None:
        raise SpeechError(speech.available()[1])
    lib = ctypes.CDLL(str(path))
    text, handle = ctypes.c_char_p, ctypes.c_void_p
    for name, result, args in (
        ("start", handle, [text, text, text, text, ctypes.c_uint32, ctypes.c_int32, ctypes.POINTER(handle)]),
        ("push", None, [handle, ctypes.c_char_p, ctypes.c_size_t]),
        ("finish", None, [handle]),
        ("next", handle, [handle, ctypes.c_uint32]),
        ("free", None, [handle]),
        ("text_free", None, [handle]),
    ):
        fn = getattr(lib, f"alpi_speech_{name}")
        fn.restype, fn.argtypes = result, args
    return lib


class Engine:
    def __init__(self) -> None:
        self.lib = _load()

    def _text(self, pointer: int | None) -> str | None:
        if not pointer:
            return None
        try:
            return ctypes.string_at(pointer).decode()
        finally:
            self.lib.alpi_speech_text_free(pointer)

    def transcribe(self, chunks: Iterable[bytes], language: str = "", *, live: bool = False, locale: str = "") -> dict[str, str]:
        error = ctypes.c_void_p()
        handle = self.lib.alpi_speech_start(os.fsencode(speech.MODELS), b"", language.encode(), locale.encode(), 16_000, live, ctypes.byref(error))
        if not handle:
            raise SpeechError(self._text(error.value) or "the speech engine did not start")
        try:
            for pcm in chunks:
                self.lib.alpi_speech_push(handle, pcm, len(pcm) // 4)
            self.lib.alpi_speech_finish(handle)
            while True:
                event = json.loads(self._text(self.lib.alpi_speech_next(handle, 1000)) or "{}")
                kind = event.get("type")
                if kind == "done":
                    return {"text": event["text"], "language": event["language"]}
                if kind in ("error", "end"):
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
