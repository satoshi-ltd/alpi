"""Command approval — classify terminal calls by severity, gate caution ones."""

from __future__ import annotations

import fnmatch
import logging
import os
import re
import threading
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Optional

from alpi.tools._command_paths import INDIRECT_RE, _nested_commands, touches_credential_path
from alpi.tools._pipe_to_interpreter import (
    command_segments,
    heredoc_may_expand,
    is_pipe_to_interpreter,
    is_unparseable,
    runs_remote_code,
    substitution_bodies,
)


class Severity(str, Enum):
    SAFE = "safe"
    CAUTION = "caution"
    DANGEROUS = "dangerous"


@dataclass
class Pattern:
    desc: str
    regex: re.Pattern
    severity: Severity


@dataclass
class Decision:
    allowed: bool
    severity: Severity = Severity.SAFE
    pattern: str = ""
    reason: str = ""


PARKED_ANSWER_DESC = "answering a parked request"

_PATTERNS: list[Pattern] = [
    Pattern(
        PARKED_ANSWER_DESC,
        re.compile(r"\balpi\b[^|;&]*\bschedule\s+answer\b", re.I),
        Severity.DANGEROUS,
    ),
    Pattern(
        "recursive rm on sensitive path",
        re.compile(r"\brm\s+-[a-zA-Z]*[rR][a-zA-Z]*\s+(?:/\s*$|/[^ /]|~|\$HOME)", re.I),
        Severity.DANGEROUS,
    ),
    Pattern(
        "recursive rm",
        re.compile(r"\brm\s+-[a-zA-Z]*[rR][a-zA-Z]*\b", re.I),
        Severity.CAUTION,
    ),
    Pattern(
        "chmod 777 / a+w",
        re.compile(r"\bchmod\b.*\b(?:777|a\+w)", re.I),
        Severity.CAUTION,
    ),
    Pattern(
        "recursive chown outside workspace",
        re.compile(r"\bchown\s+-R\s+[^ ]+\s+(?:/|~|\$HOME)", re.I),
        Severity.DANGEROUS,
    ),
    Pattern(
        "mkfs",
        re.compile(r"\bmkfs(?:\.\w+)?\b", re.I),
        Severity.DANGEROUS,
    ),
    Pattern(
        "dd to block device",
        re.compile(r"\bdd\b[^|;&]*\bof=/dev/", re.I),
        Severity.DANGEROUS,
    ),
    Pattern(
        "fork bomb",
        re.compile(r":\s*\(\s*\)\s*\{\s*:\s*\|\s*:&\s*}\s*;\s*:", re.I),
        Severity.DANGEROUS,
    ),
    Pattern(
        "write to system directory",
        re.compile(r"(?:>+|tee)\s+/(?:etc|var|usr|boot|sys|proc)/", re.I),
        Severity.DANGEROUS,
    ),
    Pattern(
        "read private key / credential file",
        re.compile(
            r"(?:cat|head|tail|less|more|cp|mv|scp|rsync|xxd|hexdump|strings|od|base64|gpg)\b[^|;&]*?"
            r"(?:\.ssh/id_|\.pem\b|id_rsa\b|id_ed25519\b|/\.aws/credentials\b|/\.gnupg\b"
            r"|/\.netrc\b|/\.pgpass\b|/\.npmrc\b|/\.pypirc\b)",
            re.I,
        ),
        Severity.DANGEROUS,
    ),
    Pattern(
        "read profile secret",
        re.compile(
            r"(?:cat|head|tail|less|more|cp|mv|scp|rsync|grep|awk|sed|xxd|hexdump|strings|od|base64)\b"
            r"[^|;&]*?\.alpi(?:/profiles/[^/ ]+)?/(?:\.env|config\.yaml)\b",
            re.I,
        ),
        Severity.DANGEROUS,
    ),
    Pattern(
        "write profile config / secret",
        re.compile(
            r"(?:>+|tee\b)[^|;&]*?\.alpi(?:/profiles/[^/ ]+)?/(?:\.env|config\.yaml)\b",
            re.I,
        ),
        Severity.DANGEROUS,
    ),
    Pattern(
        "dump environment",
        re.compile(r"(?:^|[|;&]\s*)\s*(?:env|printenv)\s*(?:\||;|&|>|$)", re.I),
        Severity.DANGEROUS,
    ),
    Pattern(
        "sql drop / truncate",
        re.compile(r"\b(?:DROP|TRUNCATE)\s+(?:TABLE|DATABASE|SCHEMA)\b", re.I),
        Severity.CAUTION,
    ),
    Pattern(
        "git force-push",
        re.compile(r"\bgit\s+push\b.*--force\b", re.I),
        Severity.CAUTION,
    ),
    Pattern(
        "git hard reset",
        re.compile(r"\bgit\s+reset\s+--hard\b", re.I),
        Severity.CAUTION,
    ),
    Pattern(
        "sudo",
        re.compile(r"\bsudo\b", re.I),
        Severity.CAUTION,
    ),
    Pattern(
        "process kill -9",
        re.compile(r"\bkill(?:all)?\s+-9\b", re.I),
        Severity.CAUTION,
    ),
]


_session_allowlist: dict[str, set[str]] = {}
_lock = threading.Lock()

PromptChoice = str  # "once" | "session" | "always" | "deny"
# ``cwd`` is the *effective* working directory the command will run in (already resolved through ``terminal._default_cwd()``). Callbacks that want to display it to the user can collapse ``$HOME`` to ``~`` themselves.
PromptFn = Callable[[str, str, Severity, Optional[str]], PromptChoice]

UNANSWERED = "unanswered"
PARKED = "parked"
RUN_WAITING = "run-waiting"


def unreadable_text_advice() -> str:
    scoped, examples = _phase_scratch_files()
    if not scoped:
        return (
            "Pass multi-line or quoted text through a file: `write_file` it to an absolute path inside the "
            "repository's git directory (the one `git rev-parse --absolute-git-dir` prints, usually "
            "`<repo>/.git`; for example `<repo>/.git/ALPI_MSG_<task>`, never tracked), then "
            "`git commit -F <that path>` or `gh pr create --body-file <that path>`."
        )
    if not examples:
        return (
            "This turn may not write a scratch file, so do not run it another way: put the text in "
            "your reply instead."
        )
    listed = ", ".join(f"`{example}`" for example in examples)
    return (
        "Pass multi-line or quoted text through a file this turn may write: `write_file` it to "
        f"{listed}, pass that absolute path to the command, do not stage it, and delete it when done."
    )


def _phase_scratch_files() -> tuple[bool, list[str]]:
    raw = os.environ.get("ALPI_WORKGROUP_WRITE_SCOPE")
    if raw is None:
        return False, []
    import json

    from alpi.tools._paths import _enforce_dispatch_write_scope, _workspace_root
    try:
        scope = json.loads(raw)
        root = (_workspace_root().resolve() / str(scope.get("root") or "")).resolve()
        paths = [p for p in scope.get("paths") or () if isinstance(p, str)]
    except (AttributeError, TypeError, ValueError):
        return True, []
    examples: list[str] = []
    for pattern in paths:
        if pattern == "**":
            folder = root
        elif pattern.endswith("/**") and not any(ch in pattern[:-3] for ch in "*?["):
            folder = (root / pattern[:-3]).resolve()
        else:
            continue
        candidate = folder / "ALPI_MSG_<task>"
        try:
            _enforce_dispatch_write_scope(candidate, str(candidate))
        except ValueError:
            continue
        examples.append(str(candidate))
        if len(examples) == 3:
            break
    return True, examples


_prompt_callback: Optional[PromptFn] = None
_granted_callback: Optional[Callable[[Path], None]] = None


def set_prompt_callback(fn: Optional[PromptFn]) -> None:
    global _prompt_callback
    _prompt_callback = fn


def clear_session_allowlist(home: Path | None = None) -> None:
    with _lock:
        if home is None:
            _session_allowlist.clear()
        else:
            _session_allowlist.pop(_home_key(home), None)


def set_granted_callback(fn: Optional[Callable[[Path], None]]) -> None:
    global _granted_callback
    _granted_callback = fn


def _granted(home: Path) -> None:
    if _granted_callback is None:
        return
    try:
        _granted_callback(home)
    except Exception:  # noqa: BLE001
        logging.getLogger("alpi.approval").warning("could not announce a standing approval", exc_info=True)


# The inode keeps a grant from a profile created again after its folder was archived; a folder removed by hand can give its inode back.
def _home_key(home: Path) -> str:
    real = os.path.realpath(home)
    try:
        return f"{real}:{os.stat(real).st_ino}"
    except OSError:
        return real


def _session_kinds(home: Path) -> set[str]:
    with _lock:
        return set(_session_allowlist.get(_home_key(home), ()))


def _persistent_allowlist(home: Path | None = None) -> list[str]:
    import yaml
    from alpi.home import get_home
    try:
        p = (home or get_home()) / "config.yaml"
        if not p.exists():
            return []
        data = yaml.safe_load(p.read_text()) or {}
        term = ((data.get("tools") or {}).get("terminal") or {})
        approval = (term.get("approval") or {})
        allow = approval.get("allowlist")
        return [entry for entry in allow if isinstance(entry, str)] if isinstance(allow, list) else []
    except Exception:  # noqa: BLE001
        return []


def _edit_allowlist(home: Path, edit: Callable[[list[Any]], bool], failed: str) -> bool:
    import yaml
    from alpi.config import atomic_write_yaml, config_lock
    p = home / "config.yaml"
    with config_lock(home):
        if p.exists():
            try:
                data = yaml.safe_load(p.read_text())
            except Exception:  # noqa: BLE001
                raise ValueError(f"config.yaml could not be read as YAML, so {failed}") from None
            data = {} if data is None else data
        else:
            data = {}
        node: Any = data
        for key in ("tools", "terminal", "approval"):
            if not isinstance(node, dict):
                break
            if node.get(key) is None:
                node[key] = {}
            node = node[key]
        if isinstance(node, dict) and node.get("allowlist") is None:
            node["allowlist"] = []
        allow = node.get("allowlist") if isinstance(node, dict) else None
        if not isinstance(allow, list):
            raise ValueError(f"config.yaml does not hold tools.terminal.approval.allowlist as a list, so {failed}")
        if not edit(allow):
            return False
        atomic_write_yaml(p, data)
        return True


def _persist_always(pattern_desc: str) -> None:
    from alpi.home import get_home

    def _add(allow: list[Any]) -> bool:
        if pattern_desc not in allow:
            allow.append(pattern_desc)
        return True

    home = get_home()
    _edit_allowlist(home, _add, "the pattern was not saved")
    _granted(home)


def standing_answers(desc: str, *, parked: bool = False) -> list[str]:
    if not desc or desc == UNPARSEABLE_DESC:
        return []
    return ["always"] if parked else ["session", "always"]


def runs_without_asking(home: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for entry in _persistent_allowlist(home):
        if not entry.strip() or any(row["entry"] == entry for row in rows):
            continue
        known = entry in _PATTERN_DESCS
        # A dangerous kind is refused whatever the list says, so listing it here would promise a run that never happens.
        if known and entry not in _CAUTION_DESCS:
            continue
        rows.append({"entry": entry, "covers": "kind" if known else "command", "until_restart": False})
    saved = {row["entry"] for row in rows}
    rows += [
        {"entry": desc, "covers": "kind", "until_restart": True}
        for desc in sorted(_session_kinds(home) - saved)
    ]
    return rows


def ask_again(home: Path, entry: str) -> bool:
    if entry in _persistent_allowlist(home):
        def _drop(allow: list[Any]) -> bool:
            kept = [item for item in allow if item != entry]
            changed = len(kept) != len(allow)
            allow[:] = kept
            return changed

        dropped = _edit_allowlist(home, _drop, "nothing was removed")
    else:
        dropped = False
    with _lock:
        kinds = _session_allowlist.get(_home_key(home), set())
        held = entry in kinds
        kinds.discard(entry)
    return dropped or held


_MAX_NESTED_DEPTH = 3
_NESTED_WORK_BUDGET = 60
_MAX_NESTED_BODIES = 8


def _eval_with_arguments(segment: list[str]) -> bool:
    for i, tok in enumerate(segment):
        if tok == "eval":
            args = [t for t in segment[i + 1:] if t not in ("|", "|&", ";", "&&", "||", "&")]
            if args[:2] == ["$", "("] or args[:1] and args[0].startswith(("$(", "`")):
                return False
            return len(args) > 1
    return False

UNPARSEABLE_DESC = "command could not be checked"


def _answers_parked(segment: list[str]) -> bool:
    words = [str(token).lower() for token in segment if token != "--"]
    return any(a == "schedule" and b == "answer" for a, b in zip(words, words[1:]))


_MAX_BRACE_WORDS = 64
_MAX_BRACE_DEPTH = 8
# Quoting that hides a word from the patterns; plain quotes around an argument are not it.
_DISGUISED_RE = re.compile(r"\$'|\w(?:''|\"\")\w")


def _brace_words(word: str, depth: int = 0) -> list[str] | None:
    """The words bash makes of one word, in bash's order; None when there are too many to follow."""
    if depth > _MAX_BRACE_DEPTH:
        return None
    start = word.find("{")
    while start != -1:
        level, commas, end = 0, [], -1
        for at in range(start, len(word)):
            ch = word[at]
            if ch == "{":
                level += 1
            elif ch == "}":
                level -= 1
                if level == 0:
                    end = at
                    break
            elif ch == "," and level == 1:
                commas.append(at)
        if end != -1 and commas:
            cuts = [start, *commas, end]
            tails = _brace_words(word[end + 1:], depth + 1)
            if tails is None:
                return None
            out: list[str] = []
            for left, right in zip(cuts, cuts[1:]):
                heads = _brace_words(word[left + 1:right], depth + 1)
                if heads is None:
                    return None
                out += [word[:start] + head + tail for head in heads for tail in tails]
                if len(out) > _MAX_BRACE_WORDS:
                    return None
            return out
        start = word.find("{", start + 1)
    return [word]


def _as_the_shell_reads(cmd: str) -> tuple[list[str], bool]:
    forms: list[str] = []
    unreadable = False
    disguised = bool(_DISGUISED_RE.search(cmd))
    for segment in command_segments(cmd) or []:
        words: list[str] = []
        expanded = False
        for word in segment:
            parts = _brace_words(word)
            if parts is None:
                unreadable, parts = True, [word]
            expanded = expanded or parts != [word]
            words += parts
        form = " ".join(words)
        # Only a segment the quoting or the braces changed: dropping the quotes of an ordinary argument would turn every quoted path into a bare one.
        if (expanded or disguised) and form and form not in cmd:
            forms.append(form)
    return forms, unreadable


def classify(
    cmd: str, cwd: str | None = None, _depth: int = 0, _budget: list[int] | None = None,
) -> tuple[Severity, str]:
    """Return ``(worst_severity, desc_of_that_match)``.

    Scans every pattern: if any matches with ``DANGEROUS``, that one wins
    immediately (the dangerous desc is what the gate must surface). Else
    the first ``CAUTION`` match wins. This matters for compound commands
    like ``rm -rf build && mkfs.ext4 /dev/sda`` where an earlier caution
    pattern could otherwise hide a later dangerous one and let an
    ``allowlist`` desc-bypass approve the whole line.
    """
    if not cmd:
        return Severity.SAFE, ""
    budget = _budget if _budget is not None else [_NESTED_WORK_BUDGET]
    budget[0] -= 1
    if budget[0] < 0:
        return Severity.CAUTION, UNPARSEABLE_DESC
    unparseable = is_unparseable(cmd) or bool(INDIRECT_RE.search(cmd)) or heredoc_may_expand(cmd)
    if is_pipe_to_interpreter(cmd):
        return Severity.DANGEROUS, "pipe-to-interpreter"
    caution_match: tuple[Severity, str] | None = None
    # The patterns read text; the shell runs words. `{rm,-rf,~}` and `$'\x72\x6d' -rf ~` only read as `rm -rf ~` once expanded.
    expanded_forms, unreadable_braces = _as_the_shell_reads(cmd)
    unparseable = unparseable or unreadable_braces
    for text in (cmd, *expanded_forms):
        for p in _PATTERNS:
            if not p.regex.search(text):
                continue
            if p.severity == Severity.DANGEROUS:
                return p.severity, p.desc
            if caution_match is None:
                caution_match = (p.severity, p.desc)
    if runs_remote_code(cmd):
        return Severity.DANGEROUS, "remote code execution"
    if touches_credential_path(cmd, cwd):
        return Severity.DANGEROUS, "credential path"
    segments = command_segments(cmd) or []
    if any(_answers_parked(segment) for segment in segments):
        return Severity.DANGEROUS, PARKED_ANSWER_DESC
    if any(_eval_with_arguments(segment) for segment in segments):
        unparseable = True
    nested = [n for segment in segments for n in _nested_commands(segment)]
    nested += substitution_bodies(cmd)
    nested = list(dict.fromkeys(nested))
    if len(nested) > _MAX_NESTED_BODIES:
        unparseable = True
        nested = []
    for body in nested if _depth < _MAX_NESTED_DEPTH else []:
        severity, desc = classify(body, cwd, _depth + 1, budget)
        if severity == Severity.DANGEROUS:
            return severity, desc
        if desc == UNPARSEABLE_DESC:
            unparseable = True
        elif severity == Severity.CAUTION and caution_match is None:
            caution_match = (severity, desc)
    if unparseable:
        return Severity.CAUTION, UNPARSEABLE_DESC
    if nested and _depth >= _MAX_NESTED_DEPTH:
        return Severity.CAUTION, UNPARSEABLE_DESC
    return caution_match if caution_match else (Severity.SAFE, "")


_PATTERN_DESCS = frozenset(p.desc for p in _PATTERNS)
_CAUTION_DESCS = frozenset(p.desc for p in _PATTERNS if p.severity == Severity.CAUTION)

# A command that chains via &&, ||, ;, |, newline, backtick, or $( subshell
# is considered "compound" and is not eligible for glob bypass — the glob
# would match the head while a later segment hides destructive operations.
# Pattern-desc (category) bypass still applies, because the regex
# classifier already picked the worst-severity segment.
_COMPOUND_OP_RE = re.compile(
    r"&&|\|\||;|\n|`|\$\(|(?<!\|)\|(?!\|)"
)


def _is_compound(cmd: str) -> bool:
    return bool(_COMPOUND_OP_RE.search(cmd))


def _allowlist_match(cmd: str, allowlist: list[str], desc: str) -> tuple[str, str] | None:
    """Return ``(entry, kind)`` if ``cmd`` is allowed by any entry; else ``None``.

    Two entry shapes share one config key:
      - **Pattern-desc** (legacy): exact match against a known pattern's
        ``desc`` (e.g. ``"recursive rm"``) — allows every command of that
        severity-category. Kind = ``"category"``.
      - **Command glob** (CH.2): any other string is treated as an
        ``fnmatch`` pattern matched against the literal command
        (whitespace-trimmed). Kind = ``"glob"``. Examples:
        ``"sudo apt update"`` (exact), ``"sudo apt *"`` (wildcard),
        ``"git push --force origin my-branch"`` (exact per-branch).
        Globs never override ``DANGEROUS`` (caller short-circuits) and
        never apply to **compound** commands (``&&``, ``||``, ``;``, ``|``,
        newline, backtick, ``$( … )``) — otherwise ``"sudo apt *"`` would
        also approve ``sudo apt update && rm -rf build``.
    """
    needle = cmd.strip()
    compound = _is_compound(needle)
    for entry in allowlist:
        if not entry:
            continue
        if entry in _PATTERN_DESCS:
            if entry == desc:
                return entry, "category"
            continue
        if compound:
            continue
        if fnmatch.fnmatchcase(needle, entry):
            return entry, "glob"
    return None


def _log_decision(cmd: str, decision: Decision) -> None:
    """Append one line per non-SAFE decision to the approval audit log."""
    try:
        from alpi._log import get_subsystem_logger
        from alpi.home import get_home
        logger = get_subsystem_logger(get_home(), "approval")
        verdict = "ALLOW" if decision.allowed else "DENY"
        # Truncate the command — audit, not forensics; full text lives in the session.
        preview = cmd if len(cmd) <= 160 else cmd[:157] + "..."
        logger.info(
            "%s severity=%s pattern=%r reason=%r cmd=%r",
            verdict, decision.severity.value, decision.pattern,
            decision.reason, preview,
        )
    except Exception:  # noqa: BLE001
        pass


def check(cmd: str, cwd: str | None = None) -> Decision:
    decision = _check_inner(cmd, cwd=cwd)
    if decision.severity != Severity.SAFE:
        _log_decision(cmd, decision)
    return decision


def _check_inner(cmd: str, cwd: str | None = None) -> Decision:
    severity, desc = classify(cmd, cwd)
    if severity == Severity.SAFE:
        return Decision(allowed=True, severity=severity)

    if severity == Severity.DANGEROUS:
        return Decision(
            allowed=False, severity=severity, pattern=desc,
            reason=f"dangerous pattern: {desc}",
        )

    from alpi.home import get_home
    home = get_home()
    once_only = desc == UNPARSEABLE_DESC
    if not once_only and desc in _session_kinds(home):
        return Decision(
            allowed=True, severity=severity, pattern=desc,
            reason="session allowlist",
        )
    match = None if once_only else _allowlist_match(cmd, _persistent_allowlist(), desc)
    if match is not None:
        entry, kind = match
        reason = (
            "config allowlist"
            if kind == "category"
            else f"config allowlist (glob: {entry!r})"
        )
        return Decision(
            allowed=True, severity=severity, pattern=desc,
            reason=reason,
        )

    fn = _prompt_callback
    if fn is None:
        return Decision(
            allowed=False, severity=severity, pattern=desc,
            reason=(
                f"caution pattern: {desc} — nobody here can approve a command the "
                f"checker cannot read, so do not retry it as written. {unreadable_text_advice()}"
                if once_only else
                f"caution pattern: {desc} — no interactive approver in "
                f"this surface. Rerun from TUI to approve, or add {desc!r} "
                f"to tools.terminal.approval.allowlist in config.yaml."
            ),
        )

    try:
        choice = (fn(cmd, desc, severity, cwd) or UNANSWERED).lower()
    except Exception as e:  # noqa: BLE001
        return Decision(
            allowed=False, severity=severity, pattern=desc,
            reason=f"approval prompt crashed: {e}",
        )

    if choice == PARKED:
        from alpi.parked import COMMAND_FILED
        return Decision(allowed=False, severity=severity, pattern=desc, reason=COMMAND_FILED)
    if choice == RUN_WAITING:
        from alpi.parked import ALREADY_WAITING
        return Decision(allowed=False, severity=severity, pattern=desc, reason=ALREADY_WAITING)
    if choice == UNANSWERED:
        return Decision(
            allowed=False, severity=severity, pattern=desc,
            reason=(
                f"nobody answered the approval request for this command, so it did not run. "
                + (f"Do not retry it as written. {unreadable_text_advice()}" if once_only else
                   "Do not retry it; tell the user it needs their approval.")
            ),
        )
    if choice not in ("once", "session", "always"):
        return Decision(
            allowed=False, severity=severity, pattern=desc,
            reason=(
                "user rejected this command. Do not retry, do not "
                "prompt them to reconfirm — just move on or tell them "
                "it was denied."
            ),
        )
    if once_only:
        pass
    elif choice == "session":
        with _lock:
            _session_allowlist.setdefault(_home_key(home), set()).add(desc)
        _granted(home)
    elif choice == "always":
        try:
            _persist_always(desc)
        except Exception as e:  # noqa: BLE001
            return Decision(
                allowed=False, severity=severity, pattern=desc,
                reason=(
                    f"could not persist allowlist: {e}. The user chose \"From now on\" but the command did not run; "
                    "do not retry it. Tell them to fix config.yaml, or to choose \"Allow once\" next time."
                ),
            )
    return Decision(
        allowed=True, severity=severity, pattern=desc,
        reason=f"user approved ({choice})",
    )
