from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from typing import Any

ENV = "ALPI_VARIABLES"
ANY = "*"
NAME = re.compile(r"[a-z][a-z0-9_]{0,31}")
MAX_VARIABLES = 16
MAX_ITEMS = 64
MAX_CHARS = 256
# One variable of a process environment holds 32K characters on Windows and 128 KiB on Linux.
MAX_ENCODED = 16_000
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\ud800-\udfff]")

Value = str | list[str]


class VariablesError(ValueError):
    def __init__(self, message: str, code: str = "invalid-params"):
        super().__init__(message)
        self.code = code


def _name(raw: object) -> str:
    if not isinstance(raw, str) or not NAME.fullmatch(raw):
        raise VariablesError(f"invalid variable name {str(raw)[:40]!r}: lowercase letters, digits and _, starting with a letter, up to 32")
    return raw


def _text(name: str, raw: object) -> str:
    if not isinstance(raw, str) or not raw.strip() or len(raw) > MAX_CHARS or _CONTROL.search(raw):
        raise VariablesError(f"variable {name}: each value is one line of text, up to {MAX_CHARS} characters")
    from alpi._redact import redact
    if redact(raw) != raw:
        raise VariablesError(f"variable {name} looks like a credential: variables are stored with the conversation, never send secrets in them")
    return raw.strip()


def _items(name: str, raw: list) -> list[str]:
    if not raw or len(raw) > MAX_ITEMS:
        raise VariablesError(f"variable {name}: between 1 and {MAX_ITEMS} values")
    return list(dict.fromkeys(_text(name, item) for item in raw))


def parse(raw: object) -> dict[str, Value]:
    if raw is None:
        return {}
    if not isinstance(raw, Mapping) or len(raw) > MAX_VARIABLES:
        raise VariablesError(f"variables must be an object with up to {MAX_VARIABLES} names")
    parsed = {_name(k): _items(k, v) if isinstance(v, list) else _text(k, v) for k, v in raw.items()}
    if len(json.dumps(parsed)) > MAX_ENCODED:
        raise VariablesError(f"variables: up to {MAX_ENCODED} characters in all")
    return parsed


def parse_policy(raw: object) -> dict[str, Value]:
    policy = parse(raw)
    for name, allowed in policy.items():
        if allowed != ANY and (not isinstance(allowed, list) or ANY in allowed):
            raise VariablesError(f'variable {name}: list the values this connection may send, or "{ANY}" for any')
        if any(mark in value for value in allowed for mark in ",;"):
            raise VariablesError(f"variable {name}: an allowed value cannot contain , or ;")
    return policy


def stored_policy(raw: object) -> dict[str, Value]:
    # An entry that cannot be read is dropped, so the connection may not send that variable.
    out: dict[str, Value] = {}
    for name, allowed in raw.items() if isinstance(raw, Mapping) else ():
        try:
            out.update(parse_policy({name: allowed}))
        except VariablesError:
            continue
    return dict(list(out.items())[:MAX_VARIABLES])


def check(variables: Mapping[str, Value], policy: Mapping[str, Value] | None) -> None:
    for name, value in variables.items():
        allowed = (policy or {}).get(name)
        if allowed is None:
            raise VariablesError(f"this connection may not send the variable {name}", "forbidden")
        if allowed != ANY and (extra := [v for v in ([value] if isinstance(value, str) else value) if v not in allowed]):
            raise VariablesError(f"this connection may not send {name}={extra[0]}", "forbidden")


def _canonical(variables: Mapping[str, Value]) -> dict[str, Any]:
    return {k: v if isinstance(v, str) else sorted(v) for k, v in variables.items()}


def bind(session: Any, variables: dict[str, Value] | None, *, inherit: bool) -> None:
    if inherit and variables is None:
        return
    wanted = variables or {}
    if getattr(session, "turns", None) and _canonical(session.variables) != _canonical(wanted):
        raise VariablesError("a conversation keeps the variables it started with: open a new one to change them", "variables-changed")
    session.variables = wanted


def current() -> dict[str, Value]:
    from alpi.core.run_context import current as run
    context = run()
    return dict(context.variables) if context is not None else {}


def environ() -> dict[str, str]:
    return {ENV: json.dumps(current())}


def isolated() -> bool:
    from alpi.host.connection_context import current as connection
    return bool(current() or connection().variables)


def from_pairs(pairs: Iterable[str]) -> dict[str, Value]:
    found: dict[str, list[str]] = {}
    for pair in pairs:
        name, sep, value = pair.partition("=")
        if not sep:
            raise VariablesError(f"{pair!r}: write it as name=value")
        found.setdefault(name.strip(), []).append(value)
    return parse({k: v[0] if len(v) == 1 else v for k, v in found.items()})


def policy_from_text(text: str) -> dict[str, Value]:
    raw: dict[str, Value] = {}
    for part in filter(None, (p.strip() for p in text.split(";"))):
        name, sep, values = part.partition("=")
        items = [v.strip() for v in values.split(",") if v.strip()]
        if not sep or name.strip() in raw:
            raise VariablesError(f"{part!r}: write each variable once, as name=value,value or name=*")
        raw[name.strip()] = ANY if items == [ANY] else items
    return parse_policy(raw)


def policy_text(policy: Mapping[str, Value]) -> str:
    return "; ".join(f"{k}={v if isinstance(v, str) else ','.join(v)}" for k, v in policy.items())
