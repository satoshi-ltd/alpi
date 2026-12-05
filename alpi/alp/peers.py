"""ALP peer list — ``~/.alpi/<profile>/peers.yaml``.

One file per profile. Each entry pins a remote agent's pubkey
and declares which methods that peer may invoke on us. Fail-
closed: peers not in the list are rejected at the transport
layer before payloads are parsed; methods not in ``allow`` are
rejected with ``-32001 capability-denied``.
"""

from __future__ import annotations

import contextlib
import re
import sys
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

import yaml


if sys.platform == "win32":
    import msvcrt
    _fcntl = None
else:
    import fcntl as _fcntl
    msvcrt = None


_ALP_DIR = "alp"
_FILENAME = "peers.yaml"


@contextlib.contextmanager
def _locked(home: Path) -> Iterator[None]:
    lock_path = home / _ALP_DIR / "peers.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    f = open(lock_path, "w")
    try:
        if sys.platform == "win32":
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
        else:
            _fcntl.flock(f.fileno(), _fcntl.LOCK_EX)
        yield
    finally:
        try:
            if sys.platform == "win32":
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                _fcntl.flock(f.fileno(), _fcntl.LOCK_UN)
        finally:
            f.close()


def update(home: Path, mutator: Callable[[list["Peer"]], list["Peer"] | None]) -> list["Peer"]:
    with _locked(home):
        peers = load(home)
        result = mutator(peers)
        if result is None:
            return peers
        save_unsafe(home, result)
        return result


@dataclass
class Peer:
    id: str                                        # human handle
    pubkey: str                                    # base64 Ed25519 public key — identity
    alias: str = ""                                # optional display label
    address: str | None = None                     # host:port for inter-machine; None for intra-profile
    allow: list[str] = field(default_factory=list)
    budget: dict[str, Any] = field(default_factory=dict)
    rate_limit: dict[str, Any] = field(default_factory=dict)
    tools: Any = field(default_factory=dict)

    def allowed_tools(self) -> frozenset[str] | None:
        # Absent = no policy (None). Present but malformed raises: the handler refuses the turn instead of running it unrestricted.
        raw = self.tools
        if raw == {}:
            return None
        if not isinstance(raw, dict):
            raise PolicyError(
                f"peer {self.id!r}: `tools` must be a mapping with an `allow` list, "
                f"got {type(raw).__name__}",
            )
        if "deny" in raw:
            raise PolicyError(
                f"peer {self.id!r}: `tools.deny` is no longer supported; list the tools "
                "this peer may run under `tools.allow`",
            )
        unknown = sorted(str(k) for k in raw if k != "allow")
        if unknown:
            raise PolicyError(
                f"peer {self.id!r}: unknown key(s) under `tools`: {', '.join(unknown)} "
                "(only `allow` is supported)",
            )
        return frozenset(validate_allow_entries(raw.get("allow"), peer_id=self.id))

    def may_call(self, method: str) -> bool:
        """Capability check — empty allow list denies everything.
        ``workgroup.*`` bypasses the allow list; membership (enforced
        per-handler with ``-32008 workgroup-not-member``) is the real
        gate, and ``workgroup.join`` doesn't retroactively edit
        ``peers.yaml``."""
        if method.startswith("workgroup."):
            return True
        return method in self.allow


class PolicyError(ValueError):
    pass


_TOOL_ENTRY = re.compile(r"[A-Za-z0-9_.*-]+(?::[A-Za-z0-9_.-]+)?")


def validate_allow_entries(allow: Any, *, peer_id: str = "") -> list[str]:
    who = f"peer {peer_id!r}: " if peer_id else ""
    if not isinstance(allow, list):
        raise PolicyError(
            f"{who}`tools.allow` must be a list of tool names, got {type(allow).__name__}",
        )
    names: list[str] = []
    for item in allow:
        name = item.strip() if isinstance(item, str) else ""
        if not name or not _TOOL_ENTRY.fullmatch(name):
            raise PolicyError(
                f"{who}`tools.allow` entry {item!r} is not a tool name, `*` pattern or `tool:action`",
            )
        if name not in names:
            names.append(name)
    return names


def path(home: Path) -> Path:
    return home / _ALP_DIR / _FILENAME


def load(home: Path) -> list[Peer]:
    """Read + parse the peer list. Missing / malformed → empty list,
    never raises. Invalid entries (missing id or pubkey) are skipped
    with no warning — the transport drops traffic for unknown peers
    anyway, so a broken entry is equivalent to 'peer not configured'."""
    p = path(home)
    if not p.exists():
        return []
    try:
        raw = yaml.safe_load(p.read_text()) or []
    except yaml.YAMLError:
        return []
    if not isinstance(raw, list):
        return []
    out: list[Peer] = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        if "id" not in entry or "pubkey" not in entry:
            continue
        out.append(Peer(
            id=str(entry["id"]),
            pubkey=str(entry["pubkey"]),
            alias=str(entry.get("alias") or ""),
            address=entry.get("address"),
            allow=[str(m) for m in (entry.get("allow") or [])],
            budget=dict(entry.get("budget") or {}),
            rate_limit=dict(entry.get("rate_limit") or {}),
            tools=entry.get("tools") if "tools" in entry else {},
        ))
    return out


def save_unsafe(home: Path, peers: list[Peer]) -> None:
    from alpi.config import atomic_write_yaml
    p = path(home)
    data = [asdict(peer) for peer in peers]
    for entry in data:
        if not entry.get("alias"):
            entry.pop("alias", None)
        if entry.get("address") is None:
            entry.pop("address", None)
        if not entry.get("budget"):
            entry.pop("budget", None)
        if not entry.get("rate_limit"):
            entry.pop("rate_limit", None)
        if entry.get("tools") == {}:
            entry.pop("tools", None)
    atomic_write_yaml(p, data)
    from alpi.home import forget_tool_availability
    forget_tool_availability()


def save(home: Path, peers: list[Peer]) -> None:
    with _locked(home):
        save_unsafe(home, peers)


def get_by_id(home: Path, peer_id: str) -> Peer | None:
    for p in load(home):
        if p.id == peer_id:
            return p
    return None


def get_by_pubkey(home: Path, pubkey_b64: str) -> Peer | None:
    for p in load(home):
        if p.pubkey == pubkey_b64:
            return p
    return None


def add(home: Path, peer: Peer) -> None:
    def _mutate(peers: list[Peer]) -> list[Peer]:
        if any(p.id == peer.id for p in peers):
            raise ValueError(f"peer {peer.id!r} already exists; remove it first")
        if any(p.pubkey == peer.pubkey for p in peers):
            raise ValueError("peer with pubkey already pinned under a different id")
        peers.append(peer)
        return peers
    update(home, _mutate)


def parse_allow_arg(raw: str | None, *, peer_id: str = "") -> list[str] | None:
    if raw is None:
        return None
    return validate_allow_entries([m.strip() for m in raw.split(",") if m.strip()], peer_id=peer_id)


def set_allowed_tools(home: Path, peer_id: str, allow: list[str] | None) -> bool:
    names = None if allow is None else validate_allow_entries(allow, peer_id=peer_id)
    found = [False]

    def _mutate(peers: list[Peer]) -> list[Peer] | None:
        for p in peers:
            if p.id == peer_id:
                found[0] = True
                p.tools = {} if names is None else {"allow": names}
                return peers
        return None
    update(home, _mutate)
    return found[0]


def remove(home: Path, peer_id: str) -> bool:
    removed = [False]
    def _mutate(peers: list[Peer]) -> list[Peer] | None:
        kept = [p for p in peers if p.id != peer_id]
        if len(kept) == len(peers):
            return None
        removed[0] = True
        return kept
    update(home, _mutate)
    return removed[0]


def local_socket_path(peer: Peer) -> Path:
    # Pubkey-first; peer.id is a user-chosen alias, not a routing key.
    from alpi import home as home_mod
    match = home_mod.find_home_by_pubkey(peer.pubkey) if peer.pubkey else None
    if match is None:
        root = home_mod.alpi_root()
        match = root if peer.id == "default" else root / "profiles" / peer.id
    return match / "alp" / "alp.sock"
