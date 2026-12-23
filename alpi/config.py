"""Config loader — reads ~/.alpi/config.yaml and ~/.alpi/.env."""

from __future__ import annotations

import contextlib
import logging
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from alpi import yamlfast
from alpi.secrets_io import safe_write_secret

try:
    import fcntl
except ImportError:
    fcntl = None

log = logging.getLogger("alpi.config")

DEFAULT_CONFIG: dict[str, Any] = {
    "model": "",
    "tiers": {
        "fast": {"model": "", "effort": ""},
        "deep": {"model": "", "effort": ""},
    },
    "workspace": "",
    "providers": {"ollama": []},
    "tools": {
        "max_steps_per_turn": 100,
        "max_parallel_tool_calls": 4,
        "call_timeout_s": 600,
        "deny": [],
        "write_paths": [],
        "read_paths": [],
        "execution": {"backend": "local", "docker_image": "python:3.12-slim"},
        "web_extract": {"model": ""},
        "read_image": {"model": ""},
        "browser": {"vision": False, "allow_local": False},
        "terminal": {
            "sandbox": False,
            "allow_network": False,
            "docker_scoped": False,
            "approval": {"allowlist": []},
            "env": {},
        },
        "tts": {
            "voice": "en-US-AriaNeural",
            "rate": "",
            "pitch": "",
            "auto_read": False,
        },
        "stt": {"model": "base", "language": ""},
        "attachments": {"max_text_tokens": 0},
    },
    "tui": {
        "show_cost": True,
        "show_tokens": True,
        "show_reasoning": True,
        "accent": "#f0b447",
        "theme": "dark",
        "auto_resume": False,
    },
    "mcp": {
        "servers": {},
    },
    "alp": {
        "link_idle_timeout_s": 60,
        "link_max_duration_s": 0,
        "working_after_s": 30,
    },
    "email": {
        "accounts": {},
    },
    "runtime": {
        "first_byte_timeout_s": 300,
        "stream_idle_timeout_s": 120,
        "stream_max_duration_s": 600,
        "max_retries": 2,
        "retry_backoff_s": 1.5,
        "max_output_tokens": 0,
        "max_reply_chars": 80000,
        "prefetch": "",
    },
    "retention": {
        "runs_days": 0,
        "sessions_days": 0,
    },
    "compaction": {
        "prune_after_tokens": 120_000,
    },
}


SEED_CONFIG: dict[str, Any] = {
    "model": DEFAULT_CONFIG["model"],
    "providers": {"ollama": []},
    "mcp": {"servers": {}},
    "email": DEFAULT_CONFIG["email"],
}


@dataclass
class WebExtractToolConfig:
    model: str = ""  # empty = use main model


@dataclass
class ReadImageToolConfig:
    model: str = ""  # empty = use main model


@dataclass
class ApprovalConfig:
    allowlist: list[str] = field(default_factory=list)


@dataclass
class ExecutionToolConfig:
    backend: str = "local"
    docker_image: str = "python:3.12-slim"


@dataclass
class TerminalToolConfig:
    sandbox: bool = False
    allow_network: bool = False
    docker_scoped: bool = False
    approval: ApprovalConfig = field(default_factory=ApprovalConfig)
    env: dict[str, str] = field(default_factory=dict)


TERMINAL_ENV_MAX = 64
TERMINAL_ENV_VALUE_MAX = 4096
# Names terminal sets itself to say who runs and where; a profile setting must never forge them.
TERMINAL_ENV_PROTECTED = frozenset({"HOME", "USER", "LOGNAME", "SHELL", "PWD", "TMPDIR", "WORKSPACE", "IFS", "BASH_ENV", "ENV", "PROMPT_COMMAND"})
# Loader and container-client variables would reach the sandbox or Docker launcher itself, not only the command.
TERMINAL_ENV_PROTECTED_PREFIXES = ("ALPI_", "LD_", "DYLD_", "DOCKER_")


def terminal_env_problem(key: Any, value: Any) -> str:
    if not isinstance(key, str) or not key or not (key[0].isalpha() or key[0] == "_") or not all(c.isalnum() or c == "_" for c in key) or not key.isascii():
        return f"tools.terminal.env key {key!r} is not a variable name"
    if key.startswith(TERMINAL_ENV_PROTECTED_PREFIXES) or key in TERMINAL_ENV_PROTECTED:
        return f"tools.terminal.env cannot set {key}"
    if not isinstance(value, str):
        return f"tools.terminal.env.{key} must be a plain string"
    if len(value) > TERMINAL_ENV_VALUE_MAX or "\x00" in value or "\n" in value or "\r" in value:
        return f"tools.terminal.env.{key} is too long or spans lines"
    if key == "PATH" and any(not part or not part.startswith("/") for part in value.split(":")):
        return "tools.terminal.env.PATH entries must be absolute directories (no empty or relative entry)"
    return ""


_TERMINAL_ENV_WARNED: set[str] = set()


def _warn_terminal_env(where: str, problem: str) -> None:
    key = f"{where}|{problem}"
    if key not in _TERMINAL_ENV_WARNED:
        _TERMINAL_ENV_WARNED.add(key)
        log.warning("%s: %s; ignored", where, problem)


def _terminal_env(raw: Any, where: str = "config.yaml") -> dict[str, str]:
    if not isinstance(raw, dict):
        return {}
    out: dict[str, str] = {}
    for key, value in raw.items():
        problem = terminal_env_problem(key, value)
        if problem:
            _warn_terminal_env(where, problem)
            continue
        if len(out) >= TERMINAL_ENV_MAX:
            _warn_terminal_env(where, f"tools.terminal.env holds more than {TERMINAL_ENV_MAX} entries; the rest")
            break
        out[key] = value
    return out


@dataclass
class BrowserToolConfig:
    vision: bool = False
    allow_local: bool = False


@dataclass
class TtsToolConfig:
    voice: str = "en-US-AriaNeural"
    rate: str = ""  # "+10%" / "-20%" / "" = neutral
    pitch: str = ""  # "+5Hz" / "-10Hz" / "" = neutral
    auto_read: bool = False


@dataclass
class SttToolConfig:
    model: str = "base"  # tiny | base | small | medium | large-v3
    language: str = ""  # "" → auto-detect


@dataclass
class AttachmentsToolConfig:
    max_text_tokens: int = 0


@dataclass
class ToolsConfig:
    max_steps_per_turn: int = 100  # ceiling on tool-calls per user turn
    max_parallel_tool_calls: int = 4
    # Seconds one tool call may run before the engine moves on without it; 0 disables. Tools with their own bound are exempt.
    call_timeout_s: float = 600.0
    # Tool names hidden from the LLM schema AND refused by the executor; unknown names are no-ops so typos are harmless.
    deny: list[str] = field(default_factory=list)
    # Folders the file tools may write in (relative entries root at the profile home); empty means no limit, None an invalid value that refuses every write.
    write_paths: list[str] | None = field(default_factory=list)
    read_paths: list[str] | None = field(default_factory=list)
    execution: ExecutionToolConfig = field(default_factory=ExecutionToolConfig)
    web_extract: WebExtractToolConfig = field(default_factory=WebExtractToolConfig)
    read_image: ReadImageToolConfig = field(default_factory=ReadImageToolConfig)
    terminal: TerminalToolConfig = field(default_factory=TerminalToolConfig)
    browser: BrowserToolConfig = field(default_factory=BrowserToolConfig)
    tts: TtsToolConfig = field(default_factory=TtsToolConfig)
    stt: SttToolConfig = field(default_factory=SttToolConfig)
    attachments: AttachmentsToolConfig = field(default_factory=AttachmentsToolConfig)


@dataclass
class MemoryConfig:
    # Post-turn reviewer cadence. 0 disables the reviewer entirely (default;
    # opt-in). N > 0 fires a daemon-thread reviewer every N user turns that
    # snapshots the conversation and writes durable facts via the memory tool.
    review_interval: int = 0


@dataclass
class ModelReasoningConfig:
    # "" | "low" | "medium" | "high" | "xhigh" | "max" — applied only to cfg.model, never to mid-chat overrides or tool sub-models. "" = no reasoning param sent ("off" coerces to "" on save).
    effort: str = ""


TIER_NAMES = ("fast", "deep")


@dataclass
class TierConfig:
    model: str = ""  # empty = tier unconfigured, resolve to main model
    effort: str = ""


@dataclass
class TiersConfig:
    fast: TierConfig = field(default_factory=TierConfig)
    deep: TierConfig = field(default_factory=TierConfig)


@dataclass
class RuntimeConfig:
    # LLM provider stale-call hardening (RT.1). A timeout of 0 disables that watchdog.
    # first_byte is generous so slow reasoning models aren't killed before their first token.
    first_byte_timeout_s: float = 300.0
    stream_idle_timeout_s: float = 120.0
    stream_max_duration_s: float = 600.0
    max_retries: int = 2
    retry_backoff_s: float = 1.5
    max_output_tokens: int = 0
    max_reply_chars: int = 80000
    prefetch: str = ""


@dataclass
class RetentionConfig:
    # Days a finished run journal / an idle session stays on disk; 0 (the default) keeps it forever.
    runs_days: int = 0
    sessions_days: int = 0


@dataclass
class CompactionConfig:
    prune_after_tokens: int = 120_000


def _retention_days(value: Any) -> int:
    # A malformed deletion policy must never coerce true or 1.5 into a one-day window.
    return value if type(value) is int and value >= 0 else 0


@dataclass
class Config:
    home: Path
    model: str
    tiers: TiersConfig = field(default_factory=TiersConfig)
    providers: dict[str, Any] = field(default_factory=dict)
    tools: ToolsConfig = field(default_factory=ToolsConfig)
    memory: MemoryConfig = field(default_factory=MemoryConfig)
    model_reasoning: ModelReasoningConfig = field(default_factory=ModelReasoningConfig)
    runtime: RuntimeConfig = field(default_factory=RuntimeConfig)
    retention: RetentionConfig = field(default_factory=RetentionConfig)
    compaction: CompactionConfig = field(default_factory=CompactionConfig)
    tui: dict[str, Any] = field(default_factory=dict)
    email: dict[str, Any] = field(default_factory=dict)
    alp: dict[str, Any] = field(default_factory=dict)
    host: dict[str, Any] = field(default_factory=dict)
    # Shared "address other machines reach this profile at" — feeds both the
    # host control plane (device pairing) and the ALP peer listener. Empty =
    # auto-detect (Tailscale then LAN). Ports stay per-plane (host.tcp_port,
    # alp.tcp_port). See docs/ALP.md → Transport and docs/CONFIG.md → network.
    network: dict[str, Any] = field(default_factory=dict)
    budget: dict[str, Any] = field(default_factory=dict)
    relay: dict[str, Any] = field(default_factory=dict)
    workspace: str = ""  # "" → fall back to cwd
    # One-line public tag-line broadcast to every workgroup this
    # profile joins. Source of truth for ``Member.bio`` on the hub.
    # Empty string = don't publish anything (peers see name only).
    # AGENT.md stays private; this is the deliberate cross-agent
    # introduction the user opts into.
    public_bio: str = ""
    paused: bool = False
    raw: dict[str, Any] = field(default_factory=dict)

    @property
    def workspace_path(self) -> Path | None:
        """Return the workspace as a resolved Path, or None if unset."""
        w = (self.workspace or "").strip()
        if not w:
            return None
        return Path(w).expanduser().resolve()

    @property
    def agent_path(self) -> Path:
        from alpi.home import agent_path as _ap

        return _ap(self.home)

    @property
    def env_path(self) -> Path:
        return self.home / ".env"

    @property
    def config_path(self) -> Path:
        return self.home / "config.yaml"


_REMOVED_SERVICE_SWITCHES = ("schedule", "alp", "workgroups", "host")


def legacy_service_switches(cfg: Config) -> dict[str, Any]:
    raw = cfg.raw.get("service")
    if not isinstance(raw, dict):
        return {}
    return {name: raw[name] for name in _REMOVED_SERVICE_SWITCHES if name in raw}


def _non_negative_float(value: Any, default: float) -> float:
    try:
        n = float(value)
    except (TypeError, ValueError):
        return float(default)
    return n if n >= 0 else float(default)


def _non_negative_int(value: Any, default: int) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return int(default)
    return n if n >= 0 else int(default)


def _call_timeout(raw: Any) -> float:
    default = float(DEFAULT_CONFIG["tools"]["call_timeout_s"])
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return default
    return max(0.0, float(raw))


def _normalize_deny(raw: Any) -> list[str]:
    """Tolerate hand-written ``tools.deny`` shapes: must be a list, items get ``strip()``, duplicates dropped, order preserved. A bare string (``deny: terminal``) collapses to ``[]`` rather than iterating chars."""
    if not isinstance(raw, list):
        return []
    seen: set[str] = set()
    out: list[str] = []
    for item in raw:
        name = str(item).strip()
        if name and name not in seen:
            seen.add(name)
            out.append(name)
    return out


def _normalize_folders(raw: Any) -> list[str] | None:
    if isinstance(raw, str):
        return [raw.strip()] if raw.strip() else None
    if not isinstance(raw, list) or any(not isinstance(item, str) or not item.strip() for item in raw):
        return None
    return _normalize_deny(raw)


def _parse_tier(raw: Any) -> TierConfig:
    if not isinstance(raw, dict):
        return TierConfig()
    from alpi.providers.reasoning import normalise_effort
    return TierConfig(
        model=str(raw.get("model", "") or "").strip(),
        effort=normalise_effort(raw.get("effort")),
    )


def _deep_merge(defaults: dict, user: dict | None) -> dict:
    """Recursive merge — user wins per-key. Defaults are deep-copied so a caller mutating ``cfg.providers["ollama"].append(...)`` can never pollute ``DEFAULT_CONFIG``; the daemon supervises many profiles in one process and a shared mutable default would leak between them."""
    import copy
    merged = copy.deepcopy(defaults)
    for key, value in (user or {}).items():
        if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def translate_shape(home: Path, user_data: Any) -> Any:
    tui = user_data.get("tui") if isinstance(user_data, dict) else None
    if not isinstance(tui, dict) or "fold" not in tui:
        return user_data
    from alpi import palette

    if home.parent.name != "profiles":
        shape = palette.TWIN_SHAPE
    else:
        shape = palette.shape_of(tui.get("shape")) or palette.legacy_shape(tui.get("fold")) or palette.DEFAULT_SHAPE
    return {**user_data, "tui": {**{k: v for k, v in tui.items() if k != "fold"}, "shape": shape}}


def load(home: Path) -> Config:
    """Read ``<home>/config.yaml`` only. ``<home>/.env`` is NOT loaded into ``os.environ`` — daemon supervises many profiles, so per-profile secrets are pulled on demand via ``home.read_profile_env`` (see ``resolve_model``)."""
    cfg_path = home / "config.yaml"

    user_data: dict[str, Any] = {}
    if cfg_path.exists():
        user_data = yamlfast.safe_load(cfg_path.read_text()) or {}
        user_data = translate_shape(home, user_data)
    data = _deep_merge(DEFAULT_CONFIG, user_data)

    tools_raw = data.get("tools") or {}
    web_extract_raw = tools_raw.get("web_extract") or {}
    read_image_raw = tools_raw.get("read_image") or {}
    terminal_raw = tools_raw.get("terminal") or {}
    execution_raw = tools_raw.get("execution") or {}
    browser_raw = tools_raw.get("browser") or {}
    tts_raw = tools_raw.get("tts") or {}
    stt_raw = tools_raw.get("stt") or {}
    att_raw = tools_raw.get("attachments") or {}
    tools_cfg = ToolsConfig(
        max_steps_per_turn=int(
            tools_raw.get("max_steps_per_turn", DEFAULT_CONFIG["tools"]["max_steps_per_turn"])
        ),
        max_parallel_tool_calls=max(1, int(
            tools_raw.get(
                "max_parallel_tool_calls",
                DEFAULT_CONFIG["tools"]["max_parallel_tool_calls"],
            )
        )),
        call_timeout_s=_call_timeout(tools_raw.get("call_timeout_s")),
        deny=_normalize_deny(tools_raw.get("deny")),
        write_paths=_normalize_folders(tools_raw.get("write_paths", [])),
        read_paths=_normalize_folders(tools_raw.get("read_paths", [])),
        execution=ExecutionToolConfig(
            backend=(
                str(execution_raw.get("backend") or "local").strip().lower()
                if str(execution_raw.get("backend") or "local").strip().lower() in {"local", "docker"}
                else "local"
            ),
            docker_image=str(execution_raw.get("docker_image") or "python:3.12-slim").strip(),
        ),
        web_extract=WebExtractToolConfig(
            model=str(web_extract_raw.get("model", "") or ""),
        ),
        read_image=ReadImageToolConfig(
            model=str(read_image_raw.get("model", "") or ""),
        ),
        terminal=TerminalToolConfig(
            sandbox=bool(terminal_raw.get("sandbox", False)),
            allow_network=bool(terminal_raw.get("allow_network", False)),
            docker_scoped=terminal_raw.get("docker_scoped") is True,
            env=_terminal_env(terminal_raw.get("env"), str(home / "config.yaml")),
            approval=ApprovalConfig(
                allowlist=[
                    str(x) for x in (
                        (terminal_raw.get("approval") or {}).get("allowlist") or []
                    )
                ],
            ),
        ),
        browser=BrowserToolConfig(
            vision=bool(browser_raw.get("vision", False)),
            allow_local=bool(browser_raw.get("allow_local", False)),
        ),
        tts=TtsToolConfig(
            voice=str(tts_raw.get("voice", "en-US-AriaNeural") or "en-US-AriaNeural"),
            rate=str(tts_raw.get("rate", "") or ""),
            pitch=str(tts_raw.get("pitch", "") or ""),
            auto_read=bool(tts_raw.get("auto_read", False)),
        ),
        stt=SttToolConfig(
            model=str(stt_raw.get("model", "base") or "base"),
            language=str(stt_raw.get("language", "") or ""),
        ),
        attachments=AttachmentsToolConfig(
            max_text_tokens=_non_negative_int(
                att_raw.get("max_text_tokens"),
                DEFAULT_CONFIG["tools"]["attachments"]["max_text_tokens"],
            ),
        ),
    )

    mem_raw = data.get("memory") or {}
    memory_cfg = MemoryConfig(
        review_interval=int(mem_raw.get("review_interval", 0) or 0),
    )

    tiers_raw = data.get("tiers") or {}
    tiers_cfg = TiersConfig(
        fast=_parse_tier(tiers_raw.get("fast")),
        deep=_parse_tier(tiers_raw.get("deep")),
    )

    reasoning_raw = data.get("model_reasoning") or {}
    # "off" persisted on disk normalises to "" on load — keeps the dataclass canonical (empty string = no param).
    from alpi.providers.reasoning import normalise_effort
    reasoning_cfg = ModelReasoningConfig(effort=normalise_effort(reasoning_raw.get("effort")))

    rt_raw = data.get("runtime") or {}
    legacy_service = user_data.get("service") or {}
    if not isinstance(legacy_service, dict):
        legacy_service = {}
    rt_defaults = DEFAULT_CONFIG["runtime"]
    runtime_cfg = RuntimeConfig(
        first_byte_timeout_s=_non_negative_float(rt_raw.get("first_byte_timeout_s"), rt_defaults["first_byte_timeout_s"]),
        stream_idle_timeout_s=_non_negative_float(rt_raw.get("stream_idle_timeout_s"), rt_defaults["stream_idle_timeout_s"]),
        stream_max_duration_s=_non_negative_float(rt_raw.get("stream_max_duration_s"), rt_defaults["stream_max_duration_s"]),
        max_retries=_non_negative_int(rt_raw.get("max_retries"), rt_defaults["max_retries"]),
        retry_backoff_s=_non_negative_float(rt_raw.get("retry_backoff_s"), rt_defaults["retry_backoff_s"]),
        max_output_tokens=_non_negative_int(rt_raw.get("max_output_tokens"), rt_defaults["max_output_tokens"]),
        max_reply_chars=_non_negative_int(rt_raw.get("max_reply_chars"), rt_defaults["max_reply_chars"]),
        prefetch=str(
            rt_raw.get("prefetch") or legacy_service.get("prefetch") or ""
        ).strip().lower(),
    )

    ret_raw = data.get("retention")
    if not isinstance(ret_raw, dict):
        ret_raw = {}
    retention_cfg = RetentionConfig(
        runs_days=_retention_days(ret_raw.get("runs_days")),
        sessions_days=_retention_days(ret_raw.get("sessions_days")),
    )

    comp_raw = data.get("compaction")
    if not isinstance(comp_raw, dict):
        comp_raw = {}
    prune_after = comp_raw.get("prune_after_tokens")
    compaction_cfg = CompactionConfig(
        prune_after_tokens=prune_after if type(prune_after) is int and prune_after >= 0 else CompactionConfig.prune_after_tokens,
    )

    return Config(
        home=home,
        model=data.get("model", DEFAULT_CONFIG["model"]),
        tiers=tiers_cfg,
        providers=data.get("providers", DEFAULT_CONFIG["providers"]),
        tools=tools_cfg,
        memory=memory_cfg,
        model_reasoning=reasoning_cfg,
        runtime=runtime_cfg,
        retention=retention_cfg,
        compaction=compaction_cfg,
        tui=data.get("tui", DEFAULT_CONFIG["tui"]),
        email=data.get("email", DEFAULT_CONFIG["email"]),
        alp=dict(data.get("alp") or {}),
        host=dict(data.get("host") or {}),
        network=dict(data.get("network") or {}),
        budget=dict(data.get("budget") or {}),
        relay=dict(data.get("relay") or {}),
        workspace=str(data.get("workspace", "") or ""),
        public_bio=str(data.get("public_bio", "") or ""),
        paused=bool(data.get("paused", False)),
        raw=user_data,
    )


CONFIG_LOCK_WAIT_S = 5.0


@contextlib.contextmanager
def config_lock(home: Path):
    # Not re-entrant: a holder that calls another locked writer hangs. Load inside it, or a concurrent change is lost.
    if fcntl is None:
        yield
        return
    home.mkdir(parents=True, exist_ok=True)
    fd = os.open(home / ".config.lock", os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        deadline = time.monotonic() + CONFIG_LOCK_WAIT_S
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"config.yaml is busy: another writer has held {home / '.config.lock'} for {CONFIG_LOCK_WAIT_S:g}s") from None
                time.sleep(0.05)
        yield
    finally:
        os.close(fd)


def save(cfg: Config) -> None:
    """Rewrite config.yaml from cfg; `_carry_unmanaged` decides which unmodelled keys of the old file survive."""
    data: dict[str, Any] = {
        "model": cfg.model,
        "providers": cfg.providers,
        "mcp": cfg.raw.get("mcp", {"servers": {}}),
        "email": _sanitize_email(cfg.email),
    }
    if cfg.workspace:
        data["workspace"] = cfg.workspace
    if cfg.relay:
        data["relay"] = cfg.relay
    if cfg.public_bio:
        data["public_bio"] = cfg.public_bio
    if cfg.paused:
        data["paused"] = True

    tiers_delta: dict[str, Any] = {}
    for tier_name in TIER_NAMES:
        tcfg: TierConfig = getattr(cfg.tiers, tier_name)
        if tcfg.model:
            row: dict[str, Any] = {"model": tcfg.model}
            if tcfg.effort:
                row["effort"] = tcfg.effort
            tiers_delta[tier_name] = row
    if tiers_delta:
        data["tiers"] = tiers_delta

    tools_delta = _tools_delta(cfg)
    if tools_delta:
        data["tools"] = tools_delta

    if cfg.model_reasoning.effort:
        data["model_reasoning"] = {"effort": cfg.model_reasoning.effort}

    tui_delta = {k: v for k, v in (cfg.tui or {}).items() if v != DEFAULT_CONFIG["tui"].get(k)}
    if tui_delta:
        data["tui"] = tui_delta

    if cfg.alp:
        data["alp"] = cfg.alp

    if cfg.host:
        data["host"] = cfg.host

    if cfg.network:
        data["network"] = cfg.network

    if cfg.budget:
        data["budget"] = cfg.budget

    rt_defaults = RuntimeConfig()
    runtime_delta = {
        k: getattr(cfg.runtime, k)
        for k in (
            "first_byte_timeout_s", "stream_idle_timeout_s", "stream_max_duration_s", "max_retries",
            "retry_backoff_s", "max_output_tokens", "max_reply_chars", "prefetch",
        )
        if getattr(cfg.runtime, k) != getattr(rt_defaults, k)
    }
    if runtime_delta:
        data["runtime"] = runtime_delta

    ret_defaults = RetentionConfig()
    retention_delta = {
        k: getattr(cfg.retention, k)
        for k in ("runs_days", "sessions_days")
        if getattr(cfg.retention, k) != getattr(ret_defaults, k)
    }
    if retention_delta:
        data["retention"] = retention_delta

    if cfg.compaction.prune_after_tokens != CompactionConfig().prune_after_tokens:
        data["compaction"] = {"prune_after_tokens": cfg.compaction.prune_after_tokens}

    if cfg.memory.review_interval:
        data["memory"] = {"review_interval": cfg.memory.review_interval}

    _carry_unmanaged(data, cfg.raw if isinstance(cfg.raw, dict) else {})
    with config_lock(cfg.config_path.parent):
        atomic_write_yaml(cfg.config_path, data)
    from alpi.home import forget_tool_availability
    forget_tool_availability()


_SAVED_KEYS = frozenset({
    "model", "providers", "mcp", "email", "workspace", "relay", "public_bio", "paused",
    "tiers", "tools", "model_reasoning", "tui", "alp", "host", "network", "budget", "runtime", "retention",
    "compaction", "memory",
})
_SAVED_TOOL_KEYS = frozenset({
    "max_steps_per_turn", "max_parallel_tool_calls", "call_timeout_s", "deny", "write_paths", "read_paths", "execution",
    "web_extract",
    "read_image", "terminal", "browser", "tts", "stt", "attachments",
})


# Keys alpi no longer reads: an old config.yaml loads fine and loses them on its next save.
_RETIRED_KEYS = frozenset({"fallback_models"})
_RETIRED_TOOL_KEYS = frozenset({"enable"})


# A key save() starts writing must join _SAVED_KEYS or _SAVED_TOOL_KEYS, or the stale value in cfg.raw overwrites it.
def _carry_unmanaged(data: dict[str, Any], raw: dict[str, Any]) -> None:
    for key, value in raw.items():
        if key not in _SAVED_KEYS and key not in _RETIRED_KEYS and key != "service":
            data[key] = value
    raw_tools = raw.get("tools")
    if isinstance(raw_tools, dict):
        tools = dict(data.get("tools") or {})
        for name, value in raw_tools.items():
            if name not in _SAVED_TOOL_KEYS and name not in _RETIRED_TOOL_KEYS:
                tools[name] = value
            elif isinstance(value, dict) and "max_result_chars" in value:
                tools[name] = {**(tools.get(name) or {}), "max_result_chars": value["max_result_chars"]}
        if tools:
            data["tools"] = tools
    raw_email = raw.get("email")
    if isinstance(raw_email, dict):
        for key in ("signing_key", "encrypt_when_pubkey_available"):
            if key in raw_email:
                data["email"][key] = raw_email[key]


def atomic_write_yaml(path: Path, data: dict[str, Any] | list[Any]) -> None:
    import tempfile
    path.parent.mkdir(parents=True, exist_ok=True)
    # Never yaml.safe_dump here: the pure emitter loses an embedded U+0085 and escapes lone surrogates into files no loader accepts.
    text = yamlfast.safe_dump(data, sort_keys=False, allow_unicode=True)
    fd, tmp_name = tempfile.mkstemp(
        dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp",
    )
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, 0o600)
        os.replace(str(tmp), str(path))
    except Exception:
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass
        raise
    if hasattr(os, "O_DIRECTORY"):
        try:
            dir_fd = os.open(str(path.parent), os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(dir_fd)
            finally:
                os.close(dir_fd)
        except OSError:
            pass


_EMAIL_ALLOWED_KEYS: dict[str, frozenset[str]] = {
    "imap": frozenset({"type", "address", "imap_host", "imap_port", "smtp_host", "smtp_port"}),
    "gmail": frozenset({"type", "address"}),
}


def _sanitize_email(email: dict) -> dict:
    from alpi.mail.accounts import valid_id
    accounts_in = (email or {}).get("accounts") or {}
    accounts_out: dict[str, Any] = {}
    for account_id, row in accounts_in.items():
        if not isinstance(row, dict) or not valid_id(str(account_id)):
            continue
        allowed = _EMAIL_ALLOWED_KEYS.get(str(row.get("type") or "imap"), _EMAIL_ALLOWED_KEYS["imap"])
        accounts_out[str(account_id)] = {k: v for k, v in row.items() if k in allowed}
    return {"accounts": accounts_out}


def _tools_delta(cfg: Config) -> dict:
    out: dict[str, Any] = {}
    d = DEFAULT_CONFIG["tools"]
    if cfg.tools.max_steps_per_turn != d["max_steps_per_turn"]:
        out["max_steps_per_turn"] = cfg.tools.max_steps_per_turn
    if cfg.tools.max_parallel_tool_calls != d["max_parallel_tool_calls"]:
        out["max_parallel_tool_calls"] = cfg.tools.max_parallel_tool_calls
    if cfg.tools.call_timeout_s != d["call_timeout_s"]:
        out["call_timeout_s"] = cfg.tools.call_timeout_s
    if cfg.tools.deny:
        out["deny"] = list(cfg.tools.deny)
    for key in ("write_paths", "read_paths"):
        folders = getattr(cfg.tools, key)
        if folders is None:
            out[key] = (cfg.raw.get("tools") or {}).get(key)
        elif folders:
            out[key] = list(folders)
    execution_out: dict[str, Any] = {}
    if cfg.tools.execution.backend != d["execution"]["backend"]:
        execution_out["backend"] = cfg.tools.execution.backend
    if cfg.tools.execution.docker_image != d["execution"]["docker_image"]:
        execution_out["docker_image"] = cfg.tools.execution.docker_image
    if execution_out:
        out["execution"] = execution_out
    if cfg.tools.web_extract.model != d["web_extract"]["model"]:
        out["web_extract"] = {"model": cfg.tools.web_extract.model}
    ri_out: dict[str, Any] = {}
    if cfg.tools.read_image.model != d["read_image"]["model"]:
        ri_out["model"] = cfg.tools.read_image.model
    if ri_out:
        out["read_image"] = ri_out
    term_d = d["terminal"]
    term_out: dict[str, Any] = {}
    if cfg.tools.terminal.sandbox != term_d["sandbox"]:
        term_out["sandbox"] = cfg.tools.terminal.sandbox
    if cfg.tools.terminal.allow_network != term_d["allow_network"]:
        term_out["allow_network"] = cfg.tools.terminal.allow_network
    if cfg.tools.terminal.docker_scoped != term_d["docker_scoped"]:
        term_out["docker_scoped"] = cfg.tools.terminal.docker_scoped
    if cfg.tools.terminal.approval.allowlist:
        term_out["approval"] = {"allowlist": list(cfg.tools.terminal.approval.allowlist)}
    raw_env = ((cfg.raw.get("tools") or {}).get("terminal") or {}).get("env") if isinstance(cfg.raw, dict) else None
    # A refused entry stays in the file for the user to fix; saving another setting must not delete it.
    if isinstance(raw_env, dict) and raw_env:
        term_out["env"] = dict(raw_env)
    elif cfg.tools.terminal.env:
        term_out["env"] = dict(cfg.tools.terminal.env)
    if term_out:
        out["terminal"] = term_out
    browser_out: dict[str, Any] = {}
    if cfg.tools.browser.vision != d["browser"]["vision"]:
        browser_out["vision"] = cfg.tools.browser.vision
    if cfg.tools.browser.allow_local != d["browser"]["allow_local"]:
        browser_out["allow_local"] = cfg.tools.browser.allow_local
    if browser_out:
        out["browser"] = browser_out
    tts_out: dict[str, Any] = {}
    if cfg.tools.tts.voice != d["tts"]["voice"]:
        tts_out["voice"] = cfg.tools.tts.voice
    if cfg.tools.tts.rate != d["tts"]["rate"]:
        tts_out["rate"] = cfg.tools.tts.rate
    if cfg.tools.tts.pitch != d["tts"]["pitch"]:
        tts_out["pitch"] = cfg.tools.tts.pitch
    if cfg.tools.tts.auto_read != d["tts"]["auto_read"]:
        tts_out["auto_read"] = cfg.tools.tts.auto_read
    if tts_out:
        out["tts"] = tts_out
    stt_out: dict[str, Any] = {}
    if cfg.tools.stt.model != d["stt"]["model"]:
        stt_out["model"] = cfg.tools.stt.model
    if cfg.tools.stt.language != d["stt"]["language"]:
        stt_out["language"] = cfg.tools.stt.language
    if stt_out:
        out["stt"] = stt_out
    if cfg.tools.attachments.max_text_tokens != d["attachments"]["max_text_tokens"]:
        out["attachments"] = {"max_text_tokens": cfg.tools.attachments.max_text_tokens}
    return out


_CLOUD_API_KEY_ENV = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "groq": "GROQ_API_KEY",
}


def tier_model(cfg: Config, tier: str | None) -> str:
    """Return the model configured for ``tier``, or "" when the tier is unset/unknown."""
    if tier not in TIER_NAMES:
        return ""
    return getattr(cfg.tiers, tier).model


def resolve_model(
    cfg: Config, *, model: str | None = None, tier: str | None = None,
    include_reasoning: bool = True,
) -> dict[str, Any]:
    """Return the litellm.completion kwargs for the currently selected model.

    Cloud api keys are read from the profile's ``<home>/.env`` (never
    ``os.environ``) so two profiles in the same daemon process can hold
    different keys for the same provider without cross-contamination.

    ``model`` override: when an explicit ``model`` is passed, the helper
    resolves THAT model's api_base / api_key and does NOT attach the
    profile's reasoning_effort (the override is a different model, not
    a different reasoning preference). The default-model path keeps
    reasoning when ``cfg.model_reasoning.effort`` is set and the model
    supports it.

    ``tier`` routing: ``"fast"`` / ``"deep"`` resolve the tier's model and
    the tier's OWN effort (never the profile effort). An unconfigured tier,
    ``"main"``, or any unknown value falls back to the default-model path,
    so profiles without ``tiers`` in config.yaml behave exactly as before.
    An explicit ``model`` wins over ``tier``.
    """
    if model is None and tier in TIER_NAMES:
        tcfg: TierConfig = getattr(cfg.tiers, tier)
        if tcfg.model:
            out = resolve_model(cfg, model=tcfg.model, include_reasoning=False)
            if tcfg.effort:
                from alpi.providers.reasoning import merge_into_kwargs, reasoning_kwargs
                extra = reasoning_kwargs(tcfg.model, tcfg.effort, cfg.providers)
                if extra:
                    out = merge_into_kwargs(out, extra)
            return out

    model_str = model or cfg.model
    head, _, rest = model_str.partition("/")
    is_default_model = model is None or model == cfg.model

    ollama_eps = {c.get("name"): c for c in cfg.providers.get("ollama", [])}
    if head in ollama_eps:
        ep = ollama_eps[head]
        from alpi.providers.ollama import _root, litellm_id
        # Ollama's /v1 endpoint cannot set the context size; drop_params because its native route rejects OpenAI-only ones.
        local: dict[str, Any] = {
            "model": litellm_id(rest),
            "api_base": _root(ep.get("url", "")),
            "drop_params": True,
        }
        if include_reasoning and is_default_model and cfg.model_reasoning.effort:
            from alpi.providers.reasoning import merge_into_kwargs, reasoning_kwargs
            extra = reasoning_kwargs(model_str, cfg.model_reasoning.effort, cfg.providers)
            if extra:
                local = merge_into_kwargs(local, extra)
        return local

    out: dict[str, Any] = {"model": model_str}
    if head == "chatgpt-plan":
        out["chatgpt_home"] = str(cfg.home)
    env_var = _CLOUD_API_KEY_ENV.get(head)
    if env_var:
        from alpi.home import read_profile_env
        key = read_profile_env(cfg.home).get(env_var, "").strip()
        if key:
            out["api_key"] = key
    if include_reasoning and is_default_model and cfg.model_reasoning.effort:
        from alpi.providers.reasoning import merge_into_kwargs, reasoning_kwargs
        extra = reasoning_kwargs(model_str, cfg.model_reasoning.effort, cfg.providers)
        if extra:
            out = merge_into_kwargs(out, extra)
    ignore = openrouter_ignore(cfg)
    if ignore and head == "openrouter":
        from alpi.providers.reasoning import merge_into_kwargs
        # An exclusion list, not a pin: OpenRouter still routes freely among every other endpoint, so :nitro sorting keeps working.
        out = merge_into_kwargs(out, {"extra_body": {"provider": {"ignore": ignore}}})
    return out


def openrouter_ignore(cfg: Config) -> list[str]:
    raw = (cfg.providers.get("openrouter") or {}).get("ignore") if isinstance(cfg.providers.get("openrouter"), dict) else None
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for item in raw:
        slug = str(item or "").strip().lower()
        if slug and slug not in out:
            out.append(slug)
    return out


DEFAULT_HOME_ACTIVE_WORKGROUPS = 5


def seed_config_for(home: Path) -> dict[str, Any]:
    # Only the default home carries the daemon-wide cap; profile homes inherit it through pipeline_queue.limit_origin.
    if home.parent.name == "profiles":
        from alpi import appearance

        return {**SEED_CONFIG, "tui": appearance.next_pair(home.parent, home.name)}
    return {**SEED_CONFIG, "alp": {**SEED_CONFIG.get("alp", {}), "max_active_workgroups": DEFAULT_HOME_ACTIVE_WORKGROUPS}}


def seed_defaults(home: Path) -> None:
    """Write a starter config.yaml on first run.

    ``.env`` is the wizard's output (``alpi setup``) — no starter
    template is shipped. The canonical list of keys lives in
    ``docs/CONFIG.md``; non-interactive deployments (CI, devcontainers)
    can populate ``.env`` directly from there.
    """
    cfg_path = home / "config.yaml"
    if not cfg_path.exists():
        safe_write_secret(
            cfg_path,
            yamlfast.safe_dump(seed_config_for(home), sort_keys=False, allow_unicode=True),
        )
