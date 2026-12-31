from __future__ import annotations

from alpi import config as cfg_mod
from alpi import speech
from alpi.home import get_home
from alpi.tools._paths import resolve_path
from alpi.tools import _state as tool_state_mod
from alpi.tools.base import Tool, ToolResult


AUDIO_EXTENSIONS = {
    ".wav", ".mp3", ".m4a", ".mp4", ".ogg", ".oga", ".opus",
    ".flac", ".webm", ".aac", ".wma",
}

MAX_BYTES = 200 * 1024 * 1024


class Stt(Tool):
    name = "stt"
    description = (
        "Transcribe audio to text locally. Use when the user shares a "
        "voice note or audio file and you need the transcript before "
        "replying. Runs offline: no API key, no cloud calls, no download. "
        "Understands only English, Spanish, Italian and Portuguese; "
        "speech in any other language fails or comes back wrong. "
        "Formats: WAV, MP3, M4A, OGG, Opus, FLAC, WebM, AAC. The "
        "language is detected; pass `language` only to override. One "
        "language per file."
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Local audio file path (relative to workspace or absolute).",
            },
            "language": {
                "type": "string",
                "description": "Optional: 'en', 'es', 'it' or 'pt'. Default: auto-detect.",
            },
        },
        "required": ["path"],
    }

    @classmethod
    def check(cls) -> tuple[bool, str]:
        return speech.available()

    def run(self, path: str, language: str = "") -> ToolResult:
        try:
            resolved = resolve_path(path)
        except ValueError as e:
            return ToolResult(ok=False, output="", error=str(e))
        if not resolved.exists():
            return ToolResult(ok=False, output="", error=f"no such file: {path}")
        if not resolved.is_file():
            return ToolResult(ok=False, output="", error=f"not a file: {path}")
        if resolved.suffix.lower() not in AUDIO_EXTENSIONS:
            return ToolResult(
                ok=False, output="",
                error=(
                    f"not an audio extension ({resolved.suffix}). "
                    f"Supported: {sorted(AUDIO_EXTENSIONS)}"
                ),
            )
        size = resolved.stat().st_size
        if size > MAX_BYTES:
            return ToolResult(
                ok=False, output="",
                error=f"audio too large ({size:,} bytes > {MAX_BYTES:,})",
            )

        cfg = cfg_mod.load(get_home())
        lang = (language or cfg.tools.stt.language or "").strip()

        tool_state_mod.emit_state("transcribing…")
        data, err = speech.transcribe(resolved, lang)
        if err:
            return ToolResult(ok=False, output="", error=f"transcription failed: {err}")
        text = (data or {}).get("text", "").strip()
        detected = (data or {}).get("language", "")
        if not text:
            return ToolResult(ok=True, output=f"(no speech detected; lang={detected})")
        return ToolResult(ok=True, output=f"[lang={detected}]\n{text}")


TOOL = Stt
