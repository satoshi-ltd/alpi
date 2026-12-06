"""Best-effort redaction of secret-shaped values before persisting
session logs. Value-pattern only, except HTTP credential header names — we do
NOT redact by generic key names to avoid corrupting `--continue` resume on
legitimate fields whose name happens to contain ``password`` / ``token`` / etc."""

from __future__ import annotations

import re
import zlib
from typing import Any


_REDACTED = "[REDACTED]"
_LONE_SURROGATE = re.compile("[\ud800-\udfff]")

# (pattern, replacement); most map the whole match to [REDACTED], structured ones keep surrounding shape.
_VALUE_PATTERNS: tuple[tuple[re.Pattern, str], ...] = (
    (re.compile(r"sk-[A-Za-z0-9_-]{16,}"), _REDACTED),
    (re.compile(r"ghp_[A-Za-z0-9]{20,}"), _REDACTED),
    (re.compile(r"\bgh[osur]_[A-Za-z0-9]{20,}"), _REDACTED),
    (re.compile(r"\b(?:hf|npm)_[A-Za-z0-9]{30,}"), _REDACTED),
    (re.compile(r"\bpypi-[A-Za-z0-9_-]{40,}"), _REDACTED),
    (re.compile(r"\bdckr_pat_[A-Za-z0-9_-]{20,}"), _REDACTED),
    (re.compile(r"\btskey-[A-Za-z0-9-]{16,}"), _REDACTED),
    (re.compile(r"\bATATT[A-Za-z0-9_=-]{20,}"), _REDACTED),
    (re.compile(r"\b[sr]k_live_[A-Za-z0-9]{16,}"), _REDACTED),
    (re.compile(r"\bGOCSPX-[A-Za-z0-9_-]{20,}"), _REDACTED),
    (re.compile(r"(https://hooks\.slack\.com/services/)[A-Za-z0-9/]{20,}"), r"\1[REDACTED]"),
    (re.compile(r"xox[abprs]-[A-Za-z0-9-]{10,}"), _REDACTED),
    (re.compile(r"AIza[A-Za-z0-9_-]{30,}"), _REDACTED),
    (re.compile(r"AKIA[0-9A-Z]{16}"), _REDACTED),
    (re.compile(r"\d{8,12}:[A-Za-z0-9_-]{30,}"), _REDACTED),
    (re.compile(r"github_pat_[A-Za-z0-9_]{20,}"), _REDACTED),
    (re.compile(r"glpat-[A-Za-z0-9_-]{20,}"), _REDACTED),
    (re.compile(r"gsk_[A-Za-z0-9]{20,}"), _REDACTED),
    (re.compile(r"ya29\.[A-Za-z0-9_-]{20,}"), _REDACTED),
    (re.compile(r"\b1//0[A-Za-z0-9_-]{20,}"), _REDACTED),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"), _REDACTED),
    (re.compile(r"(?i)\b(bearer)\s+(?=[A-Za-z._~/-]*[0-9+=])[A-Za-z0-9._~+/=-]{16,}"), r"\1 [REDACTED]"),
    (re.compile(r"(?i)(authorization:[ \t]*basic[ \t]+)[A-Za-z0-9+/]{8,}={0,2}"), r"\1[REDACTED]"),
    (re.compile(r"(?i)\b((?:set-)?cookie[ \t]*:[ \t]*)[^\s=;:'\"]+=[^\r\n'\"]*"), r"\1[REDACTED]"),
    (re.compile(r"(?i)\b(x-api-key[ \t]*:[ \t]*)[A-Za-z0-9._~+/=-]{16,}"), r"\1[REDACTED]"),
    (re.compile(r"(?i)([\"'](?:set-)?cookie[\"']\s*:\s*[\"'])[^\"'\s=;]+=[^\"']*"), r"\1[REDACTED]"),
    (re.compile(r"(?i)([\"']x-api-key[\"']\s*:\s*[\"'])[A-Za-z0-9._~+/=-]{16,}"), r"\1[REDACTED]"),
    # Not a value that reads as code (a call, an index, a dotted name without digits): a stored session is read back on resume. `=` ends the value, or a run of `token=` would be rescanned from every one of them.
    (re.compile(r"(?i)\b(access_token|refresh_token|id_token|client_secret|api_?key|token)=(?![\[$])(?![A-Za-z_]+(?:\.[A-Za-z_]+)+(?![^=&\s\"'()\[\],;]))(?=([^=&\s\"'()\[\],;]{16,}={0,2}))\2(?![(\[=])"), r"\1=[REDACTED]"),
    # Only a whole line of an env file or an `env` dump: a session is read back on resume, so an assignment inside code must survive.
    (re.compile(r"(?m)^([ \t]*(?:export[ \t]+)?[A-Z0-9_]{0,56}(?:SECRET|API_?KEY|ACCESS_KEY|TOKEN|PASSW(?:OR)?D)=[\"']?)(?![$=\s\[\"'])[^\s\"'()\[\]]{6,}(?=[\s\"']|$)"), r"\1[REDACTED]"),
    (re.compile(r"(?i)\b(auth_token|pairing_token|device_token)=(?=[A-Za-z_~+/=-]*[0-9])[A-Za-z0-9_~+/=-]{16,}"), r"\1=[REDACTED]"),
    (re.compile(r"(?i)([?&]passw(?:or)?d)=[^&\s\"'()\[\],;]{6,}"), r"\1=[REDACTED]"),
    (re.compile(r"(?i)([\"']passw(?:or)?d[\"']\s*:\s*[\"'])[^\"']{6,}"), r"\1[REDACTED]"),
    # user:pass@ in a URL — keep the scheme, drop the credentials; the scheme stays bounded to keep the scan linear.
    (re.compile(r"(?P<scheme>[a-zA-Z0-9+.-]{1,32}://)[^/\s:@]+:[^/\s@]+@"),
     r"\g<scheme>[REDACTED]@"),
)
_PEM_BEGIN = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----")
_PEM_END = re.compile(r"-----END [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----")
# A key body as a cap leaves it: base64 groups of 16 or more split by line ends, indentation or single spaces, after any armour header lines. Prose words are shorter than a group.
_SEP = r"(?:\s|\\[nr])"
_ARMOUR = rf"(?:{_SEP}*[A-Za-z][A-Za-z-]{{0,30}}: [^\r\n\\]{{0,200}})*"
_PEM_BODY = re.compile(rf"{_ARMOUR}(?:{_SEP}*[A-Za-z0-9+/=]{{16,}})*(?:(?:\r?\n|\\[nr])[ \t]*[A-Za-z0-9+/=]+)?")
_PEM_KEY_LINE = re.compile(rf"{_ARMOUR}{_SEP}*(?:[A-Za-z0-9+/=]{{16,}}{_SEP}+)*[A-Za-z0-9+/=]{{40}}")
# Reversed text: the short last line of a block (a PGP checksum, the end of the key) comes first.
_PEM_BODY_REVERSED = re.compile(r"(?:\s|[nr]\\)*(?:[A-Za-z0-9+/=]{1,15}(?:\n\r?|[nr]\\)[ \t]*)?(?:(?:\s|[nr]\\)*[A-Za-z0-9+/=]{16,})*")
_PEM_LONG_GROUP = re.compile(r"[A-Za-z0-9+/=]{40}")
_HEADER_KEYS = frozenset({"cookie", "set-cookie", "x-api-key", "authorization", "proxy-authorization"})
# Changes whenever a rule does: a transcript row written under another revision is redacted again before it is reused.
REVISION = format(zlib.crc32("\n".join(
    [f"{pat.pattern}\t{repl}" for pat, repl in _VALUE_PATTERNS]
    + [_PEM_BEGIN.pattern, _PEM_END.pattern, _PEM_BODY.pattern, _PEM_KEY_LINE.pattern, _PEM_BODY_REVERSED.pattern, _PEM_LONG_GROUP.pattern, *sorted(_HEADER_KEYS)],
).encode()), "08x")


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            scrub_surrogates(k): _REDACTED if _is_header_secret(k, v) else redact(v)
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, tuple):
        return tuple(redact(item) for item in value)
    if isinstance(value, str):
        return _redact_string(value)
    return value


def _is_header_secret(key: Any, value: Any) -> bool:
    return isinstance(key, str) and key.casefold() in _HEADER_KEYS and isinstance(value, str) and bool(value)


def scrub_surrogates(key: Any) -> Any:
    return _LONE_SURROGATE.sub("\ufffd", key) if isinstance(key, str) else key


def _redact_string(s: str) -> str:
    out = _LONE_SURROGATE.sub("\ufffd", s)
    for pat, repl in _VALUE_PATTERNS:
        out = pat.sub(repl, out)
    return _redact_pem(out)


def _redact_pem(s: str) -> str:
    parts: list[str] = []
    pos = 0
    # Searched again only once the scan has passed it, and never after a miss: many markers cannot rescan the tail.
    end = _PEM_END.search(s)
    begin = _PEM_BEGIN.search(s)
    while True:
        if end is not None and end.start() < pos:
            end = _PEM_END.search(s, pos)
        if begin is not None and begin.start() < pos:
            begin = _PEM_BEGIN.search(s, pos)
        if end is not None and (begin is None or end.start() < begin.start()):
            run = _PEM_BODY_REVERSED.match(s[pos:end.start()][::-1]).group()
            if _PEM_LONG_GROUP.search(run):
                parts += [s[pos:end.start() - len(run)], _REDACTED]
            else:
                parts.append(s[pos:end.end()])
            pos = end.end()
            continue
        if begin is None:
            break
        if end is not None:
            parts += [s[pos:begin.start()], _REDACTED]
            pos = end.end()
            continue
        if _PEM_KEY_LINE.match(s, begin.end()):
            parts += [s[pos:begin.start()], _REDACTED]
            pos = _PEM_BODY.match(s, begin.end()).end()
        begin = _PEM_BEGIN.search(s, max(pos, begin.end()))
    if not parts:
        return s
    parts.append(s[pos:])
    return "".join(parts)
