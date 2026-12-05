from __future__ import annotations

import os
from pathlib import Path

from alpi.tools._paths import resolve_path
from alpi.tools.base import Tool, ToolResult


class WriteFile(Tool):
    name = "write_file"
    description = (
        "Create or OVERWRITE a file. Overwriting keeps the file's mode and owner; a read-only file is refused.\n"
        "\n"
        "Relative paths root at the workspace; absolute paths work anywhere "
        "except sensitive locations (/etc, SSH keys, .env files, etc.). Use "
        "`edit_file` for targeted changes — don't read + rewrite.\n"
        "\n"
        "If the user asked you to PRODUCE a file for them to keep or download "
        "(a document, report, export) — not edit a project file — write it in "
        "the profile's generated-files folder (`out/` in the profile home: "
        "its absolute path is in your ENVIRONMENT block, and a relative "
        "`out/` lands in the workspace) and follow the write with "
        "`attach_file(path)` so it rides on your reply as a downloadable chip. A workspace-only file is unreachable from the chat "
        "client: mobile, desktop, and remote members can't browse the workspace.\n"
        "\n"
        "DO NOT use write_file for:\n"
        "  • USER.md / MEMORY.md / AGENT.md → use `memory(add/replace)`\n"
        "  • skill files (SKILL.md or anything in scripts/references/"
        "assets/secrets/) → use `skill(action='create'|'edit'|'add_file')`. "
        "Direct writes skip the security scanner."
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Absolute file path."},
            "content": {"type": "string", "description": "Full file content."},
        },
        "required": ["path", "content"],
    }

    def run(self, path: str, content: str) -> ToolResult:
        try:
            p = resolve_path(path, for_write=True)
        except ValueError as e:
            return ToolResult(ok=False, output="", error=str(e))
        if _is_skill_path(p):
            return ToolResult(
                ok=False, output="",
                error=(
                    "path is inside a skill directory — use "
                    "`skill(action='create'|'edit'|'add_file')` so the "
                    "security scanner runs. Direct writes skip the scan."
                ),
            )
        from alpi.tools._lint import lint_content
        lint_err = lint_content(p, content)
        if lint_err:
            return ToolResult(
                ok=False, output="",
                error=f"refused — content would be unparseable: {lint_err}",
            )
        from contextlib import suppress
        from stat import S_IMODE, S_ISREG

        from alpi.tools._paths import _profile_write_roots, private_areas_fenced, release_unused_claim
        from alpi.tools.edit_file import _replaced

        def refused(why: str) -> ToolResult:
            release_unused_claim(p)
            return ToolResult(ok=False, output="", error=why)

        try:
            existing = p.stat()
        except (FileNotFoundError, NotADirectoryError):
            existing = None
        except OSError as e:
            return refused(f"Cannot write {p}: {e}")
        before: str | None = None
        if existing is not None:
            if not S_ISREG(existing.st_mode):
                return refused(f"Not a regular file: {p}")
            # The mode bits too: for root every file is writable, and a file marked read-only is still not to be replaced.
            if not os.access(p, os.W_OK) or not S_IMODE(existing.st_mode) & 0o222:
                return refused(f"Cannot write {p}: the file is read-only")
            if existing.st_nlink > 1 and (private_areas_fenced() or _profile_write_roots()):
                # Written in place, the other name gets the content too, and that name was never checked against the fence.
                return refused(f"Cannot write {p}: the file has another hard link, which a fenced profile cannot write through")
            # What it held is only for the change record: a file that is not text is still one this can overwrite.
            with suppress(OSError, UnicodeDecodeError):
                before = p.read_text()
        try:
            data = content.encode("utf-8")
        except UnicodeEncodeError as e:
            return refused(f"Cannot write {p}: the content is not valid text ({e.reason})")
        in_place = False
        try:
            if existing is not None:
                if not _replaced(p, data, existing):
                    in_place = True
                    p.write_bytes(data)
                    with suppress(OSError):
                        p.chmod(S_IMODE(existing.st_mode))
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                tmp = p.with_name(f".{os.urandom(8).hex()}.tmp")
                try:
                    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666), "wb") as handle:
                        handle.write(data)
                    os.replace(tmp, p)
                except BaseException:
                    tmp.unlink(missing_ok=True)
                    raise
        except OSError as e:
            cut = " It was being written in place: read it, it may now be empty or incomplete." if in_place else ""
            return refused(f"Cannot write {p}: {e}.{cut}")
        from alpi.tools import _mutations
        _mutations.record_mutation(_mutations.build_record(p, before, content, op_hint="write" if existing is not None else None))
        return ToolResult(ok=True, output=f"Wrote {len(content):,} chars to {p}")


def _is_skill_path(p: Path) -> bool:
    from alpi.home import get_home
    skills_root = (get_home() / "skills").resolve()
    try:
        p.resolve().relative_to(skills_root)
        return True
    except ValueError:
        return False


TOOL = WriteFile
