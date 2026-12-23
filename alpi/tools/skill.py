"""skill — manage reusable skills under ~/.alpi/skills/."""

from __future__ import annotations

import math
import os
import re
import shutil
import sys
import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from alpi import skills_usage as _skills_usage
from alpi.home import get_home
from alpi.tools._policy import SKILL_AUTHORING_ACTIONS
from alpi.tools.base import Tool, ToolResult
from alpi.scan import scan_skill_body


CATEGORIES = {
    "software", "data", "research", "productivity", "communication",
    "media", "system", "finance", "personal", "creative", "security", "meta",
    "miscellaneous",
}

ALLOWED_SUBDIRS = {"scripts", "references", "assets", "secrets", "state"}

_SCOPED_WRITE_ACTIONS = SKILL_AUTHORING_ACTIONS
_NAMED_SKILL_ACTIONS = (SKILL_AUTHORING_ACTIONS - {"create"}) | {"view", "validate", "run", "test", "invoke"}
_RUN_ACTIONS = frozenset({"run", "test", "invoke"})
_NAME_HINT_MAX = 8

NO_SCAN_SUBDIRS = {"secrets", "state"}

_NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,60}$")
_FILENAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,100}$")

MAX_AGENT_SKILLS = 40
MAX_FILE_BYTES = 1_048_576
MAX_BODY_CHARS = 100_000
# Index truncation only — schema's DESC_MAX (150) is a soft warning, not a cap.
_INDEX_DESC_MAX = 200

_EDIT_PLACEHOLDER_RE = re.compile(
    r"^\s*(?:\[?pending[_ -]?view\]?|todo|tbd|\.{3}|<placeholder>)\s*$",
    re.I,
)


def all_skills(home: Path) -> list[Path]:
    root = home / "skills"
    if not root.exists():
        return []
    out: list[Path] = []
    for cat in sorted(root.iterdir()):
        if (not cat.is_dir()
                or cat.name.startswith(("_", "@", "."))):
            continue
        for skill in sorted(cat.iterdir()):
            if skill.is_dir():
                out.append(skill)
    return out


def live_skill_names(home: Path) -> set[str]:
    return {p.name for p in all_skills(home)}


def agent_skill_count(home: Path) -> int:
    n = 0
    for p in all_skills(home):
        meta = _frontmatter(p / "SKILL.md")
        if meta.get("origin") == "agent":
            n += 1
    return n


def skills_index_block(home: Path, cfg_raw: dict[str, Any] | None = None) -> str:
    """Compact skills index for system-prompt injection.

    Empty string when no user skills are installed.
    """
    from alpi.home import effective_profile_env

    user_skills = all_skills(home)
    if not user_skills:
        return ""

    if cfg_raw is None:
        cfg_raw = _load_cfg_raw(home)
    profile_env = effective_profile_env(home)

    lines = [
        "# AVAILABLE SKILLS",
        "Before reaching for general tools (web_search, terminal, "
        "research) check this list. When a skill matches the user's "
        "request, prefer it: load the SKILL.md with "
        "`skill(action='view', name=...)` and follow its instructions. "
        "Skills carry the user's preferred approach and often hold "
        "cached state from previous runs.",
        "",
    ]

    from alpi.tools import _skill_schema as _schema
    by_cat: dict[str, list[tuple[str, str]]] = {}
    for p in user_skills:
        meta = _frontmatter(p / "SKILL.md")
        # Schema-invalid skills stay out of the prompt regardless of eligibility — malformed frontmatter is unsafe to expose.
        if _schema.errors(_schema.validate_frontmatter(meta, categories=CATEGORIES)):
            continue
        eligible, _missing = skill_eligibility(meta, env=profile_env, cfg_raw=cfg_raw, folder=p.name)
        if not eligible:
            continue
        name = meta.get("name") or p.name
        desc = meta.get("description") or ""
        if len(desc) > _INDEX_DESC_MAX:
            desc = desc[: _INDEX_DESC_MAX - 1].rstrip() + "…"
        cat = meta.get("category") or p.parent.name
        by_cat.setdefault(cat, []).append((name, desc))
    for cat in sorted(by_cat):
        lines.append(f"  {cat}:")
        for name, desc in sorted(by_cat[cat]):
            lines.append(f"    - {name}: {desc}" if desc else f"    - {name}")

    return "\n".join(lines)


def _prompt_visible_skill_names(home: Path) -> list[str]:
    from alpi.home import effective_profile_env
    from alpi.tools import _skill_schema as _schema

    cfg_raw = _load_cfg_raw(home)
    env = effective_profile_env(home)
    names = []
    for path in all_skills(home):
        meta = _frontmatter(path / "SKILL.md")
        if _schema.errors(_schema.validate_frontmatter(meta, categories=CATEGORIES)):
            continue
        if skill_eligibility(meta, env=env, cfg_raw=cfg_raw, folder=path.name)[0] and _NAME_RE.match(path.name):
            names.append(path.name)
    return names


def _last_seen(entry: object) -> float:
    try:
        value = float(entry.get("last_seen") or 0.0) if isinstance(entry, dict) else 0.0
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return value if math.isfinite(value) and value > 0 else 0.0


# Names only what the prompt's skills index already shows, so a refusal never lists a skill that action=list would have to be allowed to reveal.
def _missing_name_error(home: Path, action: str) -> str:
    plain = "'name' is required"
    try:
        used = _skills_usage.load_all(home)
        seen = {name: _last_seen(used.get(name)) for name in _prompt_visible_skill_names(home)}
    except Exception:  # noqa: BLE001
        return plain
    names = sorted(seen, key=lambda n: (-seen[n], n))
    if not names:
        return plain
    shown = names[:_NAME_HINT_MAX]
    if len(names) > 1 and seen[shown[0]] > 0:
        shown[0] = f"{shown[0]} (most recent)"
    more = f", +{len(names) - len(shown)} more" if len(names) > len(shown) else ""
    listed = ", ".join(shown) + more
    if action in SKILL_AUTHORING_ACTIONS:
        return f"{plain}: {action} changes one skill, so name it — skills here: {listed}"
    if len(names) == 1:
        return f"{plain}: resend the same call with name=\"{names[0]}\""
    return f"{plain}: resend the same call with name set to the skill you mean — {listed}"


def _find_skill(home: Path, name: str):
    for p in all_skills(home):
        if p.name == name:
            return p
    return None


def _frontmatter(md_path: Path) -> dict[str, str]:
    if not md_path.exists():
        return {}
    return _frontmatter_from_text(md_path.read_text(encoding="utf-8", errors="replace"))


def _is_pinned(skill_dir: Path) -> bool:
    meta = _frontmatter(skill_dir / "SKILL.md")
    return (meta.get("pinned") or "").strip().lower() == "true"


_HEADER_YAML_MAX = 16_384
_META_VALUE_MAX = 2_000
_META_NODES_MAX = 200


def _frontmatter_lines(raw: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in raw.strip("\n").splitlines():
        # Column 0 only: an indented line belongs to the value above it and must never set a field of its own.
        if ":" in line and line[:1] not in " \t":
            k, v = line.split(":", 1)
            out[k.strip()] = "" if v.strip().startswith("#") else v.strip()
    return out


def _meta_nodes(value: object, depth: int = 0) -> int:
    if not isinstance(value, (list, dict)):
        return 1
    if depth >= 6:
        return _META_NODES_MAX + 1
    total = 1
    for item in (value.values() if isinstance(value, dict) else value):
        total += _meta_nodes(item, depth + 1)
        if total > _META_NODES_MAX:
            break
    return total


def _flat_meta_value(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return " ".join(value.split())[:_META_VALUE_MAX]
    # Counted before it is expanded: YAML aliases share one object, so a few lines can describe billions of items.
    if _meta_nodes(value) > _META_NODES_MAX:
        return ""
    if isinstance(value, list) and all(not isinstance(item, (list, dict)) for item in value):
        return ("[" + ", ".join(_flat_meta_value(item) for item in value) + "]")[:_META_VALUE_MAX]
    if isinstance(value, (list, dict)):
        try:
            return json.dumps(value, ensure_ascii=False, default=str)[:_META_VALUE_MAX]
        except (TypeError, ValueError, RecursionError):
            return ""
    return str(value)[:_META_VALUE_MAX]


def _frontmatter_from_text(text: str) -> dict[str, str]:
    if not text.startswith("---"):
        return {}
    try:
        _, raw, _ = text.split("---", 2)
    except ValueError:
        return {}
    plain = _frontmatter_lines(raw)
    if len(raw) > _HEADER_YAML_MAX:
        return plain
    try:
        from alpi import yamlfast
        parsed = yamlfast.safe_load(raw)
    except Exception:  # noqa: BLE001
        return plain
    if not isinstance(parsed, dict):
        return plain
    out: dict[str, str] = {}
    for key, value in parsed.items():
        if not isinstance(key, str):
            continue
        written = plain.get(key, "")
        quoted = len(written) >= 2 and written[0] == written[-1] and written[0] in "'\""
        # A value on its key's line stays verbatim (YAML would cut `C# code` and read `1.10` as 1.1); YAML only for quoted, block or below-line values.
        if not written or quoted or (written[0] in "|>" and not isinstance(value, (list, dict))):
            out[key] = _flat_meta_value(value)
        else:
            out[key] = written
    return out


def _parse_env_list(raw: str) -> list[str]:
    s = (raw or "").strip().strip("[]")
    if not s:
        return []
    out: list[str] = []
    for part in s.split(","):
        name = part.strip().strip("'\"")
        if name and all(c.isalnum() or c == "_" for c in name):
            out.append(name)
    return out


def _parse_str_list(raw: str) -> list[str]:
    """Permissive list-of-strings parser; no charset enforcement."""
    s = (raw or "").strip().strip("[]")
    if not s:
        return []
    out: list[str] = []
    for part in s.split(","):
        item = part.strip().strip("'\"")
        if item:
            out.append(item)
    return out


def skill_keywords(meta: dict[str, str]) -> list[str]:
    return [k.lower() for k in _parse_str_list(meta.get("keywords", ""))]


_VALID_PLATFORMS = frozenset({"macos", "linux", "windows"})

# sys.platform → ALPI canonical platform identifier
_SYS_PLATFORM_MAP = {
    "darwin": "macos",
    "linux": "linux",
    "linux2": "linux",
    "win32": "windows",
    "cygwin": "windows",
}


def _current_platform() -> str:
    return _SYS_PLATFORM_MAP.get(sys.platform, sys.platform)


_BIN_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]*$")


def _parse_bin_list(raw: str) -> list[str]:
    return [b for b in _parse_str_list(raw) if _BIN_NAME_RE.match(b)]


def _parse_config_path_list(raw: str) -> list[str]:
    return [p for p in _parse_str_list(raw) if re.match(r"^[A-Za-z_][A-Za-z0-9_.]*$", p)]


def _parse_platform_list(raw: str) -> list[str]:
    return [p.lower() for p in _parse_str_list(raw) if p.lower() in _VALID_PLATFORMS]


def _config_path_set(cfg_raw: dict[str, Any], dotted: str) -> bool:
    cur: Any = cfg_raw
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return False
        cur = cur[part]
    return cur not in (None, "", [], {})


def _load_cfg_raw(home: Path) -> dict[str, Any]:
    try:
        from alpi import config as _cfg_mod
        return _cfg_mod.load(home).raw or {}
    except Exception:  # noqa: BLE001
        return {}


def skill_requirements(meta: dict[str, str]) -> dict[str, list[str]]:
    return {
        "env": _parse_env_list(meta.get("requires_env", "")),
        "bins": _parse_bin_list(meta.get("requires_bins", "")),
        "config": _parse_config_path_list(meta.get("requires_config", "")),
        "platforms": _parse_platform_list(meta.get("platforms", "")),
    }


def skill_status(
    meta: dict[str, str],
    *,
    env: dict[str, str] | None = None,
    cfg_raw: dict[str, Any] | None = None,
    folder: str = "",
) -> tuple[str, str]:
    from alpi.tools import _skill_schema as _schema
    schema_errors = _schema.errors(
        _schema.validate_frontmatter(meta, categories=CATEGORIES)
    )
    if schema_errors:
        first = schema_errors[0]
        more = f" (+{len(schema_errors) - 1} more)" if len(schema_errors) > 1 else ""
        return ("invalid", f"{first.field}: {first.message}{more}")
    ok, missing = skill_eligibility(meta, env=env, cfg_raw=cfg_raw, folder=folder)
    if missing == [SKILL_OFF]:
        return ("inactive", SKILL_OFF)
    if not ok:
        pretty = ", ".join(m.replace("env var ", "env ") for m in missing)
        return ("inactive", f"missing {pretty}")
    return ("active", "")


_BINARY_EXTS = {
    ".sqlite", ".sqlite3", ".db", ".png", ".jpg", ".jpeg", ".gif", ".webp",
    ".pdf", ".zip", ".gz", ".tar", ".bin", ".so", ".dylib", ".wasm", ".ico",
    ".woff", ".woff2", ".ttf", ".otf", ".mp3", ".mp4", ".wav",
}
_TREE_SUBDIRS = ("scripts", "references", "assets", "secrets", "state")
_SKILL_PROSE_MAX = 32_000
_SKILL_FILE_MAX = 256_000


def _skill_ftype(name: str) -> str:
    if name == "SKILL.md":
        return "skill"
    low = name.lower()
    if low.endswith(".py"):
        return "py"
    if low.endswith(".md"):
        return "md"
    if os.path.splitext(low)[1] in _BINARY_EXTS:
        return "binary"
    return "text"


def _file_node(path: Path) -> dict[str, Any]:
    try:
        size = path.stat().st_size
    except OSError:
        size = 0
    return {"name": path.name, "kind": "file", "ftype": _skill_ftype(path.name), "size": size}


def _secrets_node(d: Path) -> dict[str, Any]:
    files = [f for f in sorted(d.iterdir()) if f.is_file() and not f.is_symlink()]
    if files:
        mode = max((f.stat().st_mode & 0o777) for f in files)
    else:
        mode = d.stat().st_mode & 0o777
    return {"name": "secrets", "kind": "dir", "locked": True, "count": len(files), "mode": format(mode, "04o")}


def skill_tree(skill_dir: Path) -> list[dict[str, Any]]:
    # symlinks skipped: a link could resolve into secrets/ or outside the skill.
    out: list[dict[str, Any]] = []
    md = skill_dir / "SKILL.md"
    if md.is_file() and not md.is_symlink():
        out.append(_file_node(md))
    for sub in _TREE_SUBDIRS:
        d = skill_dir / sub
        if not d.is_dir() or d.is_symlink():
            continue
        if sub == "secrets":
            out.append(_secrets_node(d))
            continue
        children = [_file_node(f) for f in sorted(d.iterdir())
                    if f.is_file() and not f.is_symlink() and not f.name.startswith(".")]
        out.append({"name": sub, "kind": "dir", "children": children})
    return out


def skill_dir_size(skill_dir: Path) -> int:
    total = 0
    for root, _dirs, files in os.walk(skill_dir):
        for f in files:
            try:
                total += (Path(root) / f).stat().st_size
            except OSError:
                pass
    return total


def _skill_prose(text: str) -> str:
    if not text.startswith("---"):
        return text
    lines = text.splitlines()
    for i, line in enumerate(lines[1:], start=1):
        if line.strip() == "---":
            return "\n".join(lines[i + 1:]).lstrip("\n")
    return text


def skill_detail_payload(
    skill_md: Path,
    *,
    category: str | None,
    name: str,
    env: dict[str, str] | None = None,
    cfg_raw: dict[str, Any] | None = None,
) -> dict[str, Any]:
    skill_dir = skill_md.parent
    if skill_md.is_symlink() or skill_dir.is_symlink():
        raise PermissionError("symlinked skill is not readable")
    try:
        text = skill_md.read_text(encoding="utf-8")
    except OSError:
        text = ""
    meta = _frontmatter_from_text(text)
    status, reason = skill_status(meta, env=env, cfg_raw=cfg_raw, folder=skill_dir.name)
    reqs = skill_requirements(meta)
    env_map = env if env is not None else os.environ
    requires: list[dict[str, Any]] = []
    for var in reqs["env"]:
        requires.append({"name": var, "kind": "env", "resolved": bool(env_map.get(var))})
    for bin_name in reqs["bins"]:
        requires.append({"name": bin_name, "kind": "bin", "resolved": shutil.which(bin_name, path=env_map.get("PATH")) is not None})
    for path in reqs["config"]:
        resolved = bool(cfg_raw is not None and _config_path_set(cfg_raw, path))
        requires.append({"name": path, "kind": "config", "resolved": resolved})
    body = _skill_prose(text)
    if len(body) > _SKILL_PROSE_MAX:
        body = body[:_SKILL_PROSE_MAX] + "\n\n…(truncated)"
    return {
        "category": category,
        "name": name,
        "description": meta.get("description") or "",
        "path": str(skill_md),
        "version": (meta.get("version") or "").strip(),
        "origin": (meta.get("origin") or "user").strip().lower(),
        "created_at": (meta.get("created_at") or "").strip(),
        "status": status,
        "reason": reason,
        "requires": requires,
        "platforms": reqs["platforms"],
        "tools": sorted(_parse_str_list(meta.get("tools", "")), key=lambda t: "__" in t),
        "keywords": skill_keywords(meta),
        "tree": skill_tree(skill_dir),
        "size": skill_dir_size(skill_dir),
        "body": body,
    }


def skill_file_read(skill_dir: Path, relpath: str) -> dict[str, Any]:
    """Read one file under a skill dir for the explorer. ``secrets/`` is never readable."""
    parts = [p for p in (relpath or "").strip().lstrip("/").split("/") if p]
    if not parts:
        raise ValueError("path required")
    if len(parts) == 1:
        if parts[0] != "SKILL.md":
            raise ValueError("only SKILL.md is readable at the skill root")
        target = skill_dir / "SKILL.md"
    elif len(parts) == 2:
        sub, fn = parts
        if sub == "secrets":
            raise PermissionError("secrets are not readable")
        if sub not in ALLOWED_SUBDIRS or not _FILENAME_RE.match(fn):
            raise ValueError(f"invalid path: {relpath}")
        target = skill_dir / sub / fn
    else:
        raise ValueError("path must be 'SKILL.md' or '<subdir>/<file>'")
    if target.is_symlink() or target.parent.is_symlink():
        raise PermissionError("symlinks are not followed")
    resolved = target.resolve()
    root = skill_dir.resolve()
    if root not in resolved.parents:
        raise ValueError("path escapes skill directory")
    if resolved == root / "secrets" or root / "secrets" in resolved.parents:
        raise PermissionError("secrets are not readable")
    if not target.is_file():
        raise FileNotFoundError(relpath)
    size = target.stat().st_size
    node: dict[str, Any] = {
        "name": target.name,
        "path": "/".join(parts),
        "ftype": _skill_ftype(target.name),
        "size": size,
        "binary": False,
    }
    raw = target.read_bytes()[: _SKILL_FILE_MAX + 1]
    truncated = len(raw) > _SKILL_FILE_MAX
    chunk = raw[:_SKILL_FILE_MAX]
    if b"\x00" in chunk:
        node["binary"] = True
        return node
    try:
        node["text"] = chunk.decode("utf-8")
    except UnicodeDecodeError:
        node["binary"] = True
        return node
    node["truncated"] = truncated
    return node


def _declared_env_for_skill(skill_dir: Path) -> set[str]:
    meta = _frontmatter(skill_dir / "SKILL.md")
    return set(_parse_env_list(meta.get("requires_env", ""))) | set(
        _parse_env_list(meta.get("env", ""))
    )


SKILL_OFF = "turned off for this profile (skills.disabled in config.yaml)"
SKILL_OFF_TO_AGENT = "turned off by the owner for this profile; do not try to turn it back on or work around it"


def disabled_skill_names(cfg_raw: dict[str, Any] | None) -> frozenset[str]:
    skills = (cfg_raw or {}).get("skills")
    listed = skills.get("disabled") if isinstance(skills, dict) else None
    if isinstance(listed, str):
        listed = [listed]
    if not isinstance(listed, list):
        return frozenset()
    return frozenset(str(name).strip() for name in listed if str(name).strip())


def skill_eligibility(
    meta: dict[str, str],
    *,
    env: dict[str, str] | None = None,
    cfg_raw: dict[str, Any] | None = None,
    folder: str = "",
) -> tuple[bool, list[str]]:
    """``(ok, [reasons, …])`` — eligible iff every declared requires_* resolves now.

    ``requires_env`` / ``requires_bins`` / ``platforms`` are always checked.
    ``requires_config`` is checked only when ``cfg_raw`` is passed; legacy
    callers that omit it skip the config check rather than silently hiding
    skills that depend on profile config keys.
    """
    # Keyed on the folder, the name every lookup uses: the frontmatter name is the agent's to edit.
    if cfg_raw is not None and folder and folder in disabled_skill_names(cfg_raw):
        return (False, [SKILL_OFF])
    env_map = env if env is not None else os.environ
    reqs = skill_requirements(meta)
    missing: list[str] = []

    for var in reqs["env"]:
        if not env_map.get(var):
            missing.append(f"env var {var}")

    for bin_name in reqs["bins"]:
        if shutil.which(bin_name, path=env_map.get("PATH")) is None:
            missing.append(f"binary {bin_name}")

    if reqs["platforms"]:
        current = _current_platform()
        if current not in reqs["platforms"]:
            missing.append(
                f"platform {'/'.join(reqs['platforms'])} (this is {current})"
            )

    if cfg_raw is not None and reqs["config"]:
        for path in reqs["config"]:
            if not _config_path_set(cfg_raw, path):
                missing.append(f"config key {path}")

    return (not missing, missing)


def _atomic_write(path: Path, content: str, mode: int = 0o644) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(content)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def _ensure_gitignore(skill_dir: Path) -> None:
    gi = skill_dir / ".gitignore"
    if not gi.exists():
        _atomic_write(gi, "secrets/\nstate/\n")


def _check_size(subdir: str, content: str) -> str | None:
    encoded = content.encode("utf-8", errors="replace")
    if len(encoded) > MAX_FILE_BYTES:
        return f"file too large ({len(encoded):,} bytes); limit is {MAX_FILE_BYTES:,}"
    return None


def _require_confirmation(
    skill_dir: Path, confirm_user_skill: bool,
) -> str | None:
    origin = _frontmatter(skill_dir / "SKILL.md").get("origin", "user")
    if origin != "agent" and not confirm_user_skill:
        return (
            f"{skill_dir.name} is origin: {origin}. Pass "
            "confirm_user_skill=true to modify."
        )
    return None


class Skill(Tool):
    name = "skill"
    description = (
        "Save, load, or maintain a reusable recipe. Use when a multi-step "
        "workflow would otherwise have to be re-explained next time, or when "
        "you discover a non-trivial approach worth preserving. Layout, "
        "frontmatter, script conventions and the per-skill database are in "
        "`alpi_knowledge(topic='skills')`; read it before `create`.\n"
        "\n"
        "Skills live under ~/.alpi/skills/<category>/<name>/: a REQUIRED "
        "SKILL.md plus flat optional subdirs scripts/, references/, assets/, "
        "secrets/ (0700, scanner skipped) and state/ (runtime data, scanner "
        "skipped). Scripts resolve secrets/ and state/ relative to "
        "Path(__file__).parent.parent, never via $HOME.\n"
        "\n"
        "Actions:\n"
        "  create      — new skill; scans the body; live immediately.\n"
        "  edit        — replace the whole SKILL.md prose; frontmatter kept. "
        "No `---` lines in `body`; use `set_meta` for metadata. To add "
        "prose, `view` first and send the full new body, or `patch`.\n"
        "  set_meta    — update frontmatter fields (`fields={...}`); other "
        "keys untouched; schema-validated.\n"
        "  patch       — replace a unique old_string in SKILL.md (no subdir/"
        "filename) or in a subdir file (subdir + filename).\n"
        "  add_file    — write a file under a subdir (scanner runs except "
        "secrets/ and state/).\n"
        "  remove_file — remove one file from a subdir.\n"
        "  delete      — archive to skills/.archive/ (recoverable); pinned "
        "skills refuse until unpinned via `set_meta`.\n"
        "  list / view — list skills; view SKILL.md or one file (with file= "
        "the output starts with absolute_path: use it to run scripts).\n"
        "  validate    — cheap checks on scripts/*.py (syntax, imports, OAuth "
        "race, port coherence); reports only.\n"
        "  reset_state — wipe <skill>/state/.\n"
        "  (to run a skill use the `skill_run` tool; never recreate a run.py "
        "by hand through `terminal`)\n"
        "  test        — run scripts/run.py and check stdout against "
        "`output_schema`; scripted skills only.\n"
        "  invoke      — skill-to-skill call; scripted skills with "
        "`output_schema` only; stdout must be JSON matching it.\n"
        "\n"
        "Write scripts/run.py only for deterministic local Python. A skill "
        "that needs agent tools or MCP methods (`memory`, `schedule`, "
        "`email`, `bitbucket__…`) stays prose-only: `skill_run` returns its "
        "SKILL.md and you call the real tools. Structured state goes through "
        "the `db` tool.\n"
        "\n"
        "NEVER use `edit_file`/`write_file` on paths inside a skill "
        "directory; they bypass the scanner. User-owned skills (origin: "
        "user) need confirm_user_skill=true for edit, patch, add_file, "
        "remove_file and delete."
    )
    # In a flat schema only `action` can be required, so a profile that may only run skills must not see the authoring parameters: a cheap model fills them in place of `args`.
    action_parameters = {
        "list": frozenset(),
        "view": frozenset({"name", "file"}),
        "create": frozenset({"name", "body", "category", "description", "requires_env", "requires_bins", "requires_config", "platforms", "tools", "keywords", "output_schema"}),
        "edit": frozenset({"name", "body", "confirm_user_skill"}),
        "patch": frozenset({"name", "subdir", "filename", "old_string", "new_string", "confirm_user_skill"}),
        "add_file": frozenset({"name", "subdir", "filename", "content", "confirm_user_skill"}),
        "remove_file": frozenset({"name", "subdir", "filename", "confirm_user_skill"}),
        "delete": frozenset({"name", "confirm_user_skill"}),
        "validate": frozenset({"name"}),
        "reset_state": frozenset({"name", "confirm_user_skill"}),
        "set_meta": frozenset({"name", "fields", "confirm_user_skill", "category", "description", "requires_env", "requires_bins", "requires_config", "platforms", "tools", "keywords", "output_schema"}),
        "run": frozenset({"name", "args"}),
        "test": frozenset({"name", "args"}),
        "invoke": frozenset({"name", "args"}),
    }
    parameters = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": [
                    "create", "edit", "patch", "add_file", "remove_file",
                    "delete", "list", "view", "validate", "reset_state",
                    "set_meta", "run", "test", "invoke",
                ],
            },
            "name": {"type": "string", "description": "Skill name (kebab-case)."},
            "category": {"type": "string", "enum": sorted(CATEGORIES)},
            "description": {
                "type": "string",
                "description": "One line, ≤150 chars, starts with a verb (create only).",
            },
            "body": {
                "type": "string",
                "description": "SKILL.md body (create / edit).",
            },
            "requires_env": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "Env vars the skill needs to run. ENFORCED at "
                    "system-prompt build time: a skill missing any of "
                    "these is hidden from the LLM until the user "
                    "populates ~/.alpi/.env. Surfaced in "
                    "skill(action='list') with an [inactive: …] tag."
                ),
                "default": [],
            },
            "requires_bins": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "Executables the skill needs on PATH (e.g. 'gh', "
                    "'ffmpeg', 'sqlite3'). Same enforcement as "
                    "requires_env: missing bins hide the skill from "
                    "the prompt; surfaced in list with [inactive: …]."
                ),
                "default": [],
            },
            "requires_config": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "Profile config keys (dotted paths, e.g. "
                    "'home_assistant.url') the user must set explicitly "
                    "in ``~/.alpi/config.yaml``. Only user-written keys "
                    "count — alpi defaults do not satisfy this gate. "
                    "Missing keys hide the skill from the prompt."
                ),
                "default": [],
            },
            "platforms": {
                "type": "array",
                "items": {"type": "string", "enum": ["macos", "linux", "windows"]},
                "description": (
                    "Operating systems where the skill works. Empty list "
                    "= portable. Skills declaring platforms incompatible "
                    "with the current OS are hidden from the prompt."
                ),
                "default": [],
            },
            "tools": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "Minimal list of tools this skill actually calls "
                    "(create only). Metadata only — it's NOT enforced at "
                    "runtime. Include ONLY the tools the body strictly "
                    "needs; do not pad with tools that MIGHT be useful. "
                    "Example: a skill that runs a shell command "
                    "and emails one message is `['terminal', "
                    "'email']`, nothing more."
                ),
                "default": [],
            },
            "keywords": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "Optional lowercase tokens that boost this skill in "
                    "the system-prompt index when the user's message "
                    "mentions one. Helps small models with discovery; "
                    "big models pick from descriptions just fine. Use "
                    "concrete domain terms (e.g. ['whoop', 'workout']) "
                    "— common verbs (do, run, fetch) match too often."
                ),
                "default": [],
            },
            "output_schema": {
                "type": "string",
                "description": (
                    "Optional one-line JSON schema for stdout produced by "
                    "scripts/run.py. Use a small JSON Schema subset: "
                    "`type`, `properties`, `required`, `items`, `enum`."
                ),
                "default": "",
            },
            "subdir": {
                "type": "string",
                "enum": sorted(ALLOWED_SUBDIRS),
                "description": "Subdirectory (add_file / remove_file / patch).",
            },
            "filename": {
                "type": "string",
                "description": "Flat filename under subdir (add_file / remove_file / patch).",
            },
            "content": {
                "type": "string",
                "description": "File contents (add_file only).",
            },
            "old_string": {
                "type": "string",
                "description": "Exact string to find (patch only). Must be unique in the file.",
            },
            "new_string": {
                "type": "string",
                "description": "Replacement (patch only).",
            },
            "file": {
                "type": "string",
                "description": "Skill file to view (view only). Empty → SKILL.md. "
                               "Otherwise '<subdir>/<filename>'.",
            },
            "confirm_user_skill": {
                "type": "boolean",
                "description": "Required for edits/deletes on an origin: user skill.",
                "default": False,
            },
            "fields": {
                "type": "object",
                "description": (
                    "Frontmatter fields to overwrite (set_meta only). "
                    "Each key replaces the same-named line in the "
                    "existing frontmatter; keys not provided keep "
                    "their current value. List values are written as "
                    "Python repr (``['a', 'b']``) for round-trip "
                    "compatibility with the existing parser."
                ),
                "additionalProperties": True,
            },
            "args": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "CLI arguments forwarded to scripts/run.py (run / test / "
                    "invoke), which take only `name` and `args`."
                ),
                "default": [],
            },
        },
        "required": ["action"],
    }

    def run(
        self,
        action: str,
        name: str = "",
        category: str = "",
        description: str = "",
        body: str = "",
        requires_env: list[str] | None = None,
        requires_bins: list[str] | None = None,
        requires_config: list[str] | None = None,
        platforms: list[str] | None = None,
        tools: list[str] | None = None,
        keywords: list[str] | None = None,
        output_schema: str = "",
        fields: dict | None = None,
        subdir: str = "",
        filename: str = "",
        content: str = "",
        old_string: str = "",
        new_string: str = "",
        file: str = "",
        confirm_user_skill: bool = False,
        args: list[str] | None = None,
    ) -> ToolResult:
        home = get_home()
        result = None
        if action in _RUN_ACTIONS and not args:
            stray = [key for key, value in (
                ("category", category), ("description", description), ("body", body),
                ("requires_env", requires_env), ("requires_bins", requires_bins),
                ("requires_config", requires_config), ("platforms", platforms), ("tools", tools),
                ("keywords", keywords), ("output_schema", output_schema), ("fields", fields),
                ("subdir", subdir), ("filename", filename), ("content", content),
                ("old_string", old_string), ("new_string", new_string), ("file", file),
                ("confirm_user_skill", confirm_user_skill),
            ) if _given(value)]
            result = _stray_run_refusal(home, action, name, stray) if stray else None
        if result is None:
            result = self._dispatch(
                home, action, name, category, description, body,
                requires_env, requires_bins, requires_config, platforms,
                tools, keywords, output_schema, fields, subdir, filename,
                content, old_string, new_string, file, confirm_user_skill,
                args,
            )
        _record_skill_usage(home, action, name, result.ok)
        return result

    def _dispatch(
        self, home, action, name, category, description, body,
        requires_env, requires_bins, requires_config, platforms,
        tools, keywords, output_schema, fields, subdir, filename,
        content, old_string, new_string, file, confirm_user_skill,
        args,
    ) -> ToolResult:
        # Skill files never sit inside a phase's declared paths, so scope means no skill writes.
        if action in _SCOPED_WRITE_ACTIONS and os.environ.get("ALPI_WORKGROUP_WRITE_SCOPE") is not None:
            return ToolResult(
                ok=False, output="",
                error=(
                    "skill files are outside the active phase boundary; "
                    "during a pipeline turn only the declared phase paths accept writes"
                ),
            )
        if action == "list":
            return _list(home)
        if action in _NAMED_SKILL_ACTIONS and not (isinstance(name, str) and name.strip()):
            return ToolResult(ok=False, output="", error=_missing_name_error(home, action))
        if action == "view":
            return _view(home, name, file)
        if action == "create":
            return _create(home, name, category, description, body,
                           requires_env or [], tools or [],
                           keywords or [], output_schema,
                           requires_bins=requires_bins or [],
                           requires_config=requires_config or [],
                           platforms=platforms or [])
        if action == "edit":
            return _edit(home, name, body, confirm_user_skill)
        if action == "patch":
            return _patch(home, name, subdir, filename, old_string,
                          new_string, confirm_user_skill)
        if action == "add_file":
            return _add_file(home, name, subdir, filename, content,
                             confirm_user_skill)
        if action == "remove_file":
            return _remove_file(home, name, subdir, filename,
                                confirm_user_skill)
        if action == "delete":
            return _delete(home, name, confirm_user_skill)
        if action == "validate":
            return _validate(home, name)
        if action == "reset_state":
            return _reset_state(home, name, confirm_user_skill)
        if action == "run":
            return _run(home, name, args or [])
        if action == "test":
            return _test(home, name, args or [])
        if action == "invoke":
            return _invoke(home, name, args or [])
        if action == "set_meta":
            meta_fields = dict(fields or {})
            if description:
                meta_fields["description"] = description
            if category:
                meta_fields["category"] = category
            if requires_env is not None:
                meta_fields["requires_env"] = requires_env
            if requires_bins is not None:
                meta_fields["requires_bins"] = requires_bins
            if requires_config is not None:
                meta_fields["requires_config"] = requires_config
            if platforms is not None:
                meta_fields["platforms"] = platforms
            if tools is not None:
                meta_fields["tools"] = tools
            if keywords is not None:
                meta_fields["keywords"] = keywords
            if output_schema:
                meta_fields["output_schema"] = output_schema
            return _set_meta(home, name, meta_fields, confirm_user_skill)
        return ToolResult(ok=False, output="", error=f"unknown action: {action}")


def _state_tag(
    meta: dict[str, str],
    *,
    env: dict[str, str] | None = None,
    cfg_raw: dict[str, Any] | None = None,
    folder: str = "",
) -> str:
    """``""`` | ``[invalid: …]`` | ``[inactive: …]``; runtime ``broken`` lives in ``validate``."""
    from alpi.tools import _skill_schema as _schema
    schema_errors = _schema.errors(
        _schema.validate_frontmatter(meta, categories=CATEGORIES)
    )
    if schema_errors:
        first = schema_errors[0]
        more = f", +{len(schema_errors) - 1} more" if len(schema_errors) > 1 else ""
        return f"  [invalid: {first.field} ({first.message}){more}]"
    ok, missing = skill_eligibility(meta, env=env, cfg_raw=cfg_raw, folder=folder)
    if missing == [SKILL_OFF]:
        return f"  [off: {SKILL_OFF_TO_AGENT}]"
    if not ok:
        return f"  [inactive: missing {', '.join(missing)}]"
    return ""


def _list(home: Path) -> ToolResult:
    """List every skill tagged via ``_state_tag``; ``validate`` runs the deeper checks."""
    from alpi.home import effective_profile_env
    cfg_raw = _load_cfg_raw(home)
    env = effective_profile_env(home)
    lines: list[str] = []
    root = home / "skills"
    if root.exists():
        for cat in sorted(root.iterdir()):
            if (not cat.is_dir()
                    or cat.name.startswith(("_", "@", "."))):
                continue
            skill_dirs = sorted(s for s in cat.iterdir() if s.is_dir())
            if not skill_dirs:
                continue
            lines.append(f"{cat.name}:")
            for s in skill_dirs:
                meta = _frontmatter(s / "SKILL.md")
                lines.append(f"  - {s.name}{_state_tag(meta, env=env, cfg_raw=cfg_raw, folder=s.name)}")
    if not lines:
        lines.append("(no skills)")
    return ToolResult(ok=True, output="\n".join(lines))


_SECRETS_UNREADABLE = "a skill's secrets/ is not readable; its scripts read it at run time"


def _protected_target(skill_dir: Path, target: Path, label: str) -> str | None:
    from alpi.tools._paths import _always_private_area, _is_sensitive
    try:
        resolved = target.resolve()
        typed = skill_dir.resolve() / target.relative_to(skill_dir)
    except (OSError, RuntimeError, ValueError):
        return f"{label} cannot be resolved and is not readable"
    secrets = skill_dir / "secrets"
    folded = {str(skill_dir.resolve() / "secrets").casefold()}
    try:
        folded.add(str(secrets.resolve()).casefold())
    except (OSError, RuntimeError):
        pass
    for parent in resolved.parents:
        if str(parent).casefold() in folded:
            return _SECRETS_UNREADABLE
        try:
            if secrets.exists() and os.path.samefile(parent, secrets):
                return _SECRETS_UNREADABLE
        except OSError:
            continue
    if resolved != typed and (_is_sensitive(resolved) or _always_private_area(target, resolved, for_write=False)):
        return f"{label} links to a protected file and is not readable"
    return None


def _view(home: Path, name: str, file: str) -> ToolResult:
    if not name:
        return ToolResult(ok=False, output="", error="'name' is required")
    skill_dir = _find_skill(home, name)
    if skill_dir is None:
        return ToolResult(ok=False, output="", error=f"skill not found: {name}")
    if not file:
        target = skill_dir / "SKILL.md"
    else:
        if "/" not in file:
            return ToolResult(
                ok=False, output="",
                error="file must be '<subdir>/<filename>' (e.g. 'references/foo.md')",
            )
        sub, _, fn = file.partition("/")
        if sub not in ALLOWED_SUBDIRS or not _FILENAME_RE.match(fn):
            return ToolResult(ok=False, output="", error=f"invalid file: {file}")
        if sub == "secrets":
            return ToolResult(ok=False, output="", error=_SECRETS_UNREADABLE)
        target = skill_dir / sub / fn
    refused = _protected_target(skill_dir, target, file or "SKILL.md")
    if refused:
        return ToolResult(ok=False, output="", error=refused)
    if not target.is_file():
        return ToolResult(ok=False, output="", error=f"not found: {file or 'SKILL.md'}")
    try:
        body = target.read_text()
    except (OSError, UnicodeDecodeError) as e:
        return ToolResult(ok=False, output="", error=f"read failed: {e}")
    if not file:
        # ``env`` is legacy alias for ``requires_env`` — both forwarded to terminal subprocess.
        from alpi.tools import _state
        meta = _frontmatter_from_text(body)
        env_decl = _parse_env_list(meta.get("requires_env", ""))
        env_decl += _parse_env_list(meta.get("env", ""))
        if env_decl:
            _state.add_skill_env(env_decl)
        return ToolResult(ok=True, output=body, source="skill")
    body = f"absolute_path: {target}\n\n{body}"
    return ToolResult(ok=True, output=body)


def _create(
    home: Path,
    name: str,
    category: str,
    description: str,
    body: str,
    requires_env: list[str],
    tools: list[str],
    keywords: list[str],
    output_schema: str,
    *,
    requires_bins: list[str] | None = None,
    requires_config: list[str] | None = None,
    platforms: list[str] | None = None,
) -> ToolResult:
    from alpi.tools import _skill_schema as _schema

    requires_bins = list(requires_bins or [])
    requires_config = list(requires_config or [])
    platforms = [p.lower() for p in (platforms or [])]

    if not body:
        return ToolResult(ok=False, output="", error="'body' is required")
    if len(body) > MAX_BODY_CHARS:
        return ToolResult(ok=False, output="",
                          error=f"body too long ({len(body)}); limit is {MAX_BODY_CHARS}")
    # The header may leave `category` out, but a new skill needs the folder it is created in.
    if not (category or "").strip():
        return ToolResult(ok=False, output="", error=f"category: required to create a skill; one of: {sorted(CATEGORIES)}")

    pseudo_meta = {
        "name": name,
        "description": description,
        "category": category,
        "requires_env": str(list(requires_env)),
        "requires_bins": str(requires_bins),
        "requires_config": str(requires_config),
        "platforms": str(platforms),
        "tools": str(list(tools)),
        "keywords": str(list(keywords)),
        "output_schema": output_schema,
    }
    issues = _schema.validate_frontmatter(pseudo_meta, categories=CATEGORIES)
    blocking = _schema.errors(issues)
    if blocking:
        return ToolResult(
            ok=False, output="",
            error="invalid frontmatter:\n" + _schema.render_issues(blocking),
        )
    schema_warnings = _schema.warnings(issues)

    flags = scan_skill_body(body, allowed_env=set(requires_env))
    if flags:
        return ToolResult(ok=False, output="",
                          error=f"security scan blocked skill: {', '.join(flags)}")

    if name in live_skill_names(home):
        return ToolResult(ok=False, output="",
                          error=f"skill already exists: {name}. Edit it instead.")
    agent_count = agent_skill_count(home)
    if agent_count >= MAX_AGENT_SKILLS:
        return ToolResult(
            ok=False, output="",
            error=(f"too many agent-created skills ({agent_count}/{MAX_AGENT_SKILLS}). "
                   f"Ask the user to prune with /skills first."),
        )

    skill_dir = home / "skills" / category / name
    skill_dir.mkdir(parents=True)

    frontmatter = [
        "---",
        f"name: {name}",
        f"description: {description}",
        f"category: {category}",
        "version: 0.1.0",
        "origin: agent",
        f"requires_env: {list(requires_env)}",
    ]
    if requires_bins:
        frontmatter.append(f"requires_bins: {requires_bins}")
    if requires_config:
        frontmatter.append(f"requires_config: {requires_config}")
    if platforms:
        frontmatter.append(f"platforms: {platforms}")
    frontmatter.extend([
        f"tools: {list(tools)}",
        f"keywords: {[k.lower() for k in keywords]}",
        f"created_at: {date.today().isoformat()}",
    ])
    if output_schema:
        frontmatter.append(f"output_schema: {output_schema}")
    frontmatter.extend(["---", ""])
    _atomic_write(skill_dir / "SKILL.md", "\n".join(frontmatter) + body.strip() + "\n")
    _ensure_gitignore(skill_dir)

    if requires_env:
        example = "\n".join(f"{k}=" for k in requires_env) + "\n"
        _atomic_write(skill_dir / ".env.example", example)

    base_msg = (
        f"Created skill '{name}' (category: {category}) at {skill_dir}. "
        f"It is live immediately. Use `skill(action='add_file', ...)` "
        f"to flesh out scripts/references/assets/secrets."
    )
    if schema_warnings:
        base_msg += (
            "\n\nschema warnings (non-blocking — consider `skill(action='edit')` to fix):\n"
            + _schema.render_issues(schema_warnings)
        )
    return ToolResult(
        ok=True,
        output=_annotate_with_validation(base_msg, skill_dir),
    )


def _add_file(
    home: Path,
    name: str,
    subdir: str,
    filename: str,
    content: str,
    confirm_user_skill: bool,
) -> ToolResult:
    skill_dir = _find_skill(home, name)
    if skill_dir is None:
        return ToolResult(ok=False, output="", error=f"skill not found: {name}")

    err = _require_confirmation(skill_dir, confirm_user_skill)
    if err:
        return ToolResult(ok=False, output="", error=err)

    if subdir not in ALLOWED_SUBDIRS:
        return ToolResult(
            ok=False, output="",
            error=f"subdir must be one of {sorted(ALLOWED_SUBDIRS)}",
        )
    if not filename or not _FILENAME_RE.match(filename):
        return ToolResult(
            ok=False, output="",
            error=("filename must be flat (no '/'), start with alphanumeric, "
                   "only [a-zA-Z0-9._-], ≤100 chars"),
        )
    if not content:
        return ToolResult(ok=False, output="", error="'content' is required")

    size_err = _check_size(subdir, content)
    if size_err:
        return ToolResult(ok=False, output="", error=size_err)

    if subdir not in NO_SCAN_SUBDIRS:
        flags = scan_skill_body(
            content,
            allowed_env=_declared_env_for_skill(skill_dir),
        )
        if flags:
            return ToolResult(
                ok=False, output="",
                error=f"security scan blocked file: {', '.join(flags)}",
            )

    if subdir == "scripts" and filename.endswith(".py"):
        osv_err = _osv_scan_python(content)
        if osv_err:
            return ToolResult(ok=False, output="", error=osv_err)

    sub_path = skill_dir / subdir
    if subdir == "secrets":
        sub_path.mkdir(mode=0o700, exist_ok=True)
    else:
        sub_path.mkdir(exist_ok=True)

    file_path = sub_path / filename
    mode = 0o600 if subdir == "secrets" else 0o644
    _atomic_write(file_path, content, mode=mode)
    return ToolResult(
        ok=True,
        output=_annotate_with_validation(f"wrote {file_path}", skill_dir),
    )


def _remove_file(
    home: Path,
    name: str,
    subdir: str,
    filename: str,
    confirm_user_skill: bool,
) -> ToolResult:
    skill_dir = _find_skill(home, name)
    if skill_dir is None:
        return ToolResult(ok=False, output="", error=f"skill not found: {name}")

    err = _require_confirmation(skill_dir, confirm_user_skill)
    if err:
        return ToolResult(ok=False, output="", error=err)

    if subdir not in ALLOWED_SUBDIRS:
        return ToolResult(
            ok=False, output="",
            error=f"subdir must be one of {sorted(ALLOWED_SUBDIRS)}",
        )
    if not filename or not _FILENAME_RE.match(filename):
        return ToolResult(ok=False, output="", error="invalid filename")

    file_path = skill_dir / subdir / filename
    if not file_path.exists():
        return ToolResult(ok=False, output="", error=f"not found: {file_path}")
    file_path.unlink()
    return ToolResult(
        ok=True,
        output=_annotate_with_validation(f"removed {file_path}", skill_dir),
    )


def _edit(
    home: Path,
    name: str,
    body: str,
    confirm_user_skill: bool,
) -> ToolResult:
    if not name:
        return ToolResult(ok=False, output="", error="'name' is required")
    if not body:
        return ToolResult(ok=False, output="", error="'body' is required")
    if len(body) > MAX_BODY_CHARS:
        return ToolResult(ok=False, output="",
                          error=f"body too long ({len(body)}); limit is {MAX_BODY_CHARS}")
    # ``edit`` REPLACES — placeholder body would nuke real prose.
    if _EDIT_PLACEHOLDER_RE.match(body):
        return ToolResult(
            ok=False, output="",
            error=(
                "body looks like a placeholder. ``edit`` REPLACES the "
                "entire SKILL.md prose — it does not append. To add to "
                "existing content, call ``skill(action='view', name=…)`` "
                "first and ``edit`` with the complete new body, OR use "
                "``skill(action='patch', name=…, old_string=…, "
                "new_string=…)`` for a surgical insertion."
            ),
        )
    # ``edit`` body must be prose-only — frontmatter goes through ``set_meta``.
    if re.match(r"\s*---\s*\n.*?\n---\s*", body, re.DOTALL):
        return ToolResult(
            ok=False, output="",
            error=(
                "body contains a ``---`` frontmatter block. ``edit`` "
                "only rewrites the prose body — frontmatter is preserved "
                "automatically. Either drop the ``---`` block from your "
                "body, or use ``skill(action='set_meta', name=…, "
                "fields={…})`` to update individual frontmatter fields "
                "without touching the prose."
            ),
        )
    skill_dir = _find_skill(home, name)
    if skill_dir is None:
        return ToolResult(ok=False, output="", error=f"skill not found: {name}")

    md = skill_dir / "SKILL.md"
    err = _require_confirmation(skill_dir, confirm_user_skill)
    if err:
        return ToolResult(ok=False, output="", error=err)
    refused = _protected_target(skill_dir, md, "SKILL.md")
    if refused:
        return ToolResult(ok=False, output="", error=refused)

    flags = scan_skill_body(body, allowed_env=_declared_env_for_skill(skill_dir))
    if flags:
        return ToolResult(ok=False, output="",
                          error=f"security scan blocked edit: {', '.join(flags)}")

    text = md.read_text() if md.exists() else ""
    if text.startswith("---"):
        try:
            _, front, _ = text.split("---", 2)
            header = f"---{front}---\n"
        except ValueError:
            header = text.split("\n\n", 1)[0] + "\n"
    else:
        header = ""

    if md.exists():
        shutil.copy2(md, md.with_suffix(".md.bak"))
    _atomic_write(md, header + body.strip() + "\n")
    return ToolResult(
        ok=True,
        output=_annotate_with_validation(
            f"edited {md} (backup: {md}.bak)", skill_dir,
        ),
    )


def _patch(
    home: Path,
    name: str,
    subdir: str,
    filename: str,
    old_string: str,
    new_string: str,
    confirm_user_skill: bool,
) -> ToolResult:
    if not name:
        return ToolResult(ok=False, output="", error="'name' is required")
    if not old_string:
        return ToolResult(ok=False, output="", error="'old_string' is required")
    skill_dir = _find_skill(home, name)
    if skill_dir is None:
        return ToolResult(ok=False, output="", error=f"skill not found: {name}")

    err = _require_confirmation(skill_dir, confirm_user_skill)
    if err:
        return ToolResult(ok=False, output="", error=err)

    if not subdir and not filename:
        target = skill_dir / "SKILL.md"
        effective_subdir = ""
    else:
        if subdir not in ALLOWED_SUBDIRS:
            return ToolResult(
                ok=False, output="",
                error=f"subdir must be one of {sorted(ALLOWED_SUBDIRS)} (or omit both subdir+filename to patch SKILL.md)",
            )
        if not _FILENAME_RE.match(filename or ""):
            return ToolResult(ok=False, output="", error="invalid filename")
        if subdir == "secrets":
            return ToolResult(ok=False, output="", error=f"{_SECRETS_UNREADABLE}; replace a secret whole with add_file")
        target = skill_dir / subdir / filename
        effective_subdir = subdir

    refused = _protected_target(skill_dir, target, f"{subdir}/{filename}" if subdir else "SKILL.md")
    if refused:
        return ToolResult(ok=False, output="", error=refused)
    if not target.exists():
        return ToolResult(ok=False, output="", error=f"not found: {target}")

    original = target.read_text()
    count = original.count(old_string)
    if count == 0:
        return ToolResult(ok=False, output="", error="old_string not found")
    if count > 1:
        return ToolResult(
            ok=False, output="",
            error=f"old_string matches {count} times; widen with surrounding lines to make it unique",
        )

    patched = original.replace(old_string, new_string, 1)

    size_err = _check_size(effective_subdir or "references", patched)
    if size_err:
        return ToolResult(ok=False, output="", error=size_err)

    if effective_subdir not in NO_SCAN_SUBDIRS:
        flags = scan_skill_body(
            new_string,
            allowed_env=_declared_env_for_skill(skill_dir),
        )
        if flags:
            return ToolResult(ok=False, output="",
                              error=f"security scan blocked patch: {', '.join(flags)}")

    shutil.copy2(target, target.with_suffix(target.suffix + ".bak"))
    mode = 0o600 if effective_subdir == "secrets" else 0o644
    _atomic_write(target, patched, mode=mode)
    return ToolResult(
        ok=True,
        output=_annotate_with_validation(
            f"patched {target} (backup: {target}.bak)", skill_dir,
        ),
    )


# Move to skills/.archive/<category>/<name>__<UTC>/ rather than destroy.
# Recoverable via `mv` back. Shared by the delete action and curator apply.
def archive_skill_dir(home: Path, skill_dir: Path) -> Path:
    category = skill_dir.parent.name
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archive_dir = home / "skills" / ".archive" / category
    archive_dir.mkdir(parents=True, exist_ok=True)
    base = f"{skill_dir.name}__{timestamp}"
    dest = archive_dir / base
    n = 2
    while dest.exists():
        dest = archive_dir / f"{base}-{n}"
        n += 1
    shutil.move(str(skill_dir), str(dest))
    return dest


def _delete(
    home: Path,
    name: str,
    confirm_user_skill: bool,
) -> ToolResult:
    if not name:
        return ToolResult(ok=False, output="", error="'name' is required")
    skill_dir = _find_skill(home, name)
    if skill_dir is None:
        return ToolResult(ok=False, output="", error=f"skill not found: {name}")
    err = _require_confirmation(skill_dir, confirm_user_skill)
    if err:
        return ToolResult(ok=False, output="", error=err)
    if _is_pinned(skill_dir):
        return ToolResult(
            ok=False, output="",
            error=(
                f"{name!r} is pinned and protected from deletion. Unpin "
                f"first with skill(action='set_meta', name={name!r}, "
                f"fields={{'pinned': False}})."
            ),
        )
    dest = archive_skill_dir(home, skill_dir)
    return ToolResult(
        ok=True,
        output=(
            f"archived {skill_dir} → {dest}\n"
            f"(recover with: mv {dest} {skill_dir})"
        ),
    )


def _osv_scan_python(source: str) -> str | None:
    """Return an error string if the source imports a malicious PyPI pkg."""
    import sys
    from alpi.tools._osv import check, extract_pypi_imports
    imports = extract_pypi_imports(source)
    thirdparty = {
        m for m in imports
        if m not in sys.stdlib_module_names and m != "alpi"
    }
    if not thirdparty:
        return None
    advisories = [a for a in check("PyPI", thirdparty) if a.startswith("✗")]
    if advisories:
        return "OSV malware check blocked save:\n" + "\n".join(advisories)
    return None


def _validate(home: Path, name: str) -> ToolResult:
    if not name:
        return ToolResult(ok=False, output="", error="'name' is required")
    skill_dir = _find_skill(home, name)
    if skill_dir is None:
        return ToolResult(ok=False, output="", error=f"skill not found: {name}")
    findings = _run_validate(skill_dir)
    if not findings:
        return ToolResult(ok=True, output="(no issues)")
    has_errors = any(f.startswith("✗") for f in findings)
    return ToolResult(ok=not has_errors, output="\n".join(findings))


_RUN_TIMEOUT_SECONDS = 600


def _given(value: object) -> bool:
    if isinstance(value, str):
        return bool(value.strip()) and value.strip().lower() not in ("false", "0")
    return bool(value)


def _documented_run_call(skill_dir: Path, name: str) -> str | None:
    skill_md = skill_dir / "SKILL.md"
    if _protected_target(skill_dir, skill_md, "SKILL.md"):
        return None
    try:
        text = skill_md.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None
    call = r"""skill\(action=(["'])run\1, *name=(["'])""" + re.escape(name) + r"""\2"""
    if re.search(call + r"\)", text):
        return None
    found = re.search(call + r""", *args=\[[^\]\n]{0,300}\]\)""", text)
    return found.group(0) if found else None


_USAGE_MANUAL_CHARS = 2000


def _usage_manual(skill_dir: Path, skill_md: Path) -> str:
    if _protected_target(skill_dir, skill_md, "SKILL.md"):
        return ""
    try:
        text = skill_md.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""
    body = text.split("\n---", 1)[1].lstrip("-").strip() if text.startswith("---") and "\n---" in text else text.strip()
    if not body:
        return ""
    cut = "\n[…]" if len(body) > _USAGE_MANUAL_CHARS else ""
    return f"[SKILL.md of {skill_dir.name}]\n{body[:_USAGE_MANUAL_CHARS]}{cut}"


def _stray_run_refusal(home: Path, action: str, name: str, stray: list[str]) -> ToolResult | None:
    skill_dir = _find_skill(home, name) if isinstance(name, str) and name.strip() else None
    if skill_dir is None or not (skill_dir / "scripts" / "run.py").is_file():
        return None
    documented = _documented_run_call(skill_dir, name)
    if documented is None:
        return None
    documented = re.sub(r"""action=(["'])run\1""", lambda m: f"action={m.group(1)}{action}{m.group(1)}", documented, count=1)
    keys = ", ".join(f"`{key}`" for key in sorted(stray))
    return ToolResult(ok=False, output="", error=(
        f"nothing ran: `{action}` takes only `name` and `args`. This call carried {keys}, which belong to "
        f"other actions, and no `args`. Send it again with only `name` and `args`, as the skill documents: "
        f"{documented}"
    ))


def _run(home: Path, name: str, args: list[str]) -> ToolResult:
    """Execute a skill end-to-end. Skill execution model:

    1. ``scripts/run.py`` exists → spawn it with the skill's declared env,
       cwd = skill dir, capture stdout/stderr, return combined output.
    2. No script → return SKILL.md prefixed with a directive so the agent
       knows to follow the prose itself instead of ``view``-then-improvise.
    """
    return _run_or_test(home, name, args, mode="run")


def _test(home: Path, name: str, args: list[str]) -> ToolResult:
    return _run_or_test(home, name, args, mode="test")


def _invoke(home: Path, name: str, args: list[str]) -> ToolResult:
    return _run_or_test(home, name, args, mode="invoke")


# Folds a scripted skill's self-reported `cost_usd` (JSON stdout) into the daily ledger.
def _record_skill_cost(home: Path, out: str) -> float:
    try:
        data = json.loads(out)
    except (json.JSONDecodeError, TypeError):
        return 0.0
    if not isinstance(data, dict):
        return 0.0
    cost = data.get("cost_usd")
    if not isinstance(cost, (int, float)) or isinstance(cost, bool) or cost <= 0:
        return 0.0
    cost = float(cost)
    try:
        from alpi import ledger as _ledger
        _ledger.record(home, usd=cost, tokens=0, cfg_budget=_load_cfg_raw(home).get("budget"))
    except Exception:  # noqa: BLE001
        pass
    try:
        from alpi.tools import _state as _wg_state
        _wg_state.bump_turn_usage(0, 0, cost)
    except Exception:  # noqa: BLE001
        pass
    return cost


# A link anywhere between the home and the folder would be followed into whatever the sandbox denies: only `skills/…/secrets` reached without one counts.
def _own_secrets(home: Path, skill_dir: Path) -> Path | None:
    from alpi.home import alpi_root

    real = (skill_dir / "secrets").resolve()
    for base in dict.fromkeys((home, alpi_root())):
        try:
            inside = skill_dir.relative_to(base)
        except ValueError:
            continue
        if inside.parts[:1] == ("skills",) and real.is_dir() and real == base.resolve() / inside / "secrets":
            return real
    return None


# A script the agent can write must not do what its shell is refused: with the OS sandbox on, it runs inside the same one.
def _confined(argv: list[str], home: Path, skill_dir: Path, *, enter: bool = True) -> list[str]:
    import shlex

    from alpi.tools import terminal
    from alpi.tools._sandbox import wrap_command

    try:
        from alpi import config as cfg_mod
        cfg = cfg_mod.load(home)
        enabled, allow_network, workspace = cfg.tools.terminal.sandbox, cfg.tools.terminal.allow_network, cfg.workspace_path
    except Exception:  # noqa: BLE001
        # Fail closed, as the terminal does: an unreadable config asks for the sandbox.
        enabled, allow_network, workspace = True, False, None
    if not enabled:
        return argv
    secrets = _own_secrets(home, skill_dir)
    # Never a prefix that holds the user's home or the alpi home: binding it would show the sandbox what it exists to hide.
    prefixes = [
        prefix for prefix in (Path(argv[0]).parent.parent, Path(os.path.realpath(argv[0])).parent.parent)
        if prefix.is_absolute() and prefix != Path("/") and not any(kept.is_relative_to(prefix) for kept in (Path.home(), home.resolve()))
    ]
    readable = (sys.prefix, sys.base_prefix, *map(str, prefixes), str(skill_dir), str(skill_dir.resolve()))
    return terminal._pinned(wrap_command(
        (f"cd {shlex.quote(str(skill_dir))} && " if enter else "") + f"exec {shlex.join(argv)}",
        workspace=workspace or home,
        alpi_home=home,
        allow_network=allow_network,
        read_only=tuple(dict.fromkeys(Path(p) for p in readable)),
        own_secrets=secrets,
    ))


def _run_or_test(home: Path, name: str, args: list[str], *, mode: str) -> ToolResult:
    import subprocess
    import sys

    if not name:
        return ToolResult(ok=False, output="", error="'name' is required")
    skill_dir = _find_skill(home, name)
    if skill_dir is None:
        return ToolResult(ok=False, output="", error=f"skill not found: {name}")

    skill_md = skill_dir / "SKILL.md"
    eligibility_meta = _frontmatter(skill_md) if skill_md.is_file() else {}
    from alpi.home import effective_profile_env
    ok, missing = skill_eligibility(
        eligibility_meta,
        env=effective_profile_env(home),
        cfg_raw=_load_cfg_raw(home),
        folder=skill_dir.name,
    )
    if missing == [SKILL_OFF]:
        return ToolResult(ok=False, output="", error=f"skill {name!r} is {SKILL_OFF_TO_AGENT}.")
    if not ok:
        return ToolResult(
            ok=False, output="",
            error=(
                f"skill {name!r} is inactive: missing {', '.join(missing)}. "
                f"Resolve the missing requirements before calling {mode}."
            ),
        )

    script = skill_dir / "scripts" / "run.py"
    if script.is_symlink() or script.exists():
        refused = _protected_target(skill_dir, script, "scripts/run.py")
        if refused:
            return ToolResult(ok=False, output="", error=refused)

    if not script.is_file():
        if mode in {"test", "invoke"}:
            return ToolResult(
                ok=False, output="",
                error=(
                    f"skill {name!r} has no scripts/run.py; only scripted skills "
                    f"support {mode}"
                ),
            )
        if not skill_md.is_file():
            return ToolResult(
                ok=False, output="",
                error=f"skill {name!r} has neither scripts/run.py nor SKILL.md",
            )
        from alpi.tools import _state
        declared_env = _parse_env_list(eligibility_meta.get("requires_env", ""))
        declared_env += _parse_env_list(eligibility_meta.get("env", ""))
        refused = _protected_target(skill_dir, skill_md, "SKILL.md")
        if refused:
            return ToolResult(ok=False, output="", error=refused)
        if declared_env:
            _state.add_skill_env(declared_env)
        body = skill_md.read_text()
        return ToolResult(
            ok=True,
            output=(
                f"[skill {name!r} has no scripts/run.py — follow these "
                f"instructions to execute it manually]\n\n{body}"
            ),
            source="skill",
        )

    meta = eligibility_meta
    declared_env = _parse_env_list(meta.get("requires_env", ""))
    declared_env += _parse_env_list(meta.get("env", ""))

    from alpi.tools import _skill_schema as _schema
    from alpi.tools._skill_validate import validate_skill

    blockers = [f for f in validate_skill(skill_dir) if f.startswith("✗")]
    if blockers:
        return ToolResult(
            ok=False, output="\n".join(blockers),
            error=f"skill {name!r} failed validation",
        )

    output_schema = None
    raw_schema = (meta.get("output_schema") or "").strip()
    if raw_schema:
        output_schema, schema_error = _schema.parse_output_schema(raw_schema)
        if schema_error:
            return ToolResult(
                ok=False, output="",
                error=f"skill {name!r} has invalid output_schema: {schema_error}",
            )
    elif mode == "invoke":
        return ToolResult(
            ok=False, output="",
            error=f"skill {name!r} has no output_schema; invoke requires a structured contract",
        )

    from alpi import authority, variables
    from alpi.home import effective_profile_env, workspace_env
    extra_env = {
        "ALPI_HOME": str(home),
        "ALPI_SKILL_NAME": name,
        "ALPI_SKILL_DIR": str(skill_dir),
        "ALPI_AGENT_SHELL": "1",
        **workspace_env(home),
        **authority.environ(),
        **variables.environ(),
    }
    env = effective_profile_env(home, extra=extra_env)

    missing = [v for v in declared_env if v and not env.get(v)]
    if missing:
        return ToolResult(
            ok=False, output="",
            error=(
                f"skill {name!r} requires env vars not set: "
                f"{', '.join(missing)}. Populate ~/.alpi/.env first."
            ),
        )

    from alpi.tools._sandbox import SandboxUnavailable
    try:
        argv = _confined([sys.executable, str(script), *args], home, skill_dir)
    except SandboxUnavailable as e:
        return ToolResult(ok=False, output="", error=f"skill {name!r} cannot run, its script is held to the terminal's sandbox: {e}")
    try:
        proc = subprocess.run(
            argv,
            stdin=subprocess.DEVNULL,
            cwd=str(skill_dir),
            env=env,
            capture_output=True,
            text=True,
            timeout=_RUN_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return ToolResult(
            ok=False, output="",
            error=f"skill {name!r} timed out after {_RUN_TIMEOUT_SECONDS}s",
        )
    except OSError as e:
        return ToolResult(ok=False, output="", error=f"failed to spawn: {e}")

    out = (proc.stdout or "").rstrip()
    err = (proc.stderr or "").rstrip()
    combined = out
    if err:
        combined = f"{out}\n[stderr]\n{err}" if out else err

    if proc.returncode != 0:
        # A model that runs a skill it has not read guesses the arguments, and a usage line rarely says enough to fix the guess: hand it the instructions.
        manual = _usage_manual(skill_dir, skill_md) if proc.returncode == 2 else ""
        return ToolResult(
            ok=False, output=f"{combined}\n\n{manual}" if manual else combined,
            error=f"script exited rc={proc.returncode}" + ("; the skill's own instructions follow the output" if manual else ""),
        )

    if output_schema is not None:
        try:
            payload = json.loads(out or "null")
        except json.JSONDecodeError as e:
            return ToolResult(
                ok=False, output=combined,
                error=(
                    f"skill {name!r} declared output_schema but stdout was not JSON "
                    f"({e.msg})"
                ),
            )
        findings = _schema.validate_output_data(output_schema, payload)
        if findings:
            return ToolResult(
                ok=False,
                output=combined,
                error="output_schema mismatch:\n" + "\n".join(findings),
            )

    spent = _record_skill_cost(home, out)
    if spent:
        combined = f"{combined}\n[cost ${spent:.4f} added to today's ledger]"

    if mode == "test":
        if output_schema is not None:
            header = f"[test ok] {name}: scripts/run.py output matches output_schema"
        else:
            header = f"[test ok] {name}: scripts/run.py exited successfully (no output_schema declared)"
        return ToolResult(ok=True, output=f"{header}\n\n{combined or '(no output)'}")
    if mode == "invoke":
        return ToolResult(ok=True, output=combined or "null")
    return ToolResult(ok=True, output=combined or "(no output)")


def _reset_state(
    home: Path, name: str, confirm_user_skill: bool,
) -> ToolResult:
    """Wipe ``<skill>/state/`` contents; dir + mode preserved."""
    if not name:
        return ToolResult(ok=False, output="", error="'name' is required")
    skill_dir = _find_skill(home, name)
    if skill_dir is None:
        return ToolResult(ok=False, output="", error=f"skill not found: {name}")
    err = _require_confirmation(skill_dir, confirm_user_skill)
    if err:
        return ToolResult(ok=False, output="", error=err)
    state = skill_dir / "state"
    if not state.exists():
        return ToolResult(ok=True, output=f"no state to reset for {name}")
    removed = 0
    for entry in list(state.iterdir()):
        if entry.is_file() or entry.is_symlink():
            entry.unlink()
            removed += 1
        elif entry.is_dir():
            shutil.rmtree(entry)
            removed += 1
    return ToolResult(
        ok=True,
        output=f"reset_state: removed {removed} entr{'y' if removed == 1 else 'ies'} from {state}",
    )


_HINT_MAX_SKILLS = 3


def _keyword_matches(text_tokens: set[str], keywords: list[str]) -> bool:
    """Whole-token match (no substring); hyphenated keywords stay one token."""
    return any(kw and kw in text_tokens for kw in keywords)


def _keyword_tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower()))


_META_KEY_ORDER = (
    "name", "description", "category", "version", "origin",
    "requires_env", "requires_bins", "requires_config", "platforms",
    "tools", "keywords", "output_schema",
    "pinned", "created_at",
    "env",  # legacy alias
)


def _format_meta_value(key: str, value: object) -> str:
    """Render for the flat-dict parser: lists → repr, bools → ``True``/``False``."""
    if isinstance(value, list):
        return repr([str(v) for v in value])
    if isinstance(value, bool):
        return str(value)
    return str(value)


def _set_meta(
    home: Path,
    name: str,
    fields: dict,
    confirm_user_skill: bool,
) -> ToolResult:
    """Surgical frontmatter update — prose preserved byte-for-byte; schema-validated."""
    if not name:
        return ToolResult(ok=False, output="", error="'name' is required")
    if not fields:
        return ToolResult(
            ok=False, output="",
            error="'fields' must be a non-empty dict of frontmatter keys to update",
        )
    unknown = sorted(k for k in fields if k not in _META_KEY_ORDER)
    if unknown:
        return ToolResult(
            ok=False, output="",
            error=f"unknown frontmatter field(s): {', '.join(unknown)}",
        )
    skill_dir = _find_skill(home, name)
    if skill_dir is None:
        return ToolResult(ok=False, output="", error=f"skill not found: {name}")
    err = _require_confirmation(skill_dir, confirm_user_skill)
    if err:
        return ToolResult(ok=False, output="", error=err)

    md = skill_dir / "SKILL.md"
    refused = _protected_target(skill_dir, md, "SKILL.md")
    if refused:
        return ToolResult(ok=False, output="", error=refused)
    if not md.exists():
        return ToolResult(ok=False, output="", error="SKILL.md not found")
    text = md.read_text()
    if not text.startswith("---"):
        return ToolResult(
            ok=False, output="",
            error="SKILL.md has no frontmatter block to update",
        )
    try:
        _, raw_front, body = text.split("---", 2)
    except ValueError:
        return ToolResult(ok=False, output="", error="malformed frontmatter")

    if any(line[:1] in " \t-" or (line.split(":", 1)[-1].strip()[:1] in ("|", ">")) for line in raw_front.strip().splitlines() if line.strip()):
        return ToolResult(
            ok=False, output="",
            error="this header holds values that span several lines; set_meta rewrites one line per field. Edit SKILL.md with read_file and edit_file",
        )

    # Preserve file order; only changed keys move.
    lines: list[tuple[str, str]] = []
    seen: set[str] = set()
    for line in raw_front.strip().splitlines():
        if ":" not in line:
            lines.append(("__raw__", line))
            continue
        k, v = line.split(":", 1)
        k = k.strip()
        v = v.strip()
        lines.append((k, v))
        seen.add(k)

    overrides: dict[str, str] = {
        k: _format_meta_value(k, v) for k, v in fields.items()
    }
    new_lines: list[tuple[str, str]] = []
    handled: set[str] = set()
    for k, v in lines:
        if k in overrides:
            new_lines.append((k, overrides[k]))
            handled.add(k)
        else:
            new_lines.append((k, v))
    for k in _META_KEY_ORDER:
        if k in overrides and k not in handled:
            new_lines.append((k, overrides[k]))
            handled.add(k)
    pseudo_meta = {k: v for k, v in new_lines if k != "__raw__"}
    from alpi.tools import _skill_schema as _schema
    issues = _schema.validate_frontmatter(pseudo_meta, categories=CATEGORIES)
    blocking = _schema.errors(issues)
    if blocking:
        return ToolResult(
            ok=False, output="",
            error="invalid frontmatter after update:\n"
                  + _schema.render_issues(blocking),
        )

    rebuilt = ["---"]
    for k, v in new_lines:
        rebuilt.append(v if k == "__raw__" else f"{k}: {v}")
    rebuilt.append("---")
    new_text = "\n".join(rebuilt) + body

    shutil.copy2(md, md.with_suffix(".md.bak"))
    _atomic_write(md, new_text)

    msg = f"set_meta: updated {sorted(overrides)} on {name}"
    schema_warnings = _schema.warnings(issues)
    if schema_warnings:
        msg += "\n\nschema warnings (non-blocking):\n" + _schema.render_issues(schema_warnings)
    return ToolResult(
        ok=True,
        output=_annotate_with_validation(msg, skill_dir),
    )


def keyword_match_hint(
    home: Path,
    user_text: str,
    cfg_raw: dict[str, Any] | None = None,
) -> str:
    """Per-turn skill boost; ``""`` when no eligible skill matches; cap ``_HINT_MAX_SKILLS``."""
    if not user_text or not user_text.strip():
        return ""
    tokens = _keyword_tokens(user_text)
    if not tokens:
        return ""
    if cfg_raw is None:
        cfg_raw = _load_cfg_raw(home)
    from alpi.home import effective_profile_env
    from alpi.tools import _skill_schema as _schema
    env = effective_profile_env(home)
    hits: list[str] = []
    for path in all_skills(home):
        meta = _frontmatter(path / "SKILL.md")
        if _schema.errors(_schema.validate_frontmatter(meta, categories=CATEGORIES)):
            continue
        if not skill_eligibility(meta, env=env, cfg_raw=cfg_raw, folder=path.name)[0]:
            continue
        if _keyword_matches(tokens, skill_keywords(meta)):
            hits.append(meta.get("name") or path.name)
    if not hits:
        return ""
    unique = sorted(set(hits))[:_HINT_MAX_SKILLS]
    return (
        "# SKILL HINT (this turn only)\n"
        f"The user's message matches keywords from: {', '.join(unique)}. "
        "If the task fits, prefer ``skill(action='view', name=…)`` over the "
        "general tools."
    )


def _run_validate(skill_dir: Path) -> list[str]:
    """Schema (frontmatter) + runtime (syntax/imports/oauth/ports) findings."""
    from alpi.tools import _skill_schema as _schema
    from alpi.tools._skill_validate import validate_skill

    out: list[str] = []
    md = skill_dir / "SKILL.md"
    if md.exists():
        meta = _frontmatter(md)
        for issue in _schema.validate_frontmatter(meta, categories=CATEGORIES):
            out.append(issue.render())
    out.extend(validate_skill(skill_dir))
    return out


def _annotate_with_validation(message: str, skill_dir: Path) -> str:
    findings = _run_validate(skill_dir)
    if not findings:
        return message
    return f"{message}\n\nvalidation:\n  " + "\n  ".join(findings)


def _resolve_pinned(home: Path, name: str) -> bool:
    if not name:
        return False
    try:
        target = _find_skill(home, name)
        if target is None:
            return False
        return _is_pinned(target)
    except Exception:  # noqa: BLE001
        return False


def _record_skill_usage(
    home: Path, action: str, name: str, ok: bool,
) -> None:
    """Hook called after every successful ``skill`` action dispatch — bumps the per-skill counter in ``skills/.usage.json``. Failures and the meta ``list`` action are skipped so noise doesn't pollute the telemetry."""
    if not ok or not name or action == "list":
        return
    try:
        if action == "delete":
            _skills_usage.forget(home, name)
            return
        _skills_usage.record_usage(
            home, name, action, pinned=_resolve_pinned(home, name),
        )
    except Exception:  # noqa: BLE001
        pass


TOOL = Skill
