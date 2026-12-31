from __future__ import annotations

import json
import platform
import subprocess
import sys
from pathlib import Path

from alpi import home as home_mod

TIMEOUT_S = 600


def library() -> Path | None:
    arch = {"arm64": "arm64", "aarch64": "arm64", "x86_64": "x86_64", "amd64": "x86_64"}.get(platform.machine().lower())
    name = {"darwin": "libalpispeech-macos.dylib", "linux": f"libalpispeech-linux-{arch}.so"}.get(sys.platform)
    path = Path(__file__).parent / "lib" / name if arch and name else None
    return path if path and path.is_file() else None


def available() -> tuple[bool, str]:
    if library() is None:
        return False, f"no speech engine for {sys.platform} {platform.machine()}"
    return True, ""


def models_root() -> Path:
    return home_mod.alpi_root() / "cache" / "speech"


def transcribe(audio: Path, language: str = "", timeout: int = TIMEOUT_S) -> tuple[dict | None, str]:
    # A child process: a crash in the native engine or the audio decoder must not take the daemon with it.
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "alpi.speech.worker", str(models_root()), str(audio), language],
            capture_output=True, text=True, timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return None, f"speech worker timed out after {timeout} s"
    if proc.returncode != 0:
        return None, ((proc.stderr or "").strip().splitlines() or [f"speech worker exited with {proc.returncode}"])[-1]
    try:
        return json.loads(proc.stdout), ""
    except json.JSONDecodeError:
        return None, f"worker output not JSON: {proc.stdout[:200]!r}"


__all__ = ["TIMEOUT_S", "available", "library", "models_root", "transcribe"]
