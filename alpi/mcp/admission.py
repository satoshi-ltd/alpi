"""What every path that adds or removes an MCP server runs: the malware lookup, and keeping literal env values out of config.yaml."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from typing import Any

_NPM_RUNNERS = {"npx", "npm"}
_ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_LOOKUP_CAP = 8


class ServerBlocked(ValueError):
    def __init__(self, advisories: list[str]) -> None:
        super().__init__("OSV malware check blocked this server: " + "; ".join(advisories))
        self.advisories = advisories


def check_packages(command: str, args: list[str]) -> list[str]:
    """Raise ServerBlocked on a known-malicious npm package; return the warnings (lookup unreachable) otherwise. Network: call it off the event loop."""
    runner = Path(str(command)).name.lower()
    for suffix in (".cmd", ".exe"):
        runner = runner.removesuffix(suffix)
    if runner not in _NPM_RUNNERS:
        return []
    from alpi.tools._osv import check, npm_packages

    advisories = check("npm", npm_packages(args)[:_LOOKUP_CAP])
    blocked = [a for a in advisories if a.startswith("✗")]
    if blocked:
        raise ServerBlocked(blocked)
    return advisories


def _part(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", str(text)).strip("_").upper()


def secret_name(server: str, key: str) -> str:
    # The digest keeps two servers or keys that sanitise alike (git-hub / git_hub, Token / TOKEN) on different lines.
    digest = hashlib.sha256(f"{server}\0{key}".encode()).hexdigest()[:8].upper()
    return f"MCP_{_part(server)}__{_part(key)}_{digest}"


def _own_refs(server: str, spec: Any) -> set[str]:
    env = spec.get("env") if isinstance(spec, dict) else None
    if not isinstance(env, dict):
        return set()
    return {secret_name(server, str(k)) for k, v in env.items() if isinstance(v, str) and v == f"env:{secret_name(server, str(k))}"}


def _env_line_value(value: str) -> str:
    # read_profile_env strips outer whitespace and one pair of matching quotes; one extra pair keeps such a value whole.
    quoted = len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'"
    return f'"{value}"' if quoted or value != value.strip() else value


def _plan_env(server: str, env: Any) -> tuple[dict[str, str], dict[str, str]]:
    if not isinstance(env, dict):
        raise ValueError("env must be a map of NAME to value")
    stored: dict[str, str] = {}
    secrets: dict[str, str] = {}
    for raw_key, raw_value in env.items():
        key = str(raw_key).strip()
        value = "" if raw_value is None else str(raw_value)
        if not _ENV_NAME.fullmatch(key):
            raise ValueError(f"invalid env name {key!r}")
        if "\x00" in value or len(value.splitlines()) > 1 or value != "".join(value.splitlines()):
            raise ValueError(f"the value of {key} cannot contain a line break or NUL")
        if value == "" or value.startswith("env:"):
            stored[key] = value
            continue
        ref = secret_name(server, key)
        secrets[ref] = _env_line_value(value)
        stored[key] = f"env:{ref}"
    return stored, secrets


def _drop(home: Path, refs: set[str]) -> None:
    from alpi.model_selector import _remove_env_key

    for ref in refs:
        _remove_env_key(home / ".env", ref)


def _servers(cfg: Any) -> dict[str, Any]:
    mcp = cfg.raw.get("mcp")
    if not isinstance(mcp, dict):
        mcp = cfg.raw["mcp"] = {}
    servers = mcp.get("servers")
    if not isinstance(servers, dict):
        servers = mcp["servers"] = {}
    return servers


def _refs_in(env: Any) -> set[str]:
    values = env.values() if isinstance(env, dict) else []
    return {v[len("env:"):] for v in values if isinstance(v, str) and v.startswith("env:")}


def save_server(home: Path, name: str, command: str, args: list[str], env: Any) -> None:
    """Store the server: literal env values go to the profile's .env under a name scoped to the server, config.yaml keeps only `env:NAME` references."""
    from alpi import config as cfg_mod
    from alpi.home import read_profile_env
    from alpi.model_selector import _append_env

    stored, secrets = _plan_env(name, env)
    cfg = cfg_mod.load(home)
    servers = _servers(cfg)
    stale = _own_refs(name, servers.get(name)) - set(secrets)
    before = read_profile_env(home)
    try:
        for ref, value in secrets.items():
            _append_env(home / ".env", ref, value)
        servers[name] = {"command": command, "args": list(args), "env": stored}
        cfg_mod.save(cfg)
    except BaseException:
        # A failed add leaves .env as it was: a line that existed keeps its old value, a new one goes.
        for ref in secrets:
            if ref in before:
                _append_env(home / ".env", ref, _env_line_value(before[ref]))
            else:
                _drop(home, {ref})
        raise
    _drop(home, stale)


def remove_server(home: Path, name: str) -> bool:
    from alpi import config as cfg_mod

    cfg = cfg_mod.load(home)
    servers = _servers(cfg)
    if name not in servers:
        return False
    spec = servers.pop(name)
    cfg_mod.save(cfg)
    forget_env(home, name, spec)
    return True


def forget_env(home: Path, server: str, spec: Any, keep: Any = None) -> None:
    """Drop the .env lines this server's spec owns, except those the env map `keep` still references."""
    _drop(home, _own_refs(server, spec) - _refs_in(keep))
