"""search — unified filename + content search, ripgrep-backed with stdlib fallback."""

from __future__ import annotations

import fnmatch
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from alpi.tools._paths import is_read_denied, resolve_path, suggest_similar_paths
from alpi.tools.base import Tool, ToolResult


_EXCLUDES = (
    ".git", ".hg", ".svn", "node_modules", ".venv", "venv",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache",
    "dist", "build", ".next", ".cache",
)


_TARGET_ALIASES = {
    "content": "content", "grep": "content", "rg": "content",
    "files": "files", "find": "files", "glob": "files", "ls": "files",
}


def _not_found_error(root: Path) -> str:
    hints = suggest_similar_paths(root)
    msg = f"path {str(root)!r} does not exist"
    if hints:
        msg += ". Similar: " + ", ".join(hints)
    return msg


def _smart_case(pattern: str, override: bool | None) -> bool:
    if override is not None:
        return override
    return any(c.isupper() for c in pattern)


def _can_use_local_rg() -> bool:
    from alpi.core.execution_world import current

    world = current()
    return (world is None or world.backend == "local") and shutil.which("rg") is not None


def _hidden_flags(root: Path) -> list[str]:
    # From the home folder or above, hidden means every tool's credentials and caches (~/.docker, ~/.kube, ~/.npm), far past the denylist; a project's dotfiles are what the search is for.
    try:
        home = Path.home().resolve()
        if root.resolve() == home or root.resolve() in home.parents:
            return []
    except OSError:
        return []
    return ["--hidden"]


def _rg(cmd: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess | None | str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=30, cwd=cwd)
    except FileNotFoundError:
        return None
    except subprocess.TimeoutExpired:
        return "search timed out after 30s: narrow the path or the pattern"


def _unreadable(proc: subprocess.CompletedProcess) -> str:
    # ripgrep exits 2 when it could not read one folder but searched the rest: the matches stand, with a note.
    if proc.returncode != 2:
        return ""
    first = (proc.stderr.strip().splitlines() or [""])[0]
    return f"\n[some paths could not be read: {first[:200]}]"


def _walk(root: Path, include_noise: bool, hidden: bool = True):
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(
            d for d in dirs
            if (include_noise or d not in _EXCLUDES) and (hidden or not d.startswith("."))
        )
        for name in sorted(files):
            if hidden or not name.startswith("."):
                yield Path(folder) / name


class Search(Tool):
    name = "search"
    parallel_safe = True
    description = (
        "Literal-string / regex / glob search. Use instead of "
        "grep/rg/find/ls in terminal. Skips noise dirs by default "
        "(.git, node_modules, .venv, build, dist, etc.).\n"
        "\n"
        "DO NOT use this when the user asks about the *content* of "
        "their notes, documents, labs, history, protocols, or any "
        "personal files described conceptually — that is "
        "`knowledge(action=\"search\")` when the content has been compiled "
        "into durable knowledge. Use this tool for: locating "
        "a known identifier in code, finding files by glob, "
        "literal regex matches.\n"
        "\n"
        "Content search (target='content' | 'grep'): regex inside "
        "files. Restrict scanned files with file_glob='*.py'.\n"
        "\n"
        "File search (target='files' | 'find' | 'glob' | 'ls'): find "
        "files by glob pattern (e.g., '*.py', '*config*', "
        "'src/**/*.ts').\n"
        "\n"
        "Case: smart by default — lowercase pattern is case-insensitive, "
        "mixed-case is sensitive.\n"
        "\n"
        "Regex: the pattern is a regex in content mode. To match a literal "
        "`{` `}` `(` `)` `|` `.` `*` `+`, escape it with `\\`. If content "
        "search returns nothing and you expected hits, check the "
        "pattern is not read as regex metacharacters."
    )
    parameters = {
        "type": "object",
        "properties": {
            "pattern": {"type": "string"},
            "path": {"type": "string", "default": "."},
            "target": {
                "type": "string",
                "enum": ["content", "files"],
                "default": "content",
            },
            "file_glob": {
                "type": "string",
                "description": "Glob of files to scan (content).",
            },
            "case_sensitive": {
                "type": "boolean",
                "description": "Override smart-case.",
            },
            "limit": {"type": "integer", "default": 200},
            "include_noise": {"type": "boolean", "default": False},
            "context": {"type": "integer", "description": "Context lines."},
            "files_only": {"type": "boolean", "description": "List matching files only."},
        },
        "required": ["pattern"],
    }

    def run(
        self,
        pattern: str,
        path: str = ".",
        target: str = "content",
        file_glob: str | None = None,
        case_sensitive: bool | None = None,
        limit: int = 200,
        include_noise: bool = False,
        context: int = 0,
        files_only: bool = False,
    ) -> ToolResult:
        limit = max(1, int(limit or 200))
        context = min(max(0, int(context or 0)), 20)
        try:
            root = resolve_path(path)
        except ValueError as e:
            return ToolResult(ok=False, output="", error=str(e))
        resolved_target = _TARGET_ALIASES.get(target)
        if resolved_target is None:
            return ToolResult(
                ok=False, output="",
                error=f"unknown target {target!r}. Use 'content' or 'files'.",
            )
        case = _smart_case(pattern, case_sensitive)
        if resolved_target == "files":
            return _search_filenames(pattern, root, case, limit, include_noise)
        return _search_content(pattern, root, file_glob, case, limit, include_noise, context, bool(files_only))


def _search_filenames(
    pattern: str,
    root: Path,
    case_sensitive: bool,
    limit: int,
    include_noise: bool,
) -> ToolResult:
    if not root.exists():
        return ToolResult(ok=False, output="", error=_not_found_error(root))
    if not root.is_dir():
        return ToolResult(ok=False, output="", error=f"not a directory: {root}")
    if _can_use_local_rg():
        rg_result = _search_filenames_rg(
            pattern, root, case_sensitive, limit, include_noise,
        )
        if rg_result is not None:
            return rg_result
    return _search_filenames_stdlib(
        pattern, root, case_sensitive, limit, include_noise,
    )


def _name_regexes(pattern: str, case_sensitive: bool) -> tuple[re.Pattern, re.Pattern]:
    flags = 0 if case_sensitive else re.IGNORECASE
    return re.compile(fnmatch.translate(pattern), flags), re.compile(fnmatch.translate(pattern.removeprefix("./")), flags)


def _any_case(glob: str) -> str:
    out: list[str] = []
    in_class = False
    for char in glob:
        if in_class:
            in_class = char != "]"
            out.append(char)
        elif char == "[":
            in_class = True
            out.append(char)
        elif char.isalpha() and char.lower() != char.upper():
            out.append(f"[{char.lower()}{char.upper()}]")
        else:
            out.append(char)
    return "".join(out)


def _search_filenames_rg(
    pattern: str,
    root: Path,
    case_sensitive: bool,
    limit: int,
    include_noise: bool,
) -> ToolResult | None:
    # One flag for the pattern and the exclusions: ripgrep applies every --iglob after every --glob, so an --iglob pattern outranks --glob exclusions and `*` lists the inside of .git. Case is folded in the pattern itself, which keeps the exclusions exact (Bazel's BUILD is not `build`).
    cmd = ["rg", "--files", *_hidden_flags(root), "--glob", pattern if case_sensitive else _any_case(pattern)]
    if not include_noise:
        for d in _EXCLUDES:
            cmd.extend(["--glob", f"!{d}"])
    # Run from the root: ripgrep reads a glob with a slash (`src/**/*.ts`) against the folder it was started in, not the one it searches.
    proc = _rg(cmd, cwd=root)
    if proc is None or isinstance(proc, str):
        return None if proc is None else ToolResult(ok=False, output="", error=proc)
    if proc.returncode not in (0, 1) and not (proc.returncode == 2 and proc.stdout):
        return ToolResult(ok=False, output="", error=proc.stderr.strip())
    found = [root / ln.removeprefix("./") for ln in proc.stdout.splitlines() if ln]
    lines = sorted(str(path) for path in found if not is_read_denied(path))
    return ToolResult(ok=True, output=_cut(lines, limit, "files") + _unreadable(proc))


def _search_filenames_stdlib(
    pattern: str,
    root: Path,
    case_sensitive: bool,
    limit: int,
    include_noise: bool,
) -> ToolResult:
    name_regex, path_regex = _name_regexes(pattern, case_sensitive)

    matches: list[str] = []
    for p in _walk(root, include_noise):
        try:
            rel = p.relative_to(root)
        except ValueError:
            rel = p
        if (name_regex.match(p.name) or path_regex.match(str(rel))) and not is_read_denied(p):
            matches.append(str(p))
    matches.sort()
    return ToolResult(ok=True, output=_cut(matches, limit, "files"))


def _cut(lines: list[str], limit: int, noun: str, total: int | None = None) -> str:
    total = len(lines) if total is None else max(total, len(lines))
    if total <= limit:
        return "\n".join(lines) or "(no matches)"
    return "\n".join(lines[:limit]) + f"\n[{total - limit} more {noun} not shown: narrow the pattern or raise limit]"


def _search_content(
    pattern: str,
    root: Path,
    file_glob: str | None,
    case_sensitive: bool,
    limit: int,
    include_noise: bool,
    context: int = 0,
    files_only: bool = False,
) -> ToolResult:
    if not root.exists():
        return ToolResult(ok=False, output="", error=_not_found_error(root))
    if _can_use_local_rg():
        rg_result = _search_content_rg(
            pattern, root, file_glob, case_sensitive, limit, include_noise, context, files_only,
        )
        if rg_result is not None:
            return rg_result
    return _search_content_stdlib(
        pattern, root, file_glob, case_sensitive, limit, include_noise, context, files_only,
    )


def _rg_counts(base: list[str], pattern: str, root: Path) -> dict[str, int] | None:
    proc = _rg([*base, "--count", "--with-filename", "-e", pattern, "--", str(root)])
    if proc is None or isinstance(proc, str) or (proc.returncode not in (0, 1) and not (proc.returncode == 2 and proc.stdout)):
        return None
    counts: dict[str, int] = {}
    for line in proc.stdout.splitlines():
        path_text, sep, count = line.rpartition(":")
        if not sep or not count.isdigit():
            continue
        candidate = Path(path_text)
        if not is_read_denied(candidate if candidate.is_absolute() else root / candidate):
            counts[path_text] = int(count)
    return counts


def _search_content_rg(
    pattern: str,
    root: Path,
    file_glob: str | None,
    case_sensitive: bool,
    limit: int,
    include_noise: bool,
    context: int = 0,
    files_only: bool = False,
) -> ToolResult | None:
    # Hidden files are read below the home folder only; .git stays out through the exclusions, and a denied file through is_read_denied.
    base = ["rg", *_hidden_flags(root), "-s" if case_sensitive else "-i"]
    if file_glob:
        base.extend(["--glob", file_glob])
    if not include_noise:
        for d in _EXCLUDES:
            base.extend(["--glob", f"!{d}"])
    if files_only:
        counts = _rg_counts(base, pattern, root)
        if counts is None:
            return _rg_error(base, pattern, root)
        listed = [f"{path}:{count}" for path, count in sorted(counts.items())]
        return ToolResult(ok=True, output=_cut(listed, limit, "files"))
    cmd = [*base, "--json", "-m", str(limit)]
    if context:
        cmd.extend(["-C", str(context)])
    # -e and --: a pattern that starts with a dash is a pattern, never an option (`--pre=cmd` would run cmd on every file).
    cmd.extend(["-e", pattern, "--", str(root)])
    proc = _rg(cmd)
    if proc is None or isinstance(proc, str):
        return None if proc is None else ToolResult(ok=False, output="", error=proc)
    # --json prints a summary even when nothing could be searched: only a file it did open makes exit 2 a partial result.
    if proc.returncode not in (0, 1) and not (proc.returncode == 2 and '"type":"begin"' in proc.stdout):
        return ToolResult(ok=False, output="", error=proc.stderr.strip())
    note = _unreadable(proc)
    lines: list[str] = []
    kinds: list[tuple[str, str, int]] = []
    last: tuple[str, int] = ("", 0)
    found = 0
    checked: dict[str, bool] = {}
    for raw in proc.stdout.splitlines():
        try:
            event = json.loads(raw)
        except json.JSONDecodeError:
            continue
        kind = event.get("type")
        if kind not in ("match", "context"):
            continue
        data = event.get("data") or {}
        path_text = str((data.get("path") or {}).get("text") or "")
        if not path_text:
            continue
        candidate = Path(path_text)
        if not candidate.is_absolute():
            candidate = root / candidate
        key = str(candidate)
        denied = checked.setdefault(key, is_read_denied(candidate))
        if denied:
            continue
        line_number = int(data.get("line_number") or 0)
        if kind == "match":
            if found >= limit:
                break
            found += 1
            last = (path_text, line_number)
        line_text = str((data.get("lines") or {}).get("text") or "").rstrip("\r\n")
        mark = ":" if kind == "match" else "-"
        lines.append(f"{path_text}{mark}{line_number}{mark}{line_text}")
        kinds.append((kind, path_text, line_number))
    # The lines before a match arrive before it: at the cut, drop the context of a match that is not shown.
    while kinds and kinds[-1][0] == "context" and (kinds[-1][1] != last[0] or kinds[-1][2] > last[1] + context):
        kinds.pop()
        lines.pop()
    if found < limit:
        return ToolResult(ok=True, output=("\n".join(lines) or "(no matches)") + note)
    counts = _rg_counts(base, pattern, root)
    if counts is None:
        return ToolResult(ok=True, output="\n".join(lines) + "\n[more matches may exist: the count failed]" + note)
    total = sum(counts.values())
    if total <= found:
        return ToolResult(ok=True, output="\n".join(lines) + note)
    return ToolResult(ok=True, output="\n".join(lines) + (
        f"\n[{total - found} more matches not shown: narrow the pattern or raise limit]"
    ) + note)


def _rg_error(base: list[str], pattern: str, root: Path) -> ToolResult | None:
    proc = _rg([*base, "--count", "-e", pattern, "--", str(root)])
    if proc is None or isinstance(proc, str):
        return None if proc is None else ToolResult(ok=False, output="", error=proc)
    return ToolResult(ok=False, output="", error=proc.stderr.strip() or "search failed")


def _search_content_stdlib(
    pattern: str,
    root: Path,
    file_glob: str | None,
    case_sensitive: bool,
    limit: int,
    include_noise: bool,
    context: int = 0,
    files_only: bool = False,
) -> ToolResult:
    flags = 0 if case_sensitive else re.IGNORECASE
    try:
        regex = re.compile(pattern, flags)
    except re.error as e:
        return ToolResult(ok=False, output="", error=f"bad regex: {e}")
    file_regex = None
    if file_glob:
        file_regex = re.compile(fnmatch.translate(file_glob), flags)

    if not root.exists():
        return ToolResult(ok=False, output="", error=_not_found_error(root))
    candidates = [root] if root.is_file() else _walk(root, include_noise, bool(_hidden_flags(root)))
    lines: list[str] = []
    per_file: list[str] = []
    found = 0
    for p in candidates:
        if is_read_denied(p):
            continue
        if file_regex and not file_regex.match(p.name):
            continue
        try:
            rel = p.relative_to(root) if root.is_dir() else p.name
        except ValueError:
            rel = p
        try:
            text = p.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        hits = [i for i, line in enumerate(text) if regex.search(line)]
        if not hits:
            continue
        per_file.append(f"{rel}:{len(hits)}")
        shown: set[int] = set()
        printed = set(hits[:max(0, limit - found)])
        for i in hits:
            found += 1
            if found > limit or files_only:
                continue
            for j in range(max(0, i - context), min(len(text), i + context + 1)):
                if j in shown or (j != i and j in printed):
                    continue
                shown.add(j)
                mark = ":" if j == i else "-"
                lines.append(f"{rel}{mark}{j + 1}{mark}{text[j].rstrip()}")
    if files_only:
        return ToolResult(ok=True, output=_cut(per_file, limit, "files"))
    if found <= limit:
        return ToolResult(ok=True, output="\n".join(lines) or "(no matches)")
    return ToolResult(ok=True, output="\n".join(lines) + (
        f"\n[{found - limit} more matches not shown: narrow the pattern or raise limit]"
    ))


TOOL = Search
