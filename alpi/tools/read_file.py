from __future__ import annotations

import os

from alpi.tools._budget import max_result_chars
from alpi.tools._paths import is_read_denied, resolve_path, suggest_similar_paths
from alpi.tools.base import Tool, ToolResult


_LISTING_LIMIT = 200
_TRAILER_ROOM = 200


class ReadFile(Tool):
    name = "read_file"
    parallel_safe = True
    description = (
        "Read a file from disk. Use this instead of `terminal cat/head/tail`.\n"
        "\n"
        "Relative paths root at the workspace; absolute paths work anywhere "
        "except sensitive locations (/etc, SSH keys, .aws/credentials, .env "
        "files, docker sockets, etc.). Binary files are refused early (null byte or "
        ">30% non-text bytes in the first 8KB). For very large files use "
        "`offset` + `limit` to read a slice.\n"
        "\n"
        "DO NOT use read_file for:\n"
        "  • USER.md / MEMORY.md / AGENT.md → use `memory(action='read')`\n"
        "  • SKILL.md of a skill you want to inspect → read via /skills"
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Absolute file path."},
            "offset": {"type": "integer", "description": "First line to read (1 = top).", "default": 1},
            "limit": {"type": "integer", "description": "Max lines to read.", "default": 2000},
        },
        "required": ["path"],
    }

    def run(self, path: str, offset: int = 1, limit: int = 2000) -> ToolResult:
        try:
            p = resolve_path(path)
        except ValueError as e:
            return ToolResult(ok=False, output="", error=str(e))
        if not p.exists():
            hints = suggest_similar_paths(p)
            msg = f"File not found: {p}"
            if hints:
                msg += ". Similar: " + ", ".join(hints)
            return ToolResult(ok=False, output="", error=msg)
        if p.is_dir():
            return _listing(p)
        # Sniff the first bytes to reject binaries early.
        try:
            with p.open("rb") as fh:
                head = fh.read(8192)
        except OSError as e:
            return ToolResult(ok=False, output="", error=f"Read failed: {e}")
        if _looks_binary(head):
            size = p.stat().st_size
            return ToolResult(ok=False, output="",
                              error=f"Binary file ({size:,} bytes): {p}")
        try:
            # Only \n ends a line, as for `search` and `edit_file`: splitlines() also breaks on form feeds and U+2028, and the numbers would drift apart.
            lines = p.read_text().split("\n")
        except UnicodeDecodeError:
            return ToolResult(ok=False, output="", error=f"Binary file: {p}")
        if lines and lines[-1] == "":
            lines.pop()
        lines = [line.removesuffix("\r") for line in lines]
        # offset is the number printed beside the line; 0 is read as 1, so a call written for a 0-based offset still starts at the top.
        first = max(1, int(offset if offset is not None else 1))
        limit = max(1, int(limit if limit is not None else 2000))
        if first > len(lines):
            return ToolResult(ok=True, output=f"[no lines from {first}: the file has {len(lines)}]")
        # Past this size the engine cuts the middle of a result, which would split the numbered lines: stop at a whole line before it does.
        try:
            cap = max_result_chars(self.name)
        except Exception:  # noqa: BLE001
            cap = 100_000
        room = cap - _TRAILER_ROOM if cap >= 0 else None
        shown: list[str] = []
        size = 0
        for number, line in enumerate(lines[first - 1 : first - 1 + limit], start=first):
            entry = f"{number:>6}\t{line}"
            if room is not None and shown and size + len(entry) + 1 > room:
                break
            shown.append(entry)
            size += len(entry) + 1
        last = first + len(shown) - 1
        numbered = "\n".join(shown)
        if first > 1 or last < len(lines):
            more = f"; continue with offset={last + 1}" if last < len(lines) else ""
            numbered += f"\n[lines {first}–{last} of {len(lines)}{more}]"
        return ToolResult(ok=True, output=numbered)


def _listing(folder) -> ToolResult:
    try:
        names = sorted(os.listdir(folder), key=str.lower)
    except OSError as e:
        return ToolResult(ok=False, output="", error=f"Read failed: {e}")
    folders: list[str] = []
    files: list[str] = []
    checked = 0
    # One broken entry (a symlink loop, a target that cannot be reached) must not cost the listing, and the denylist check is not cheap: it stops once the page is full.
    for name in names:
        if len(folders) + len(files) >= _LISTING_LIMIT:
            break
        checked += 1
        entry = folder / name
        try:
            if is_read_denied(entry):
                continue
            (folders if entry.is_dir() else files).append(f"{name}/" if entry.is_dir() else name)
        except (OSError, RuntimeError):
            files.append(name)
    lines = [f"{folder} is a folder:", *folders, *files]
    if checked < len(names):
        lines.append(
            f"[about {len(names) - checked} more not shown: search(target='files', pattern='*', path=...) lists them, subfolders included]"
        )
    return ToolResult(ok=True, output="\n".join(lines))


def _looks_binary(blob: bytes) -> bool:
    if not blob:
        return False
    if b"\x00" in blob:
        return True
    # Treat tabs, newlines, printable ASCII, and UTF-8 bytes as text.
    text_chars = bytes(range(0x20, 0x7F)) + b"\t\n\r\f\b"
    non_text = sum(1 for b in blob if b not in text_chars and b < 0x80)
    return non_text / len(blob) > 0.30


TOOL = ReadFile
