from __future__ import annotations

import hashlib
import json
import posixpath
import re
import sqlite3
import unicodedata
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import quote, unquote
from typing import Any

import yaml

from alpi import attachments as att
from alpi import config as cfg_mod
from alpi import llm
from alpi.core import embed as embed_mod
from alpi.core.store import open_store
from alpi.home import get_home
from alpi.tools import _state
from alpi.tools import _paths
from alpi.tools._paths import enforce_read_paths, enforce_write_paths, resolve_path
from alpi.tools.base import Tool, ToolResult
from alpi.tools.workspace import (
    EmbedderMismatch,
    OcrRequired,
    _chunk_lines,
    _reader_for,
    _vec_blob,
)


_KNOWLEDGE_REL = ("knowledge",)
_REQUIRED_FILES = ("index.md", "log.md")
_BUNDLE_FOLDERS = ("concepts", "projects", "people", "sources")
_ALLOWED_TYPES = frozenset({"concept", "project", "person", "source", "note"})
_EMBED_BATCH = 64
_MAX_SNIPPET = 700
_MAX_RELATED_PAGE = 12_000
_MAX_RELATED_TOTAL = 30_000
_DEFAULT_K = 5
_EMPTY_QUERY = (
    "Empty query: only `query` is searched, and it was empty or missing. Resend the terms as "
    "knowledge_search(query=\"<terms>\"), adding k or path only if needed."
)
_LINK_TEXT = r"(?:[^\[\]\\]|\\.|\[(?:[^\[\]\\]|\\.)*\])*"
_LINK_RE = re.compile(
    r"(?<!!)\[" + _LINK_TEXT + r"\]\(\s*(?:<([^>]*)>|([^)\s]+))(?:\s+\"[^\"]*\")?\s*\)"
)
_TEXT_ESCAPE_RE = re.compile(r"([\[\]\\])")
_CODE_SPAN_RE = re.compile(r"(?<!`)(`+)(?!`)(?:(?!\n[ \t]*\n).)+?(?<!`)\1(?!`)", re.DOTALL)
_FENCE_RE = re.compile(r"^(`{3,}|~{3,})")
_CONTAINER_RE = re.compile(r"^((?:[ \t]*>)*)(.*)$")
_LIST_MARKER_RE = re.compile(r"^[ \t]*(?:[-*+]|\d{1,9}[.)])[ \t]+")
_IMAGE_RE = re.compile(r"!\[" + _LINK_TEXT + r"\](?:\([^)]*\)|\[[^\]]*\])?")
_WIKILINK_RE = re.compile(r"\[\[\s*([^\[\]|]+?)\s*(?:\|(?:(?!\]\])[\s\S])*?)?\]\]")
_REF_DEF_RE = re.compile(
    r"^ {0,3}\[([^\]]+)\]:[ \t]*(?:\n[ \t]*)?(?:<([^>]*)>|(\S+))"
    r"[ \t]*(?:\"[^\"]*\"|'[^']*'|\([^)]*\))?[ \t]*$",
    re.MULTILINE,
)
_LABEL_WS_RE = re.compile(r"\s+")
_REF_USE_RE = re.compile(r"(?<!!)\[(" + _LINK_TEXT + r")\](?:\[([^\]]*)\])?")
# \w, not an ASCII class: an accented word must stay whole.
_TOKEN_RE = re.compile(r"\w{2,}")
_INVISIBLE_RE = re.compile("[\u200B-\u200F\u202A-\u202E\u2060-\u206F\uFEFF]")
_SECRET_FINDING_TERMS = (
    "hardcoded",
    "openai-style key",
    "github pat",
    "aws access key id",
)


class KnowledgeRootMismatch(Exception):
    pass


def _stored_root(conn: sqlite3.Connection) -> str | None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS okf_meta "
        "(key TEXT PRIMARY KEY, value TEXT NOT NULL)"
    )
    return _get_meta(conn, "knowledge_root")


def _root_conflict(stored: str | None, root: Path, *, adopt_missing: bool) -> bool:
    if not stored:
        return False
    previous = Path(stored)
    if previous == root:
        return False
    # Only a rebuild may adopt a vanished root; the rows it left behind still belong to it, so searches keep saying so.
    return not (adopt_missing and not previous.exists())


def _mismatch_error(stored: str, root: Path, *, indexing: bool) -> KnowledgeRootMismatch:
    fix = (
        f'run knowledge(action="index", path="{root}", force=true) to rebuild it for this bundle'
        if indexing
        else f'run knowledge(action="index", path="{root}", force=true) first'
    )
    try:
        enforce_read_paths(Path(stored).resolve(), stored)
    except (OSError, RuntimeError, ValueError):
        stored = "another folder"
    return KnowledgeRootMismatch(
        f"Knowledge index was built for {stored}, not {root}. Indexing another bundle "
        f"replaces it; {fix}."
    )


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _workspace_root_for(home: Path) -> Path:
    # A broken config must not silently downgrade the root to cwd.
    wp = cfg_mod.load(home.resolve()).workspace_path
    return wp if wp is not None else Path.cwd().resolve()


def _repair_allowed(root: Path) -> bool:
    try:
        enforce_write_paths(root, str(root))
        for name in _REQUIRED_FILES:
            enforce_write_paths((root / name).resolve(), name)
        return True
    except (OSError, RuntimeError, ValueError):
        return False


def _knowledge_root(home: Path, path: str = "", *, for_write: bool = False) -> Path:
    if path:
        root = resolve_path(path)
        if for_write:
            # Only the areas no file tool may write. `tools.write_paths`, a phase's scope and the member fence are checked per page, where a dry run writes none.
            area = _paths._always_private_area(Path(path).expanduser(), root, for_write=True)
            if area is not None:
                raise ValueError(_paths._always_private_error(area, path, for_write=True))
        return root
    return _workspace_root_for(home).joinpath(*_KNOWLEDGE_REL).resolve()


def _indexed_root(home: Path) -> Path:
    conn = open_store(home)
    try:
        stored = _stored_root(conn)
    finally:
        conn.close()
    if stored and Path(stored).is_dir():
        return Path(stored).resolve()
    return _knowledge_root(home)


def _page_at(home: Path, path: str) -> tuple[Path, Path] | None:
    if not isinstance(path, str) or not path.strip().lower().endswith(".md"):
        return None
    root = _indexed_root(home)
    raw = Path(path.strip()).expanduser()
    candidates = [raw] if raw.is_absolute() else [root / raw, raw]
    for candidate in candidates:
        try:
            page = resolve_path(str(candidate))
        except ValueError:
            continue
        if page.is_file() and page.is_relative_to(root):
            return root, page
    return None


def _rel(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def _iter_pages(root: Path) -> list[Path]:
    if not root.exists() or not root.is_dir():
        return []
    return sorted(p for p in root.rglob("*.md") if p.is_file())


def _partition_pages(root: Path) -> tuple[list[Path], list[Path]]:
    # A symlinked page pointing out of the bundle breaks every root-relative path; report it per page instead of aborting the walk.
    resolved = root.resolve()
    inside: list[Path] = []
    escaped: list[Path] = []
    for path in _iter_pages(root):
        try:
            path.resolve().relative_to(resolved)
        except ValueError:
            escaped.append(path)
        else:
            inside.append(path)
    return inside, escaped


_ESCAPED_PAGE = "page resolves outside the knowledge bundle"


def _frontmatter_parts(text: str) -> tuple[dict[str, Any], str]:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("missing YAML frontmatter block")
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        raise ValueError("unterminated YAML frontmatter block")
    raw = "\n".join(lines[1:end]).strip()
    try:
        meta = yaml.safe_load(raw) or {}
    except yaml.YAMLError as e:
        raise ValueError(f"invalid YAML frontmatter: {e}") from e
    if not isinstance(meta, dict):
        raise ValueError("frontmatter must be a mapping")
    # An unquoted ISO timestamp parses as a datetime; agents drop the quotes often enough that rejecting it costs a rewrite per page.
    if isinstance(meta.get("updated_at"), (datetime, date)):
        meta["updated_at"] = meta["updated_at"].isoformat().replace("+00:00", "Z")
    return meta, "\n".join(lines[end + 1:]).strip()


def _meta_issues(meta: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    page_type = meta.get("type")
    if page_type not in _ALLOWED_TYPES:
        issues.append(
            "frontmatter.type must be one of "
            + ", ".join(sorted(_ALLOWED_TYPES))
        )
    title = meta.get("title")
    if not isinstance(title, str) or not title.strip():
        issues.append("frontmatter.title must be a non-empty string")
    tags = meta.get("tags")
    if not isinstance(tags, list) or any(not isinstance(t, str) for t in tags):
        issues.append("frontmatter.tags must be a list of strings")
    updated_at = meta.get("updated_at")
    if not isinstance(updated_at, str) or not updated_at.strip():
        issues.append("frontmatter.updated_at must be a non-empty string")
    sources = meta.get("sources")
    if not isinstance(sources, list) or any(not isinstance(s, str) for s in sources):
        issues.append("frontmatter.sources must be a list of strings")
    return issues


def _parse_page(root: Path, path: Path, pages: set[str] | None = None) -> dict[str, Any]:
    rel = _rel(root, path)
    text = path.read_text(encoding="utf-8")
    meta, body = _frontmatter_parts(text)
    issues = _meta_issues(meta)
    if issues:
        raise ValueError("; ".join(issues))
    return {
        "path": rel,
        "meta": meta,
        "body": body,
        "text": text,
        "links": _extract_links(root, path, body, pages),
    }


def _skip_href(href: str) -> bool:
    lower = href.lower()
    return (
        not href
        or href.startswith("#")
        or "://" in href
        or lower.startswith(("mailto:", "tel:", "data:"))
    )


def _blank_line(line: str) -> str:
    body = line.rstrip("\n")
    return " " * len(body) + line[len(body):]


def _leading_width(text: str) -> int:
    width = 0
    for char in text:
        if char == " ":
            width += 1
        elif char == "\t":
            width += 4 - (width % 4)
        else:
            break
    return width


def _mask_code(body: str, *, strict: bool = False) -> str:
    # Blank out code so a link shown as an example is not read as an edge. Offsets are preserved, so callers can still edit the original text by span. Fences follow CommonMark's closing rules and are recognised inside blockquotes and list items; indented blocks count too. `strict` is for the write side: anything that might be code is masked, because abstaining costs a missed rewrite while guessing rewrites someone's sample.
    fence: tuple[str, int] | None = None
    indented = False
    previous_blank = True
    out: list[str] = []
    for line in body.splitlines(keepends=True):
        prefix, rest = _CONTAINER_RE.match(line.rstrip("\n")).groups()
        content = _LIST_MARKER_RE.sub("", rest, count=1) if strict else rest
        stripped = content.strip()
        marker = _FENCE_RE.match(stripped)
        if fence is not None:
            out.append(_blank_line(line))
            if (
                marker is not None
                and marker.group(1)[0] == fence[0]
                and len(marker.group(1)) >= fence[1]
                and not stripped[marker.end():].strip()
            ):
                fence = None
            previous_blank = False
            continue
        if marker is not None and (strict or _leading_width(content) <= 3):
            fence = (marker.group(1)[0], len(marker.group(1)))
            indented = False
            out.append(_blank_line(line))
            previous_blank = False
            continue
        blank = not stripped
        deep = _leading_width(content) >= 4
        if not blank and deep and (strict or (not prefix and (indented or previous_blank))):
            indented = True
            out.append(_blank_line(line))
            previous_blank = False
            continue
        if not blank:
            indented = False
        elif indented:
            out.append(_blank_line(line))
            previous_blank = True
            continue
        out.append(line)
        previous_blank = blank
    masked = "".join(out)
    masked = _IMAGE_RE.sub(lambda m: " " * len(m.group(0)), masked)
    return _CODE_SPAN_RE.sub(lambda m: " " * len(m.group(0)), masked)


def _ref_label(label: str) -> str:
    # CommonMark matches reference labels case-insensitively with internal whitespace collapsed.
    return _LABEL_WS_RE.sub(" ", label).strip().lower()


def _blank(text: str, span: tuple[int, int]) -> str:
    start, end = span
    return text[:start] + " " * (end - start) + text[end:]


def _resolve_href(
    root: Path, page_path: Path, raw: str, pages: set[str] | None, *, wiki: bool = False,
) -> dict[str, Any] | None:
    if _skip_href(raw):
        return None
    # Split the fragment before decoding: a literal # in a filename arrives percent-encoded.
    target_raw = unquote(raw.split("#", 1)[0].split("?", 1)[0]).strip()
    if not target_raw:
        return None
    base = page_path.parent
    if wiki and not target_raw.startswith(("./", "../")):
        target_raw = target_raw.lstrip("/")
        if not Path(target_raw).suffix:
            target_raw += ".md"
        if pages is not None:
            if "/" in target_raw:
                matches = [p for p in sorted(pages) if p.lower() == target_raw.lower()]
            else:
                stem = Path(target_raw).stem.lower()
                matches = [p for p in sorted(pages) if Path(p).stem.lower() == stem]
            if len(matches) == 1:
                return {"raw": raw, "target": matches[0], "external": False}
        base = root
    elif wiki and not Path(target_raw).suffix:
        target_raw += ".md"
    target = (base / target_raw).resolve()
    try:
        return {"raw": raw, "target": target.relative_to(root.resolve()).as_posix(), "external": False}
    except ValueError:
        return {"raw": raw, "target": target_raw, "external": True}


def _extract_links(
    root: Path, page_path: Path, body: str, pages: set[str] | None = None,
) -> list[dict[str, Any]]:
    scan = _mask_code(body)
    found: list[tuple[str, bool]] = []

    for match in _LINK_RE.finditer(scan):
        group = 1 if match.group(1) is not None else 2
        found.append((match.group(group).strip(), False))
        scan = _blank(scan, match.span())

    for match in _WIKILINK_RE.finditer(scan):
        found.append((match.group(1).strip(), True))
        scan = _blank(scan, match.span())

    definitions: dict[str, str] = {}
    for match in _REF_DEF_RE.finditer(scan):
        dest = match.group(2) if match.group(2) is not None else match.group(3)
        definitions.setdefault(_ref_label(match.group(1)), (dest or "").strip())
        scan = _blank(scan, match.span())

    if definitions:
        for match in _REF_USE_RE.finditer(scan):
            label = match.group(2) or match.group(1)
            dest = definitions.get(_ref_label(label))
            if dest:
                found.append((dest, False))

    out: list[dict[str, Any]] = []
    for raw, wiki in found:
        link = _resolve_href(root, page_path, raw, pages, wiki=wiki)
        if link is not None:
            out.append(link)
    return out


def _issue(path: str, message: str) -> dict[str, str]:
    return {"path": path, "severity": "error", "message": message}


def lint_knowledge(root: Path) -> dict[str, Any]:
    issues: list[dict[str, str]] = []
    if not root.exists() or not root.is_dir():
        return {
            "ok": False,
            "root": str(root),
            "pages": 0,
            "issues": [_issue(".", "knowledge root does not exist")],
        }

    pages, escaped = _partition_pages(root)
    for path in escaped:
        issues.append(_issue(path.relative_to(root).as_posix(), _ESCAPED_PAGE))
    page_set = {_rel(root, p) for p in pages}
    for required in _REQUIRED_FILES:
        if required not in page_set:
            issues.append(_issue(required, "required knowledge file is missing"))

    parsed: dict[str, dict[str, Any]] = {}
    inbound: dict[str, set[str]] = {rel: set() for rel in page_set}
    for path in pages:
        rel = _rel(root, path)
        try:
            parsed[rel] = _parse_page(root, path, page_set)
        except ValueError as e:
            issues.append(_issue(rel, str(e)))
            continue

    for rel, page in parsed.items():
        for link in page["links"]:
            target = link["target"]
            if link["external"] or target not in page_set:
                issues.append(_issue(rel, f"broken link: {link['raw']}"))
                continue
            if target != rel:
                inbound.setdefault(target, set()).add(rel)

    for rel in sorted(page_set):
        if rel in _REQUIRED_FILES:
            continue
        if not inbound.get(rel):
            issues.append(_issue(rel, "orphan page: no inbound links"))

    return {
        "ok": not issues,
        "root": str(root),
        "pages": len(pages),
        "issues": issues,
    }


def _get_meta(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM okf_meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def _set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO okf_meta(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


# One statement per execute: executescript() commits the open transaction, which would break the single-transaction rebuild.
_TABLE_DDL = (
    """CREATE TABLE IF NOT EXISTS okf_files (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          path TEXT NOT NULL UNIQUE,
          mtime REAL NOT NULL,
          size INTEGER NOT NULL,
          title TEXT NOT NULL,
          type TEXT NOT NULL,
          tags TEXT NOT NULL,
          updated_at TEXT NOT NULL,
          sources TEXT NOT NULL,
          fingerprint TEXT NOT NULL DEFAULT ''
        )""",
    """CREATE TABLE IF NOT EXISTS okf_chunks (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          file_id INTEGER NOT NULL,
          path TEXT NOT NULL,
          chunk_index INTEGER NOT NULL,
          content TEXT NOT NULL,
          FOREIGN KEY(file_id) REFERENCES okf_files(id) ON DELETE CASCADE
        )""",
    "CREATE INDEX IF NOT EXISTS okf_chunks_by_path ON okf_chunks(path)",
    """CREATE TABLE IF NOT EXISTS okf_links (
          source_path TEXT NOT NULL,
          target_path TEXT NOT NULL,
          raw_href TEXT NOT NULL,
          broken INTEGER NOT NULL DEFAULT 0
        )""",
    "CREATE INDEX IF NOT EXISTS okf_links_by_source ON okf_links(source_path)",
    "CREATE INDEX IF NOT EXISTS okf_links_by_target ON okf_links(target_path)",
)
_DROP_ORDER = ("okf_vec", "okf_fts", "okf_links", "okf_chunks", "okf_files")


def _create_tables(conn: sqlite3.Connection, dim: int) -> None:
    for statement in _TABLE_DDL:
        conn.execute(statement)
    conn.execute(
        f"CREATE VIRTUAL TABLE IF NOT EXISTS okf_vec USING vec0("
        f"chunk_id INTEGER PRIMARY KEY, embedding float[{dim}])"
    )
    conn.execute(
        "CREATE VIRTUAL TABLE IF NOT EXISTS okf_fts "
        "USING fts5(path UNINDEXED, title, tags, content)"
    )


def _ensure_fingerprint_column(conn: sqlite3.Connection) -> None:
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(okf_files)")}
    if "fingerprint" not in columns:
        conn.execute("ALTER TABLE okf_files ADD COLUMN fingerprint TEXT NOT NULL DEFAULT ''")


def _drop_tables(conn: sqlite3.Connection) -> None:
    for table in _DROP_ORDER:
        conn.execute(f"DROP TABLE IF EXISTS {table}")


def _ensure_schema(
    conn: sqlite3.Connection,
    dim: int,
    embedder_name: str,
    *,
    root: str | None = None,
    force: bool = False,
    index_mode: bool = False,
) -> bool:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS okf_meta "
        "(key TEXT PRIMARY KEY, value TEXT NOT NULL)"
    )
    stored_dim = _get_meta(conn, "dim")
    stored_embedder = _get_meta(conn, "embedder")
    stored_root = _get_meta(conn, "knowledge_root")
    if stored_dim is None:
        _create_tables(conn, dim)
        _set_meta(conn, "dim", str(dim))
        _set_meta(conn, "embedder", embedder_name)
        if root is not None:
            _set_meta(conn, "knowledge_root", root)
        if not index_mode:
            conn.commit()
        return False
    drift = int(stored_dim) != dim or stored_embedder != embedder_name
    if not index_mode:
        _create_tables(conn, int(stored_dim))
        if drift:
            raise EmbedderMismatch(
                f"Knowledge index was built with {stored_embedder} (dim={stored_dim}) "
                f"but current embedder is {embedder_name} (dim={dim}). "
                'Re-index: run knowledge(action="index") to rebuild.'
            )
        return False
    root_changed = root is not None and stored_root not in (None, root)
    if not (force or drift or root_changed):
        _create_tables(conn, dim)
        _ensure_fingerprint_column(conn)
        if root is not None and stored_root is None:
            _set_meta(conn, "knowledge_root", root)
        return False
    _drop_tables(conn)
    conn.execute("DELETE FROM okf_meta")
    _create_tables(conn, dim)
    _set_meta(conn, "dim", str(dim))
    _set_meta(conn, "embedder", embedder_name)
    if root is not None:
        _set_meta(conn, "knowledge_root", root)
    return True


def _delete_page(conn: sqlite3.Connection, rel_path: str) -> None:
    ids = [
        row["id"]
        for row in conn.execute(
            "SELECT id FROM okf_chunks WHERE path = ?", (rel_path,)
        )
    ]
    if ids:
        placeholders = ",".join("?" * len(ids))
        conn.execute(f"DELETE FROM okf_vec WHERE chunk_id IN ({placeholders})", ids)
        conn.execute(f"DELETE FROM okf_fts WHERE rowid IN ({placeholders})", ids)
        conn.execute("DELETE FROM okf_chunks WHERE path = ?", (rel_path,))
    conn.execute("DELETE FROM okf_links WHERE source_path = ? OR target_path = ?", (rel_path, rel_path))
    conn.execute("DELETE FROM okf_files WHERE path = ?", (rel_path,))


def _chunk_shape() -> str:
    from alpi.tools import workspace

    return f"{workspace._LINES_PER_CHUNK}:{workspace._LINE_STRIDE}:{_EMBED_BATCH}"


def _stored_chunks(conn: sqlite3.Connection, file_id: int) -> list[str]:
    return [
        row["content"]
        for row in conn.execute(
            "SELECT content FROM okf_chunks WHERE file_id = ? ORDER BY chunk_index", (file_id,)
        )
    ]


def _refresh_page_meta(
    conn: sqlite3.Connection, file_id: int, meta: dict[str, Any], mtime: float, size: int, fingerprint: str,
) -> None:
    conn.execute(
        "UPDATE okf_files SET mtime = ?, size = ?, title = ?, type = ?, tags = ?, updated_at = ?, "
        "sources = ?, fingerprint = ? WHERE id = ?",
        (
            mtime, size, meta["title"].strip(), meta["type"], json.dumps(meta["tags"]),
            meta["updated_at"], json.dumps(meta["sources"]), fingerprint, file_id,
        ),
    )
    conn.execute(
        "UPDATE okf_fts SET title = ?, tags = ? WHERE rowid IN (SELECT id FROM okf_chunks WHERE file_id = ?)",
        (meta["title"], " ".join(meta["tags"]), file_id),
    )


def _page_chunks(title: str, body: str) -> list[str]:
    content = f"# {title}\n\n{body.strip()}".strip()
    chunks = _chunk_lines(content)
    return [c[2] for c in chunks] or [title]


def index_knowledge(
    home: Path,
    root: Path,
    *,
    force: bool = False,
    embedder: embed_mod.Embedder | None = None,
    repair: bool = False,
) -> dict[str, Any]:
    embedder = embedder or embed_mod.default()
    root = root.resolve()
    conn = open_store(home)
    try:
        # Everything the rebuild checks, drops, recreates and embeds lives in one write transaction: no other indexer can retarget the store between the owner check and the act, and a failure anywhere leaves the previous index searchable.
        conn.isolation_level = None
        conn.execute("BEGIN IMMEDIATE")
        stored = _stored_root(conn)
        if not force and _root_conflict(stored, root, adopt_missing=True):
            raise _mismatch_error(str(stored), root, indexing=True)
        # Repair only the default workspace bundle, and only when the caller asked for no other root: any explicit path may be someone else's vault.
        if repair and root == _knowledge_root(home) and _repair_allowed(root):
            _ensure_bundle(root)
            _update_index(root, _orphan_pages(root))
        _ensure_schema(
            conn,
            embedder.dim,
            embedder.name,
            root=str(root),
            force=force,
            index_mode=True,
        )
        indexed = skipped = removed = added = refreshed = 0
        failed: list[dict[str, str]] = []
        seen: set[str] = set()
        parsed_pages: dict[str, dict[str, Any]] = {}

        pages, escaped = _partition_pages(root)
        page_set = {_rel(root, p) for p in pages}
        for path in escaped:
            failed.append({"path": path.relative_to(root).as_posix(), "reason": _ESCAPED_PAGE})
        for path in pages:
            rel = _rel(root, path)
            seen.add(rel)
            try:
                page = _parse_page(root, path, page_set)
            except ValueError as e:
                if conn.execute("SELECT 1 FROM okf_files WHERE path = ?", (rel,)).fetchone():
                    _delete_page(conn, rel)
                    removed += 1
                failed.append({"path": rel, "reason": str(e)})
                continue
            parsed_pages[rel] = page
            stat = path.stat()
            mtime, size = stat.st_mtime, stat.st_size
            fingerprint = hashlib.sha256(f"{_chunk_shape()}\0{page['text']}".encode("utf-8")).hexdigest()
            existing = conn.execute(
                "SELECT id, fingerprint FROM okf_files WHERE path = ?", (rel,)
            ).fetchone()
            if existing and existing["fingerprint"] == fingerprint:
                skipped += 1
                continue
            meta = page["meta"]
            chunks = _page_chunks(meta["title"], page["body"])
            if existing and _stored_chunks(conn, existing["id"]) == chunks:
                _refresh_page_meta(conn, existing["id"], meta, mtime, size, fingerprint)
                refreshed += 1
                continue
            _delete_page(conn, rel)
            cur = conn.execute(
                "INSERT INTO okf_files(path, mtime, size, title, type, tags, updated_at, sources, fingerprint) "
                "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    rel,
                    mtime,
                    size,
                    meta["title"].strip(),
                    meta["type"],
                    json.dumps(meta["tags"]),
                    meta["updated_at"],
                    json.dumps(meta["sources"]),
                    fingerprint,
                ),
            )
            file_id = cur.lastrowid
            vectors: list[list[float]] = []
            for i in range(0, len(chunks), _EMBED_BATCH):
                vectors.extend(embedder.embed(chunks[i:i + _EMBED_BATCH]))
            tags_text = " ".join(meta["tags"])
            for chunk_idx, (body, vec) in enumerate(zip(chunks, vectors, strict=True)):
                ccur = conn.execute(
                    "INSERT INTO okf_chunks(file_id, path, chunk_index, content) "
                    "VALUES(?, ?, ?, ?)",
                    (file_id, rel, chunk_idx, body),
                )
                chunk_id = ccur.lastrowid
                conn.execute(
                    "INSERT INTO okf_vec(chunk_id, embedding) VALUES(?, ?)",
                    (chunk_id, _vec_blob(vec)),
                )
                conn.execute(
                    "INSERT INTO okf_fts(rowid, path, title, tags, content) "
                    "VALUES(?, ?, ?, ?, ?)",
                    (chunk_id, rel, meta["title"], tags_text, body),
                )
                added += 1
            indexed += 1

        for row in conn.execute("SELECT path FROM okf_files").fetchall():
            rel = row["path"]
            if rel not in seen:
                _delete_page(conn, rel)
                removed += 1

        valid_page_set = set(parsed_pages)
        conn.execute("DELETE FROM okf_links")
        for rel, page in parsed_pages.items():
            for link in page["links"]:
                conn.execute(
                    "INSERT INTO okf_links(source_path, target_path, raw_href, broken) "
                    "VALUES(?, ?, ?, ?)",
                    (
                        rel,
                        link["target"],
                        link["raw"],
                        1 if link["external"] or link["target"] not in valid_page_set else 0,
                    ),
                )

        conn.commit()
        total_pages = conn.execute("SELECT COUNT(*) AS n FROM okf_files").fetchone()["n"]
        total_chunks = conn.execute("SELECT COUNT(*) AS n FROM okf_chunks").fetchone()["n"]
        return {
            "root": str(root),
            "indexed_pages": indexed,
            "skipped_pages": skipped,
            "refreshed_pages": refreshed,
            "removed_pages": removed,
            "added_chunks": added,
            "total_pages": total_pages,
            "total_chunks": total_chunks,
            "failed_pages": failed,
            "embedder": embedder.name,
            "dim": embedder.dim,
        }
    finally:
        conn.close()


def _fts_query(query: str) -> str:
    # Composed first: \w does not match a combining mark, so "configuración" typed as letter plus accent would split at each one.
    tokens = _TOKEN_RE.findall(unicodedata.normalize("NFC", query))
    return " OR ".join(f'"{token}"' for token in tokens[:12])


def _page_links(conn: sqlite3.Connection, path: str) -> list[str]:
    return [
        row["target_path"]
        for row in conn.execute(
            "SELECT target_path FROM okf_links WHERE source_path = ? AND broken = 0 "
            "ORDER BY target_path",
            (path,),
        )
    ]


def _iso_day(value: object) -> str:
    text = str(value or "").strip()
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return ""


def _row_result(
    conn: sqlite3.Connection,
    row: sqlite3.Row,
    score: float,
) -> dict[str, Any]:
    try:
        tags = json.loads(row["tags"])
    except Exception:  # noqa: BLE001
        tags = []
    return {
        "path": row["path"],
        "title": row["title"],
        "type": row["type"],
        "tags": tags,
        "updated_at": _iso_day(row["updated_at"]),
        "snippet": str(row["content"])[:_MAX_SNIPPET],
        "score": float(score),
        "links": _page_links(conn, row["path"]),
    }


def _normalized_lower_better(values: dict[str, float]) -> dict[str, float]:
    if not values:
        return {}
    low = min(values.values())
    high = max(values.values())
    if abs(high - low) < 1e-12:
        return {key: 1.0 for key in values}
    return {
        key: (high - value) / (high - low)
        for key, value in values.items()
    }


def _add_ranked_result(
    candidates: dict[str, dict[str, Any]],
    conn: sqlite3.Connection,
    row: sqlite3.Row,
    score: float,
) -> None:
    path = row["path"]
    if path not in candidates:
        candidates[path] = _row_result(conn, row, 0.0)
    candidates[path]["score"] = float(candidates[path]["score"]) + score


def search_knowledge(
    home: Path,
    query: str,
    k: int = _DEFAULT_K,
    *,
    embedder: embed_mod.Embedder | None = None,
    root: Path | None = None,
) -> list[dict[str, Any]]:
    embedder = embedder or embed_mod.default()
    conn = open_store(home)
    try:
        _ensure_schema(conn, embedder.dim, embedder.name, index_mode=False)
        conn.isolation_level = None
        conn.execute("BEGIN")
        stored = _get_meta(conn, "knowledge_root")
        if root is not None and _root_conflict(stored, root.resolve(), adopt_missing=False):
            raise _mismatch_error(str(stored), root.resolve(), indexing=False)
        if conn.execute("SELECT COUNT(*) AS n FROM okf_chunks").fetchone()["n"] == 0:
            return []
        candidates: dict[str, dict[str, Any]] = {}

        qvec = embedder.embed([query])[0]
        rows = conn.execute(
            "SELECT f.path, f.title, f.type, f.tags, f.updated_at, c.content, v.distance "
            "FROM okf_vec v JOIN okf_chunks c ON c.id = v.chunk_id "
            "JOIN okf_files f ON f.id = c.file_id "
            "WHERE v.embedding MATCH ? AND k = ? ORDER BY v.distance",
            (_vec_blob(qvec), max(k * 3, k)),
        ).fetchall()
        vector_rows: dict[str, sqlite3.Row] = {}
        vector_distances: dict[str, float] = {}
        for row in rows:
            path = row["path"]
            distance = float(row["distance"])
            if path not in vector_distances or distance < vector_distances[path]:
                vector_rows[path] = row
                vector_distances[path] = distance
        for path, score in _normalized_lower_better(vector_distances).items():
            _add_ranked_result(candidates, conn, vector_rows[path], score)

        fts = _fts_query(query)
        if fts:
            try:
                fts_rows = conn.execute(
                    "SELECT f.path, f.title, f.type, f.tags, f.updated_at, c.content, bm25(okf_fts) AS rank "
                    "FROM okf_fts JOIN okf_chunks c ON c.id = okf_fts.rowid "
                    "JOIN okf_files f ON f.id = c.file_id "
                    "WHERE okf_fts MATCH ? ORDER BY rank LIMIT ?",
                    (fts, max(k * 3, k)),
                ).fetchall()
            except sqlite3.OperationalError:
                fts_rows = []
            fts_best_rows: dict[str, sqlite3.Row] = {}
            fts_ranks: dict[str, float] = {}
            for row in fts_rows:
                path = row["path"]
                rank = float(row["rank"])
                if path not in fts_ranks or rank < fts_ranks[path]:
                    fts_best_rows[path] = row
                    fts_ranks[path] = rank
            for path, score in _normalized_lower_better(fts_ranks).items():
                _add_ranked_result(candidates, conn, fts_best_rows[path], score)

        return sorted(candidates.values(), key=lambda r: (-r["score"], r["path"]))[:k]
    finally:
        conn.close()


def _safe_rel_page(path: str) -> str:
    raw = str(path or "").strip()
    if not raw:
        raise ValueError("page path is required")
    p = Path(raw)
    if p.is_absolute() or ".." in p.parts:
        raise ValueError(f"page path must stay inside the knowledge bundle: {raw}")
    if p.name in _REQUIRED_FILES:
        raise ValueError(f"{p.name} is managed by knowledge(action='maintain')")
    if p.suffix.lower() != ".md":
        p = p.with_suffix(".md")
    clean_parts = []
    for part in p.parts:
        cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", part).strip(".-")
        if not cleaned or cleaned != part:
            raise ValueError(f"invalid path segment in {raw!r}")
        clean_parts.append(cleaned)
    return Path(*clean_parts).as_posix()


def _normalize_body_links(rel: str, body: str, known: set[str]) -> str:
    # The prompt says links resolve page-relative, but a model writing from a subfolder still reaches for the bundle-root path; point it at the page it plainly means instead of shipping a link that lints broken.
    page_dir = posixpath.dirname(rel)
    if not page_dir:
        return body
    scan = _mask_code(body, strict=True)
    edits: list[tuple[int, int, str]] = []
    for match in _LINK_RE.finditer(scan):
        group = 1 if match.group(1) is not None else 2
        raw = match.group(group).strip()
        if _skip_href(raw) or raw.startswith("/"):
            continue
        head = raw.split("#", 1)[0].split("?", 1)[0]
        target_raw = unquote(head).strip()
        if not target_raw:
            continue
        as_written = posixpath.normpath(posixpath.join(page_dir, target_raw))
        if as_written in known or target_raw not in known:
            continue
        fixed = quote(posixpath.relpath(target_raw, page_dir), safe="/")
        edits.append((match.start(group), match.end(group), fixed + raw[len(head):]))
    for start, end, replacement in reversed(edits):
        body = body[:start] + replacement + body[end:]
    return body


def _canonical_rel(root: Path, rel: str) -> str:
    # On a case-insensitive filesystem a proposed Concepts/ lands inside concepts/, so record the path the page will really take. The bundle's own names count even before the bundle exists, because creating it is what puts them there.
    standard = {name.lower(): name for name in (*_BUNDLE_FOLDERS, *_REQUIRED_FILES)}
    current = root
    parts: list[str] = []
    for segment in Path(rel).parts:
        chosen = segment
        if current.is_dir():
            for entry in current.iterdir():
                if entry.name != segment and entry.name.lower() == segment.lower():
                    chosen = entry.name
                    break
        if chosen == segment and current == root:
            chosen = standard.get(segment.lower(), segment)
        parts.append(chosen)
        current = current / chosen
    return Path(*parts).as_posix()


def _render_page(meta: dict[str, Any], body: str) -> str:
    frontmatter = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True).strip()
    return f"---\n{frontmatter}\n---\n\n{body.strip()}\n"


def _default_page(page_type: str, title: str, body: str = "") -> str:
    return _render_page(
        {
            "type": page_type,
            "title": title,
            "tags": [],
            "updated_at": _now_iso(),
            "sources": [],
        },
        body or f"# {title}\n",
    )


def _ensure_bundle(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    for folder in _BUNDLE_FOLDERS:
        (root / folder).mkdir(exist_ok=True)
    index = root / "index.md"
    if not index.exists():
        index.write_text(
            _default_page("note", "Knowledge Index", "# Knowledge Index\n\n## Pages\n"),
            encoding="utf-8",
        )
    log = root / "log.md"
    if not log.exists():
        log.write_text(
            _default_page("note", "Knowledge Log", "# Knowledge Log\n"),
            encoding="utf-8",
        )


def _read_source(path: Path, *, ocr: bool = False) -> str:
    suffix = path.suffix.lower()
    try:
        return _reader_for(suffix, ocr=ocr)(path)
    except OcrRequired as e:
        raise ValueError(str(e)) from e


def _source_ref(root: Path, source: Path | None) -> str:
    if source is None:
        return ""
    try:
        return source.resolve().relative_to(root.parent.resolve()).as_posix()
    except ValueError:
        return f"input:{source.name}"


def _resolve_source(name: str, source_path: str) -> tuple[Path, str]:
    if source_path:
        src = resolve_path(source_path)
        if not src.is_file():
            raise ValueError(f"file not found: {source_path}")
        return src, src.name
    attachments = _state.get_turn_attachments()
    if name:
        matches = [a for a in attachments if a.get("name") == name]
        if not matches:
            raise ValueError(f"no attachment named {name!r} in this turn; attach it or pass source_path")
        if len(matches) > 1:
            raise ValueError(f"multiple attachments named {name!r}; pass source_path to disambiguate")
        chosen = matches[0]
        return Path(chosen["path"]), chosen.get("name") or Path(chosen["path"]).name
    if len(attachments) == 1:
        chosen = attachments[0]
        return Path(chosen["path"]), chosen.get("name") or Path(chosen["path"]).name
    if not attachments:
        raise ValueError("no file to ingest: attach a file or pass source_path")
    names = ", ".join(a.get("name", "?") for a in attachments)
    raise ValueError(f"multiple files attached ({names}); specify which with name= or source_path=")


def _validated_source(name: str, source_path: str, *, ocr: bool) -> tuple[Path, att.Attachment]:
    src, original_name = _resolve_source(name, source_path)
    try:
        validated = att.validate([{"path": str(src), "name": original_name}])
    except att.AttachmentError as e:
        raise ValueError(str(e)) from e
    meta = validated[0]
    if att.is_image(meta.mime) and not ocr:
        raise ValueError(f"{meta.name}: images are only ingestible with ocr=true")
    return src, meta


def _parse_llm_json(text: str) -> dict[str, Any]:
    body = (text or "").strip()
    if body.startswith("```"):
        body = re.sub(r"^```(?:json)?\s*", "", body)
        body = re.sub(r"\s*```$", "", body)
    try:
        obj = json.loads(body)
    except json.JSONDecodeError as e:
        raise ValueError(f"LLM returned invalid JSON: {e}") from e
    if not isinstance(obj, dict):
        raise ValueError("LLM response must be a JSON object")
    return obj


def _strip_invisible(text: str) -> str:
    return _INVISIBLE_RE.sub("", text)


def _knowledge_safety_findings(text: str) -> list[str]:
    from alpi.scan import scan_injection, scan_memory_content

    findings = scan_memory_content(text)
    out = [
        f for f in findings
        if any(term in f.lower() for term in _SECRET_FINDING_TERMS)
    ]
    if scan_injection(text):
        out.append("prompt injection")
    return out


_READ_ONLY_REASON = (
    "existing page not rewritten: the synthesizer did not receive its full body this run "
    "(cut by the size caps or not retrieved); split the page or maintain it with a topic that retrieves it"
)


def _apply_maintenance(
    root: Path,
    proposal: dict[str, Any],
    source_ref: str,
    *,
    seen_full: frozenset[str],
) -> dict[str, Any]:
    enforce_write_paths(root.resolve(), str(root))
    for required in _REQUIRED_FILES:
        enforce_write_paths((root / required).resolve(), required)
    pages = proposal.get("pages") or []
    if not isinstance(pages, list):
        raise ValueError("proposal.pages must be a list")
    # Validate every page before writing any: a refusal halfway through used to leave earlier pages on disk, unlinked and unlogged, while the tool reported failure.
    planned: list[tuple[str, dict[str, Any], str, Path]] = []
    skipped: list[dict[str, str]] = []
    claimed: dict[str, str] = {}
    for raw_page in pages:
        if not isinstance(raw_page, dict):
            raise ValueError("each proposed page must be an object")
        rel = _canonical_rel(root, _safe_rel_page(str(raw_page.get("path") or "")))
        # Both checks belong after the fold: Index.md and a second new.md only become reserved or duplicate once they are resolved to the path they will really take.
        if Path(rel).name.lower() in _REQUIRED_FILES:
            raise ValueError(f"{Path(rel).name} is managed by knowledge(action='maintain')")
        clash = claimed.get(rel.lower())
        if clash is not None:
            raise ValueError(f"{rel}: the proposal already writes {clash}")
        claimed[rel.lower()] = rel
        page_type = str(raw_page.get("type") or "note")
        if page_type not in _ALLOWED_TYPES:
            raise ValueError(f"{rel}: invalid type {page_type!r}")
        title = _strip_invisible(str(raw_page.get("title") or Path(rel).stem.replace("-", " ").title())).strip()
        tags = raw_page.get("tags") or []
        sources = raw_page.get("sources") or []
        if source_ref and source_ref not in sources:
            sources = [*sources, source_ref]
        body = _strip_invisible(str(raw_page.get("body") or "")).strip()
        if not body:
            body = f"# {title}\n"
        meta = {
            "type": page_type,
            "title": title,
            "tags": [_strip_invisible(str(t)).strip() for t in tags if _strip_invisible(str(t)).strip()],
            "updated_at": _now_iso(),
            "sources": [_strip_invisible(str(s)).strip() for s in sources if _strip_invisible(str(s)).strip()],
        }
        target = (root / rel).resolve()
        if not target.is_relative_to(root.resolve()):
            raise ValueError(f"{rel}: resolved path escapes knowledge bundle")
        enforce_write_paths(target, rel)
        if target.is_file() and rel not in seen_full:
            skipped.append({"path": rel, "reason": _READ_ONLY_REASON})
            continue
        planned.append((rel, meta, body, target))

    known = {_rel(root, p) for p in _partition_pages(root)[0]} | {entry[0] for entry in planned}
    rendered_pages: list[tuple[str, str, Path]] = []
    for rel, meta, body, target in planned:
        rendered = _render_page(meta, _normalize_body_links(rel, body, known))
        findings = _knowledge_safety_findings(rendered)
        if findings:
            raise ValueError(f"{rel}: refused to write unsafe knowledge content: {', '.join(findings)}")
        rendered_pages.append((rel, rendered, target))

    _ensure_bundle(root)
    written: list[str] = []
    sizes: list[dict[str, Any]] = []
    for rel, rendered, target in rendered_pages:
        target.parent.mkdir(parents=True, exist_ok=True)
        bytes_before = target.stat().st_size if target.is_file() else 0
        target.write_text(rendered, encoding="utf-8")
        written.append(rel)
        sizes.append({
            "path": rel,
            "bytes_before": bytes_before,
            "bytes_after": len(rendered.encode("utf-8")),
        })

    if written:
        _update_index(root, written)
    log_text = str(proposal.get("log") or "").strip()
    _append_log(root, log_text or f"Updated {', '.join(written) if written else 'knowledge bundle'}.")
    return {"written": written, "pages": sizes, "skipped": skipped}


def _orphan_pages(root: Path) -> list[str]:
    # Mirrors lint's orphan rule exactly, so indexing repairs what lint would report and nothing else.
    pages = _partition_pages(root)[0]
    page_set = {_rel(root, p) for p in pages}
    inbound: set[str] = set()
    for path in pages:
        rel = _rel(root, path)
        try:
            parsed = _parse_page(root, path, page_set)
        except ValueError:
            continue
        for link in parsed["links"]:
            if not link["external"] and link["target"] != rel:
                inbound.add(link["target"])
    return [
        rel for rel in sorted(_rel(root, p) for p in pages)
        if rel not in _REQUIRED_FILES and rel not in inbound
    ]


def _update_index(root: Path, pages: list[str]) -> None:
    index = root / "index.md"
    if not index.exists():
        index.write_text(
            _default_page("note", "Knowledge Index", "# Knowledge Index\n\n## Pages\n"),
            encoding="utf-8",
        )
    text = index.read_text(encoding="utf-8")
    known = {_rel(root, p) for p in _partition_pages(root)[0]}
    linked = {
        link["target"] for link in _extract_links(root, index, text, known)
        if not link["external"]
    }
    additions: list[str] = []
    for rel in pages:
        if rel in linked:
            continue
        try:
            page = _parse_page(root, root / rel, known)
            title = page["meta"]["title"]
        except Exception:  # noqa: BLE001
            title = Path(rel).stem.replace("-", " ").title()
        label = _TEXT_ESCAPE_RE.sub(r"\\\1", title)
        additions.append(f"- [{label}]({quote(rel, safe='/')})")
    if additions:
        index.write_text(text.rstrip() + "\n" + "\n".join(additions) + "\n", encoding="utf-8")


def _append_log(root: Path, line: str) -> None:
    log = root / "log.md"
    if not log.exists():
        log.write_text(
            _default_page("note", "Knowledge Log", "# Knowledge Log\n"),
            encoding="utf-8",
        )
    text = log.read_text(encoding="utf-8")
    entry = f"\n- {_now_iso()} - {line.strip()}\n"
    log.write_text(text.rstrip() + entry, encoding="utf-8")


def _page_body_on_disk(root: Path, rel: str) -> str | None:
    if not rel:
        return None
    target = (root / rel).resolve()
    if not target.is_relative_to(root.resolve()) or not target.is_file():
        return None
    text = target.read_text(encoding="utf-8")
    try:
        return _frontmatter_parts(text)[1]
    except ValueError:
        return text.strip()


def _related_pages_for_prompt(root: Path, results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    budget = _MAX_RELATED_TOTAL
    for row in results:
        body = _page_body_on_disk(root, str(row.get("path") or ""))
        truncated = body is None
        if body is None:
            body = str(row.get("snippet") or "")
        cap = max(0, min(_MAX_RELATED_PAGE, budget))
        if len(body) > cap:
            body = body[:cap]
            truncated = True
        budget -= len(body)
        out.append({
            "path": row.get("path"),
            "title": row.get("title"),
            "type": row.get("type"),
            "tags": row.get("tags") or [],
            "links": row.get("links") or [],
            "body": body,
            "truncated": truncated,
        })
    return out


_MAINTAIN_PROMPT = """You maintain the user's local Markdown knowledge wiki.

Return one JSON object only, no prose and no fences:
{
  "pages": [
    {
      "path": "concepts/example.md",
      "type": "concept|project|person|source|note",
      "title": "Human title",
      "tags": ["short", "lowercase"],
      "sources": ["optional source reference"],
      "body": "# Human title\\n\\nConcise Markdown synthesis. Link other pages relative to THIS page: from projects/alpha.md write ../concepts/widget.md, from a page at the root write concepts/widget.md."
    }
  ],
  "log": "One short sentence describing the maintenance change."
}

source_excerpt is the start of the source. source_budget says how much you got: the
source has `available` characters and you were given the first `used`. When
truncated is true, do not present what you read as the whole source and say in the
page or in the log that it was cut.
related_pages carries the current full body of each existing page you may update.
A proposed body replaces the whole file: return the complete page and keep every
fact that still holds, dropping only what the source contradicts or the topic asks
to remove. Pages marked truncated=true, and existing pages not listed, are
read-only this run: link to them, never propose them.
Links resolve relative to the page holding them, as GitHub, Obsidian and VS Code
resolve them: each related_pages entry gives its path from the bundle root, so a
page one folder deep reaches it with ../.
Prefer updating a small number of durable concept/project/person/source pages.
Do not include secrets, credentials, API keys, tokens, or raw private data.
Do not create pages for ephemeral session state.
"""


SOURCE_BUDGET_CHARS = 12000


def maintain_knowledge(
    home: Path,
    root: Path,
    *,
    source_path: str = "",
    topic: str = "",
    apply: bool = True,
    ocr: bool = False,
    source_text: str | None = None,
    source_ref: str = "",
) -> dict[str, Any]:
    if apply:
        enforce_write_paths(root.resolve(), str(root))
    source = resolve_path(source_path) if source_path else None
    if source is not None and not source.is_file():
        raise ValueError(f"source file not found: {source_path}")
    if source is not None:
        try:
            validated = att.validate([{"path": str(source), "name": source.name}])
        except att.AttachmentError as e:
            raise ValueError(str(e)) from e
        if att.is_image(validated[0].mime) and not ocr:
            raise ValueError(f"{validated[0].name}: images are only ingestible with ocr=true")
    if source is None and source_text is None and not topic.strip():
        raise ValueError("source_path or topic is required")
    if source_text is None:
        source_text = _read_source(source, ocr=ocr) if source is not None else ""
    source_ref = source_ref or _source_ref(root, source)
    related = []
    if topic.strip():
        try:
            related = search_knowledge(home, topic.strip(), k=3, root=root)
        except EmbedderMismatch:
            raise
        except Exception:  # noqa: BLE001
            related = []
    related = _related_pages_for_prompt(root, related)
    cfg = cfg_mod.load(home)
    source_budget = {
        "available": len(source_text),
        "used": min(len(source_text), SOURCE_BUDGET_CHARS),
        "truncated": len(source_text) > SOURCE_BUDGET_CHARS,
    }
    messages = [
        {"role": "system", "content": _MAINTAIN_PROMPT},
        {
            "role": "user",
            "content": json.dumps({
                "topic": topic.strip(),
                "source_ref": source_ref,
                "source_excerpt": source_text[:SOURCE_BUDGET_CHARS],
                "source_budget": source_budget,
                "related_pages": related,
            }),
        },
    ]
    completion = llm.complete(messages=messages, **cfg_mod.resolve_model(cfg))
    from alpi.tools import _state as tool_state_mod
    tool_state_mod.record_completion_usage(completion)
    proposal = _parse_llm_json(completion.content)
    if not apply:
        return {"applied": False, "proposal": proposal, "source_budget": source_budget}
    seen_full = frozenset(str(p["path"]) for p in related if not p["truncated"])
    applied = _apply_maintenance(root, proposal, source_ref, seen_full=seen_full)
    lint = lint_knowledge(root)
    return {"applied": True, "proposal": proposal, "lint": lint, "source_budget": source_budget, **applied}


def ingest_knowledge(
    home: Path,
    root: Path,
    *,
    name: str = "",
    source_path: str = "",
    topic: str = "",
    apply: bool = True,
    ocr: bool = False,
) -> dict[str, Any]:
    source, meta = _validated_source(name, source_path, ocr=ocr)
    text = _read_source(source, ocr=ocr)
    result = maintain_knowledge(
        home,
        root,
        topic=topic.strip() or f"Ingest {meta.name}",
        apply=apply,
        ocr=ocr,
        source_text=text,
        source_ref=_source_ref(root, source),
    )
    result["source"] = {
        "name": meta.name,
        "mime": meta.mime,
        "size": meta.size,
        "saved": False,
    }
    return result


def _maybe_index_after_apply(home: Path, root: Path, result: dict[str, Any]) -> dict[str, Any]:
    if result.get("applied") is True:
        try:
            result["index"] = index_knowledge(home, root)
        except KnowledgeRootMismatch as e:
            result["index"] = {"skipped": str(e)}
    return result


class Knowledge(Tool):
    name = "knowledge"
    description = (
        "Work with the user's workspace knowledge wiki. Actions: search durable "
        "Markdown pages, ingest a source file into synthesized Markdown "
        "without saving the raw source, maintain pages explicitly, lint the "
        "bundle, or rebuild the derived SQLite index. Use alpi_knowledge "
        "instead for questions about alpi itself."
    )
    action_parameters = {
        "search": frozenset({"query", "k", "path"}),
        "ingest": frozenset({"name", "source_path", "topic", "path", "apply", "ocr"}),
        "maintain": frozenset({"source_path", "topic", "path", "apply", "ocr"}),
        "lint": frozenset({"path"}),
        "index": frozenset({"path", "force"}),
    }
    parameters = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["search", "ingest", "maintain", "lint", "index"],
                "description": "Operation to run.",
            },
            "query": {
                "type": "string",
                "description": "Required for action='search': the search text. Use the same language as the indexed knowledge; translate the user's request before searching when needed.",
            },
            "k": {
                "type": "integer",
                "description": "Pages to return for action='search'.",
                "default": _DEFAULT_K,
            },
            "name": {
                "type": "string",
                "description": "Attachment filename for action='ingest' when source_path is omitted.",
            },
            "source_path": {
                "type": "string",
                "description": "Source file to synthesize for action='ingest' or action='maintain'.",
            },
            "topic": {
                "type": "string",
                "description": "Topic or maintenance instruction for action='ingest' or action='maintain'.",
            },
            "path": {
                "type": "string",
                "description": "Knowledge root, default <workspace>/knowledge.",
            },
            "force": {
                "type": "boolean",
                "description": "Drop and rebuild the index for action='index'. Omit otherwise.",
            },
            "apply": {
                "type": "boolean",
                "description": "For maintain/ingest, false returns the proposal without writing. Omit otherwise.",
            },
            "ocr": {
                "type": "boolean",
                "description": "Enable OCR for scanned PDFs and image inputs during ingest/maintain. Omit otherwise.",
            },
        },
        "required": ["action"],
    }

    def run(
        self,
        action: str,
        query: str = "",
        k: int = _DEFAULT_K,
        name: str = "",
        source_path: str = "",
        topic: str = "",
        path: str = "",
        force: bool = False,
        apply: bool = True,
        ocr: bool = False,
    ) -> ToolResult:
        action = (action or "").strip().lower()
        opened = _page_at(get_home(), path) if action == "search" else None
        try:
            # ingest and maintain write pages under the root: the areas the file tools may not write are not a wiki.
            root = opened[0] if opened else _knowledge_root(get_home(), path, for_write=action in ("ingest", "maintain"))
            enforce_read_paths(root.resolve(), str(root))
        except ValueError as e:
            return ToolResult(ok=False, output="", error=str(e))
        try:
            if action == "search":
                query = query.strip() if isinstance(query, str) else ""
                if not query and opened:
                    return ToolResult(ok=True, output=json.dumps({
                        "path": _rel(*opened),
                        "content": opened[1].read_text(encoding="utf-8", errors="replace"),
                    }))
                if not query:
                    return ToolResult(ok=False, output="", error=_EMPTY_QUERY)
                if k < 1 or k > 50:
                    return ToolResult(ok=False, output="", error="k must be in [1, 50].")
                try:
                    results = search_knowledge(get_home(), query, k, root=root)
                except KnowledgeRootMismatch as e:
                    return ToolResult(
                        ok=True,
                        output=json.dumps({"results": [], "hint": str(e)}),
                    )
                if not results:
                    return ToolResult(
                        ok=True,
                        output=json.dumps({
                            "results": [],
                            "hint": 'Knowledge index is empty. Run knowledge(action="index") first.',
                        }),
                    )
                return ToolResult(ok=True, output=json.dumps({"results": results}))
            if action == "index":
                if not root.exists() or not root.is_dir():
                    return ToolResult(ok=False, output="", error=f"Not a directory: {root}")
                return ToolResult(
                    ok=True,
                    output=json.dumps(
                        index_knowledge(get_home(), root, force=force, repair=not path.strip()),
                    ),
                )
            if action == "lint":
                return ToolResult(ok=True, output=json.dumps(lint_knowledge(root)))
            if action == "maintain":
                result = maintain_knowledge(
                    get_home(),
                    root,
                    source_path=source_path,
                    topic=topic,
                    apply=apply,
                    ocr=ocr,
                )
                return ToolResult(
                    ok=True,
                    output=json.dumps(_maybe_index_after_apply(get_home(), root, result)),
                )
            if action == "ingest":
                result = ingest_knowledge(
                    get_home(),
                    root,
                    name=name,
                    source_path=source_path,
                    topic=topic,
                    apply=apply,
                    ocr=ocr,
                )
                return ToolResult(
                    ok=True,
                    output=json.dumps(_maybe_index_after_apply(get_home(), root, result)),
                )
            return ToolResult(ok=False, output="", error=f"unknown knowledge action: {action}")
        except EmbedderMismatch as e:
            return ToolResult(ok=False, output="", error=str(e))
        except KnowledgeRootMismatch as e:
            return ToolResult(ok=False, output="", error=str(e))
        except (ValueError, OSError) as e:
            return ToolResult(ok=False, output="", error=str(e))


TOOL = Knowledge
