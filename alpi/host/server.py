from __future__ import annotations

import asyncio
import ipaddress
import json
import re
import logging
import os
import time
from collections import defaultdict
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import Any, Awaitable, Callable

import websockets
from websockets.asyncio.server import ServerConnection, serve as ws_serve

from alpi._redact import scrub_surrogates
from alpi.alp.rate_limit import RateLimiter
from alpi.host import workers
from alpi.host.tailscale import is_tailscale_ip


log = logging.getLogger("alpi.host.server")

DEFAULT_TCP_PORT = 49200
WS_AUTH_TIMEOUT_SECONDS = 10.0
WS_AUTH_RECHECK_SECONDS = 1.0
WS_CLOSE_TIMEOUT_SECONDS = 1.0
WS_REVOCATION_RETRY_SECONDS = 5.0
WS_MAX_CONNECTIONS = 128
WS_MAX_CONNECTIONS_PER_DEVICE = 8
# Sockets still waiting for their first frame: each may hold a full-size message before its token is checked.
WS_MAX_PREAUTH = 16
WS_MAX_PREAUTH_PER_SOURCE = 8
WS_MAX_RPCS_PER_DEVICE = 8
WS_MAX_QUEUE = (16, 4)
WS_PROBE_TIMEOUT_SECONDS = 2.0
WS_POLICY_REPLY_GRACE_SECONDS = 2.0
_POLICY_MUTATING_METHODS = frozenset({
    "host.connections.update",
    "host.devices.promote",
    "host.devices.demote",
    "host.devices.set_profiles",
})
WS_AUTH_FAILURES_PER_MINUTE = 10
WS_CLOSE_REASON_RATE_LIMITED = "auth-rate-limited"


def _env_number(
    name: str, default: int | float, *, minimum: float, maximum: float,
) -> int | float:
    raw = str(os.environ.get(name) or "").strip()
    if not raw:
        return default
    try:
        value = int(raw) if isinstance(default, int) else float(raw)
    except ValueError:
        log.warning("ignoring invalid %s=%r", name, raw)
        return default
    if not minimum <= value <= maximum:
        log.warning("ignoring out-of-range %s=%r", name, raw)
        return default
    return value


def _max_message_bytes() -> int:
    # Sized to the attachment contract: staging inlines a whole file as base64 in one JSON-RPC message.
    from alpi.attachments import MAX_FILE_BYTES
    return MAX_FILE_BYTES * 4 // 3 + 64 * 1024

# Reserved for the local Unix socket — even an admin remote device cannot rebind the network; restart and update stay open to remote admins by design.
_LOCAL_ONLY_METHODS = frozenset({
    "host.chat.delegate",
    "host.network.status",
    "host.network.set_advertised",
    "host.network.restart_host_server",
})

_LOCAL_ONLY_CONFIG_KEYS = frozenset({
    "alp.tcp_port",
    "host.tcp_port",
    "host.allow_public_bind",
    "host.endpoints",
    "network.host",
})

def _without_internal_detail(send: SendCoro) -> SendCoro:
    # Handlers copy exception text into internal-error detail in many places; a remote caller must see none of it.
    async def stripped(payload: dict[str, Any]) -> None:
        error = payload.get("error") if isinstance(payload, dict) else None
        if isinstance(error, dict) and error.get("code") == -32603 and "data" in error:
            payload = {**payload, "error": {k: v for k, v in error.items() if k != "data"}}
        await send(payload)
    return stripped


def _touches_local_only_config(key: str) -> bool:
    # The handler refuses empty segments, but the gate must not depend on that: compare the normalised key, its parents and its children.
    normalised = ".".join(part.strip() for part in key.split(".") if part.strip())
    if not normalised:
        return False
    return any(
        protected == normalised
        or protected.startswith(normalised + ".")
        or normalised.startswith(protected + ".")
        for protected in _LOCAL_ONLY_CONFIG_KEYS
    )


# Require ``role == "admin"`` when called over WS. Local socket bypasses (see ``devices.validate_and_lookup_role`` for the empty-store bootstrap).
_ADMIN_METHODS = frozenset({
    "host.providers.set_key",
    "host.providers.unset_key",
    "host.providers.add_ollama",
    "host.providers.remove_ollama",
    "host.providers.add_openrouter_model",
    "host.providers.remove_openrouter_model",
    "host.providers.ollama_models",
    "host.providers.chatgpt_status",
    "host.providers.chatgpt_begin",
    "host.providers.chatgpt_finish",
    "host.providers.chatgpt_logout",
    "host.peers.add",
    "host.peers.remove",
    "host.peers.pending_list",
    "host.peers.pending_accept",
    "host.peers.pending_discard",
    "host.peers.ping",
    "host.identity.draft",
    "host.profile.create",
    "host.profile.delete",
    "host.profile.storage",
    "host.config.set_field",
    "host.config.unset_field",
    "host.profile.memory_read",
    "host.profile.memory_usage",
    "host.profile.attention",
    "host.profile.memory_write",
    "host.skills.list",
    "host.skill.read",
    "host.skill.file",
    "host.schedule.list",
    "host.outputs.list",
    "host.outputs.read",
    "host.outputs.mark_read",
    "host.outputs.mark_unread",
    "host.outputs.mark_all_read",
    "host.outputs.delete",
    "host.cleanup.plan",
    "host.cleanup.apply",
    "host.mcp.add",
    "host.mcp.remove",
    "host.mcp.tools",
    "host.email.status",
    "host.email.config",
    "host.email.probe",
    "host.email.add",
    "host.email.remove",
    "host.email.gmail.begin",
    "host.email.gmail.exchange",
    "host.sandbox.set",
    "host.sandbox.network",
    "host.voice.set_voice",
    "host.voice.set_auto_read",
    "host.schedule.fire",
    "host.schedule.remove",
    "host.schedule.set_paused",
    "host.tools.set_denied",
    "host.skills.set_disabled",
    "host.schedule.set_tz",
    "host.workgroup.create",
    "host.workgroup.update",
    "host.workgroup.add_member",
    "host.workgroup.kick",
    "host.workgroup.remove",
    "host.workgroup.action",
    "host.workgroup.trigger",
    "host.workgroup.recipes.list",
    "host.workgroup.launch_recipe",
    "host.approval.respond",
    "host.approval.allowlist",
    "host.approval.ask_again",
    "host.daemon.restart",
    "host.daemon.update",
    "host.devices.list",
    "host.devices.generate",
    "host.devices.revoke",
    "host.devices.rename",
    "host.devices.promote",
    "host.devices.demote",
    "host.devices.set_profiles",
    "host.connections.list",
    "host.connections.create",
    "host.connections.add_device",
    "host.connections.pairing_status",
    "host.connections.cancel_pairing",
    "host.connections.update",
    "host.connections.set_status",
    "host.connections.delete",
    "host.connections.revoke_device",
    "host.connections.summary",
    "host.connections.usage_daily",
    "host.audit.list",
    "host.usage.daily",
    "host.usage.workgroup.daily",
})

# Admin verbs a provisioner device may call on its OWN connection; the connection_id match is the whole guard.
_SELF_SERVICE_METHODS = frozenset({
    "host.connections.add_device",
    "host.connections.pairing_status",
    "host.connections.cancel_pairing",
    "host.connections.revoke_device",
})


def _self_service_allowed(method: str, meta: "AuthMeta | None", params: dict[str, Any]) -> bool:
    if meta is None or not meta.provisioner or method not in _SELF_SERVICE_METHODS:
        return False
    return bool(meta.connection_id) and params.get("connection_id") == meta.connection_id


# host.profile.detail leaks Settings-only fields (providers, models, mcps, peers, sandbox, workspace path…) inside its result blob. Members hit it from ChatPane for `voice_id`, so we can't gate the whole verb — instead redact the result down to the chat-essential fields when role != admin.
_MEMBER_DETAIL_KEEP = frozenset({"voice_id", "voice_auto_read"})

# Sections of host.settings.profile_snapshot whose standalone verb is admin-only — stripped for members so the aggregate never leaks what the per-section RPC would reject.
_SNAPSHOT_ADMIN_SECTIONS = frozenset({"usage", "schedules", "email", "storage"})

# Dropped from a member's live stream AND history — else the event bus re-exposes what host.outputs.*/schedule.*/usage.* deny (schedule.* matched by prefix in _is_member_blocked_event).
_MEMBER_BLOCKED_EVENTS = frozenset({
    "agent.message",
    "output.created",
    "output.updated",
    "budget.threshold",
    "attention.changed",
})


def _is_member_blocked_event(kind: Any) -> bool:
    return isinstance(kind, str) and (
        kind in _MEMBER_BLOCKED_EVENTS or kind.startswith("schedule.")
    )

# Methods that don't operate on a single profile — exempt from the scope gate. New profile-handling RPCs MUST default to denied for scoped members; add here only when the verb is truly profile-agnostic (or aggregates across profiles and the response gets scope-filtered downstream).
_SCOPE_FREE_METHODS = frozenset({
    "host.version",
    "host.ping",
    "host.profiles.list",
    "host.profile.summaries",
    "host.workgroups.list",
    "host.events.subscribe",
    "host.events.history",
    "host.approval.pending",
    "host.clarification.pending",
    "host.activity.list",
    "host.approval.respond",
    "host.chat.cancel",  # The handler checks the active request’s profile, never a caller-supplied one.
    "host.connections.register_device",
    "host.connections.add_device",
    "host.connections.pairing_status",
    "host.connections.cancel_pairing",
    "host.connections.revoke_device",
    "host.workgroup.recipes.describe",
})


HandlerResult = dict[str, Any]
Handler = Callable[
    [dict[str, Any], "Server"],
    "HandlerResult | Awaitable[HandlerResult]",
]
StreamFrameSender = Callable[[dict[str, Any]], Awaitable[None]]
StreamHandler = Callable[
    [dict[str, Any], "Server", StreamFrameSender],
    Awaitable[None],
]
SendCoro = Callable[[dict[str, Any]], Awaitable[None]]


class HandlerError(Exception):
    def __init__(self, code: int, message: str, data: Any = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.data = data


@dataclass
class WebSocketMetrics:
    handshakes: int = 0
    handshakes_rejected: int = 0
    auth_failures: int = 0
    auth_timeouts: int = 0
    protocol_failures: int = 0
    device_connections_rejected: int = 0
    auth_rate_limited: int = 0
    device_rpcs_rejected: int = 0
    peak_connections: int = 0
    revoked_connections: int = 0
    stale_connections_evicted: int = 0
    pairing_exchange_attempts: int = 0
    preauth_rejected: int = 0
    unlisted_proxy_refusals: int = 0


_DEVICE_THROTTLED = object()
# A first frame above this is decoded only after the token found in its raw text authenticates, so no object graph is built for strangers.
_PREAUTH_PARSE_CHARS = 64 * 1024
_PAIRING_MAX_CHARS = 64 * 1024
_RAW_AUTH_TOKEN = re.compile(r'"auth_token"\s*:\s*"([A-Za-z0-9_\-.~+/=]{1,512})"')


class _Connection(ServerConnection):
    spoke = False

    def data_received(self, data: bytes) -> None:
        self.spoke = True
        super().data_received(data)


def _not_a_silent_probe(record: logging.LogRecord) -> bool:
    # A load balancer's TCP health check opens and closes without a byte, hundreds of times a minute.
    peer = getattr(record, "websocket", None)
    return not (isinstance(peer, _Connection) and not peer.spoke)


logging.getLogger("websockets.server").addFilter(_not_a_silent_probe)


class Server:
    def __init__(
        self,
        home: Path,
        tcp_bind: tuple[str, int] | None = None,
        allow_public_bind: bool = False,
    ) -> None:
        self.home = home
        self.handlers: dict[str, Handler] = {}
        self.stream_handlers: dict[str, StreamHandler] = {}
        self._server: asyncio.AbstractServer | None = None
        self._ws_server: Any | None = None
        self._ws_auth_watch_task: asyncio.Task[None] | None = None
        self._credentials_ready: bool | None = None
        self._allow_public_bind = allow_public_bind
        self._tcp_bind: tuple[str, int] | None = (
            self._validate_tcp_bind(tcp_bind, allow_public_bind) if tcp_bind else None
        )
        self._ws_connections: set[ServerConnection] = set()
        self._ws_tasks: dict[ServerConnection, asyncio.Task[Any]] = {}
        # Strong references: a request outlives its socket's handler when the client just disconnects, and the loop holds tasks weakly.
        self._ws_requests: set[asyncio.Task[None]] = set()
        self._ws_identities: dict[ServerConnection, tuple[str, str]] = {}
        self._ws_policies: dict[ServerConnection, AuthPolicy] = {}
        self._ws_by_device: dict[tuple[str, str], set[ServerConnection]] = defaultdict(set)
        self._ws_revoking: dict[ServerConnection, tuple[float, int]] = {}
        self._ws_rpc_counts: dict[tuple[str, str], int] = {}
        self._ws_policy_replies: dict[ServerConnection, float] = {}
        self._ws_metrics = WebSocketMetrics()
        self._ws_preauth: dict[str, int] = defaultdict(int)
        self._rejections_logged: dict[tuple[str, str], float] = {}
        self._forbidden_logged: dict[tuple[str, str, str], float] = {}
        self._forbidden_windows: dict[str, list[Any]] = {}
        self._rejection_window: list[float] = [0.0, 0, 0.0]
        self._unlisted_proxies_logged: dict[str, float] = {}
        self._unlisted_proxy_logged_at = -_UNLISTED_PROXY_LOG_GAP_S
        self._ws_max_preauth = int(_env_number(
            "ALPI_HOST_WS_MAX_PREAUTH", WS_MAX_PREAUTH, minimum=1, maximum=10_000,
        ))
        self._ws_max_preauth_per_source = int(_env_number(
            "ALPI_HOST_WS_MAX_PREAUTH_PER_SOURCE", WS_MAX_PREAUTH_PER_SOURCE, minimum=1, maximum=10_000,
        ))
        self._ws_auth_timeout = float(_env_number(
            "ALPI_HOST_WS_AUTH_TIMEOUT", WS_AUTH_TIMEOUT_SECONDS,
            minimum=1.0, maximum=120.0,
        ))
        self._ws_auth_recheck = float(_env_number(
            "ALPI_HOST_WS_AUTH_RECHECK", WS_AUTH_RECHECK_SECONDS,
            minimum=0.1, maximum=60.0,
        ))
        self._ws_close_timeout = float(_env_number(
            "ALPI_HOST_WS_CLOSE_TIMEOUT", WS_CLOSE_TIMEOUT_SECONDS,
            minimum=0.1, maximum=10.0,
        ))
        self._ws_revocation_retry = float(_env_number(
            "ALPI_HOST_WS_REVOCATION_RETRY", WS_REVOCATION_RETRY_SECONDS,
            minimum=1.0, maximum=60.0,
        ))
        self._ws_max_connections = int(_env_number(
            "ALPI_HOST_WS_MAX_CONNECTIONS", WS_MAX_CONNECTIONS,
            minimum=1, maximum=10_000,
        ))
        self._ws_max_connections_per_device = int(_env_number(
            "ALPI_HOST_WS_MAX_CONNECTIONS_PER_DEVICE", WS_MAX_CONNECTIONS_PER_DEVICE,
            minimum=1, maximum=1_000,
        ))
        self._ws_probe_timeout = WS_PROBE_TIMEOUT_SECONDS
        self._ws_max_rpcs_per_device = int(_env_number(
            "ALPI_HOST_WS_MAX_RPCS_PER_DEVICE", WS_MAX_RPCS_PER_DEVICE,
            minimum=1, maximum=1_000,
        ))
        self._ws_auth_failure_limit = int(_env_number(
            "ALPI_HOST_WS_AUTH_FAILURES_PER_MINUTE", WS_AUTH_FAILURES_PER_MINUTE,
            minimum=1, maximum=10_000,
        ))
        self._ws_auth_failures = RateLimiter(default_per_minute=self._ws_auth_failure_limit)
        self._ws_device_failures = RateLimiter(default_per_minute=self._ws_auth_failure_limit)
        self._ws_trusted_proxies = _parse_networks(os.environ.get("ALPI_HOST_WS_TRUSTED_PROXIES", ""))

    @staticmethod
    def _validate_tcp_bind(
        bind: tuple[str, int], allow_public_bind: bool = False
    ) -> tuple[str, int]:
        host, port = bind
        if not (0 < port < 65536):
            raise ValueError(f"invalid host TCP port {port!r}")
        if not _is_safe_bind(host, allow_public_bind):
            raise ValueError(
                f"host TCP listener refuses to bind to {host!r}: a public IP "
                "exposes the host control plane. Set `host.allow_public_bind: "
                "true` to override (or use a private network / private "
                "hostname address)."
            )
        # Auto-detected binds are private addresses (and 0.0.0.0 in docker);
        # anything else here is the operator's explicit choice (public IP or
        # custom hostname) — flag it.
        if host != "0.0.0.0" and not _is_private_or_overlay(host):
            log.warning(
                "host TCP listener bound to %r — this is outside private "
                "network ranges; ensure device-pairing is your only access control.",
                host,
            )
        return host, port

    def socket_path(self) -> Path:
        return self.home / "host" / "host.sock"

    def register(self, method: str, handler: Handler) -> None:
        if not method.startswith("host."):
            raise ValueError("methods must use the 'host.' namespace")
        self.handlers[method] = handler

    def register_stream(self, method: str, handler: StreamHandler) -> None:
        if not method.startswith("host."):
            raise ValueError("methods must use the 'host.' namespace")
        self.stream_handlers[method] = handler

    async def _ensure_credentials_ready(self) -> bool:
        if self._credentials_ready is not True:
            self._credentials_ready = await asyncio.to_thread(_migrate_credential_store)
        return self._credentials_ready

    async def start(self) -> None:
        credentials_ready = await self._ensure_credentials_ready()
        sock = self.socket_path()
        sock.parent.mkdir(parents=True, exist_ok=True)
        if sock.exists():
            sock.unlink()
        self._server = await asyncio.start_unix_server(
            self._handle_unix, path=str(sock), limit=_max_message_bytes(),
        )
        sock.chmod(0o600)
        log.info("host server listening on %s", sock)
        if self._tcp_bind is not None and not credentials_ready:
            log.error("WebSocket listener not started: the credential store did not migrate")
        elif self._tcp_bind is not None:
            await self._start_ws(*self._tcp_bind)

    async def _start_ws(self, host: str, port: int) -> None:
        # permessage-deflate: 50–80% off JSON-RPC payloads on remote Tailscale; clients that don't negotiate fall back to raw.
        self._ws_server = await ws_serve(
            self._handle_websocket, host=host, port=port,
            compression="deflate", max_size=_max_message_bytes(),
            process_request=self._process_ws_handshake,
            create_connection=_Connection,
            close_timeout=self._ws_close_timeout,
            max_queue=WS_MAX_QUEUE,
        )
        self._ws_auth_watch_task = asyncio.create_task(
            self._watch_websocket_authorizations(),
        )
        log.info("host server listening on ws://%s:%d", host, port)

    async def enable_tcp(self, bind: tuple[str, int]) -> None:
        # Bind the TCP/WS listener after start(), so host.sock (Unix) comes up first — the bind address needs slow network detection.
        if self._ws_server is not None:
            return
        if not await self._ensure_credentials_ready():
            log.error("WebSocket listener not started: the credential store did not migrate")
            return
        host, port = self._validate_tcp_bind(bind, self._allow_public_bind)
        self._tcp_bind = (host, port)
        await self._start_ws(host, port)

    async def stop(self) -> None:
        if self._ws_auth_watch_task is not None:
            self._ws_auth_watch_task.cancel()
            try:
                await self._ws_auth_watch_task
            except asyncio.CancelledError:
                pass
            self._ws_auth_watch_task = None
        if self._ws_server is not None:
            self._ws_server.close(close_connections=False)
            connections = list(self._ws_connections)
            close_tasks = [
                asyncio.create_task(ws.close(code=1001, reason="Server shutting down"))
                for ws in connections
            ]
            if close_tasks:
                _done, pending_close = await asyncio.wait(
                    close_tasks, timeout=self._ws_close_timeout * 2,
                )
                for task in pending_close:
                    task.cancel()
            current = asyncio.current_task()
            tasks = [task for task in self._ws_tasks.values() if task is not current]
            for task in tasks:
                task.cancel("server-stop")
            if tasks:
                _done, pending_handlers = await asyncio.wait(
                    tasks, timeout=self._ws_close_timeout,
                )
            else:
                pending_handlers = set()
            for ws in connections:
                if not ws.transport.is_closing():
                    ws.transport.abort()
            if close_tasks:
                await asyncio.gather(*close_tasks, return_exceptions=True)
            for task in pending_handlers:
                task.cancel("server-stop")
            requests = list(self._ws_requests)
            for task in requests:
                task.cancel("server-stop")
            if requests:
                await asyncio.wait(requests, timeout=self._ws_close_timeout)
            await self._ws_server.wait_closed()
            self._ws_server = None
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
        sock = self.socket_path()
        if sock.exists():
            try:
                sock.unlink()
            except OSError:
                pass

    def _process_ws_handshake(self, connection: ServerConnection, request):
        try:
            upgrades = request.headers.get_all("Upgrade")
        except Exception:  # noqa: BLE001
            self._ws_metrics.protocol_failures += 1
            return connection.respond(HTTPStatus.BAD_REQUEST, "Invalid WebSocket handshake\n")
        if not any(str(value).lower() == "websocket" for value in upgrades):
            return None
        self._ws_metrics.handshakes += 1
        if len(self._ws_connections) >= self._ws_max_connections:
            self._ws_metrics.handshakes_rejected += 1
            return connection.respond(HTTPStatus.SERVICE_UNAVAILABLE, "WebSocket capacity reached\n")
        return None

    def websocket_status(self) -> dict[str, int | float]:
        metrics = self._ws_metrics
        return {
            "active_connections": len(self._ws_connections),
            "authenticated_connections": len(self._ws_identities),
            "active_devices": len(self._ws_by_device),
            "connection_limit": self._ws_max_connections,
            "preauth_limit": self._ws_max_preauth,
            "preauth_per_source_limit": self._ws_max_preauth_per_source,
            "preauth_rejected": metrics.preauth_rejected,
            "connections_per_device_limit": self._ws_max_connections_per_device,
            "rpcs_per_device_limit": self._ws_max_rpcs_per_device,
            "auth_failures_per_minute_limit": self._ws_auth_failure_limit,
            "trusted_proxy_count": len(self._ws_trusted_proxies),
            "auth_timeout_seconds": self._ws_auth_timeout,
            "auth_recheck_seconds": self._ws_auth_recheck,
            "close_timeout_seconds": self._ws_close_timeout,
            "revocation_retry_seconds": self._ws_revocation_retry,
            "peak_connections": metrics.peak_connections,
            "handshakes": metrics.handshakes,
            "handshakes_rejected": metrics.handshakes_rejected,
            "auth_failures": metrics.auth_failures,
            "auth_timeouts": metrics.auth_timeouts,
            "protocol_failures": metrics.protocol_failures,
            "device_connections_rejected": metrics.device_connections_rejected,
            "auth_rate_limited": metrics.auth_rate_limited,
            "device_rpcs_rejected": metrics.device_rpcs_rejected,
            "revoked_connections": metrics.revoked_connections,
            "stale_connections_evicted": metrics.stale_connections_evicted,
            "pairing_exchange_attempts": metrics.pairing_exchange_attempts,
            "unlisted_proxy_refusals": metrics.unlisted_proxy_refusals,
        }

    async def serve_forever(self) -> None:
        assert self._server is not None, "call start() first"
        tasks = [asyncio.create_task(self._server.serve_forever())]
        if self._ws_server is not None:
            tasks.append(asyncio.create_task(self._ws_server.serve_forever()))
        await asyncio.gather(*tasks)

    async def _handle_unix(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        async def send(payload: dict[str, Any]) -> None:
            data = (_frame_text(payload) + "\n").encode("utf-8")
            writer.write(data)
            await writer.drain()

        try:
            line = await reader.readline()
            if not line:
                return
            # Unix socket = local trust, no token required.
            await self._handle_request(line.decode("utf-8"), send)
        except (ConnectionResetError, BrokenPipeError):
            return
        except Exception:  # noqa: BLE001
            log.exception("host unix connection crashed")
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:  # noqa: BLE001
                pass

    async def _handle_websocket(self, ws: ServerConnection) -> None:
        async def send(payload: dict[str, Any]) -> None:
            await ws.send(_frame_text(payload))

        async def dispatch(line: str, body: dict[str, Any], meta: "AuthMeta") -> None:
            replying = str(body.get("method") or "") in _POLICY_MUTATING_METHODS
            if replying:
                self._ws_policy_replies[ws] = time.monotonic()
            try:
                await self._handle_request(line, send, require_token=True, authenticated=meta)
            finally:
                if replying:
                    self._ws_policy_replies.pop(ws, None)

        # A stream and a policy change keep the socket's order; any other request runs beside the ones after it.
        running: set[asyncio.Task[None]] = set()

        def settled(task: asyncio.Task[None]) -> None:
            running.discard(task)
            self._ws_requests.discard(task)

        async def beside(line: str, body: dict[str, Any], meta: "AuthMeta") -> None:
            try:
                await dispatch(line, body, meta)
            except websockets.ConnectionClosed:
                pass
            except Exception:  # noqa: BLE001
                log.exception("host websocket request crashed")
                try:
                    await send({"id": body.get("id"), "error": {"code": -32603, "message": "internal-error"}})
                except Exception:  # noqa: BLE001
                    pass

        async def serve(line: str, body: dict[str, Any], meta: "AuthMeta") -> None:
            method = str(body.get("method") or "")
            if method in self.stream_handlers or method in _POLICY_MUTATING_METHODS or len(running) >= self._ws_max_rpcs_per_device:
                await dispatch(line, body, meta)
                return
            task = asyncio.create_task(beside(line, body, meta))
            running.add(task)
            self._ws_requests.add(task)
            task.add_done_callback(settled)

        if len(self._ws_connections) >= self._ws_max_connections:
            self._ws_metrics.handshakes_rejected += 1
            source = _ws_source(ws, self._ws_trusted_proxies)
            self._log_rejection("daemon at its connection limit", source, _ws_origin(ws, source, self._ws_trusted_proxies))
            await ws.close(code=1013, reason="WebSocket capacity reached")
            return
        source = _ws_source(ws, self._ws_trusted_proxies)
        origin = _ws_origin(ws, source, self._ws_trusted_proxies)
        if self._ws_auth_failures.exceeded(source):
            self._ws_metrics.auth_rate_limited += 1
            self._log_rejection("source rate-limited after authentication failures", source, origin)
            self._note_unlisted_proxy(ws, source)
            await ws.close(code=1013, reason=WS_CLOSE_REASON_RATE_LIMITED)
            return
        source_full = self._ws_preauth[source] >= self._ws_max_preauth_per_source
        if source_full or sum(self._ws_preauth.values()) >= self._ws_max_preauth:
            self._ws_metrics.preauth_rejected += 1
            self._log_rejection(
                "too many unauthenticated sockets from this source" if source_full
                else "daemon-wide unauthenticated socket limit reached",
                source, origin,
            )
            if source_full:
                self._note_unlisted_proxy(ws, source)
            if not self._ws_preauth[source]:
                self._ws_preauth.pop(source, None)
            await ws.close(code=1013, reason="WebSocket capacity reached")
            return
        self._ws_connections.add(ws)
        task = asyncio.current_task()
        if task is not None:
            self._ws_tasks[ws] = task
        self._ws_metrics.peak_connections = max(
            self._ws_metrics.peak_connections,
            len(self._ws_connections),
        )
        preauth = True
        self._ws_preauth[source] += 1
        try:
            try:
                message = await asyncio.wait_for(ws.recv(), timeout=self._ws_auth_timeout)
            except asyncio.TimeoutError:
                self._ws_metrics.auth_timeouts += 1
                self._ws_auth_failures.admit(source, None)
                self._log_rejection("no request before the authentication timeout", source, origin)
                await ws.close(code=1008, reason="Authentication timeout")
                return
            preauth = self._release_preauth(source, preauth)
            pairing_request = _preauth_pairing_request(message)
            if pairing_request is not None:
                self._ws_metrics.pairing_exchange_attempts += 1
                outcome: list[dict[str, Any]] = []

                async def observed_send(payload: dict[str, Any]) -> None:
                    outcome.append(payload)
                    await send(payload)

                await self._handle_request(pairing_request, observed_send, bootstrap=True)
                if any((payload.get("error") or {}).get("code") == _PAIRING_REJECTED for payload in outcome):
                    self._ws_auth_failures.admit(source, None)
                    self._log_rejection("pairing code refused", source, origin)
                await ws.close(code=1000, reason="Pairing exchange complete")
                return
            authenticated = await self._authenticate_websocket_message(message, send, source=source, origin=origin, log_key=source)
            if authenticated is _DEVICE_THROTTLED:
                self._ws_metrics.auth_rate_limited += 1
                self._log_rejection("device rate-limited after authentication failures", source, origin)
                await ws.close(code=1013, reason=WS_CLOSE_REASON_RATE_LIMITED)
                return
            if authenticated is None:
                await ws.close(code=1008, reason="Authentication failed")
                return
            line, body, meta = authenticated
            if not await self._admit_websocket(ws, meta):
                self._ws_metrics.device_connections_rejected += 1
                await send({
                    "id": body.get("id"),
                    "error": {
                        "code": -32029,
                        "message": "too-many-connections",
                        "data": {"detail": "device WebSocket limit reached"},
                    },
                })
                await ws.close(code=1013, reason="Device connection limit reached")
                return
            await serve(line, body, meta)
            async for message in ws:
                authenticated = await self._authenticate_websocket_message(message, send, origin=origin, log_key=source)
                if authenticated is None:
                    await ws.close(code=1008, reason="Authentication failed")
                    return
                line, body, meta = authenticated
                if (meta.connection_id, meta.device_id) != self._ws_identities.get(ws):
                    self._ws_metrics.auth_failures += 1
                    await send({
                        "id": body.get("id"),
                        "error": {
                            "code": -32000,
                            "message": "auth-failed",
                            "data": {"reason": "socket-identity-changed"},
                        },
                    })
                    await ws.close(code=1008, reason="Socket identity changed")
                    return
                await serve(line, body, meta)
        except asyncio.CancelledError:
            for task in list(running):
                task.cancel()
            raise
        except websockets.ConnectionClosed as closed:
            if preauth and not _clean_close(closed):
                self._ws_auth_failures.admit(source, None)
                self._log_rejection("dropped before authenticating", source, origin)
            return
        except Exception:  # noqa: BLE001
            log.exception("host websocket connection crashed")
        finally:
            # The close reaches this handler before its cancellation, so revocation is detected here; a client that just went away keeps its requests, which finish and are audited.
            if ws in self._ws_revoking:
                for task in list(running):
                    task.cancel()
            self._release_preauth(source, preauth)
            self._unregister_websocket(ws)

    def _log_forbidden(self, ctx: Any, method: Any, message: str, *args: Any) -> None:
        now = time.monotonic()
        for connection, window in list(self._forbidden_windows.items()):
            if now - window[0] < _REJECTION_LOG_EVERY_S:
                continue
            if window[2]:
                log.warning(
                    "host forbidden: %d more refusals were not logged in the minute from %s (%s)",
                    window[2], time.strftime("%H:%M:%S", time.gmtime(window[3])), window[4],
                )
            del self._forbidden_windows[connection]
        connection = str(ctx.connection_id or "")
        window = self._forbidden_windows.setdefault(connection, [now, 0, 0, time.time(), _actor(ctx)])
        # The method is client text: only a registered one may open its own bucket, or a flood of invented names would.
        key = (connection, method if method in self.handlers else "?", message)
        if len(self._forbidden_logged) >= _REJECTION_LOG_KEYS:
            for stale in [k for k, at in self._forbidden_logged.items() if now - at >= _REJECTION_LOG_EVERY_S]:
                del self._forbidden_logged[stale]
        if (
            now - self._forbidden_logged.get(key, -_REJECTION_LOG_EVERY_S) < _REJECTION_LOG_EVERY_S
            or window[1] >= _FORBIDDEN_LOG_PER_CONNECTION
            or len(self._forbidden_logged) >= _REJECTION_LOG_KEYS
        ):
            window[2] += 1
            return
        self._forbidden_logged[key] = now
        window[1] += 1
        log.warning("host forbidden: " + message + " (%s)", *args, _actor(ctx))

    def _log_rejection(self, kind: str, source: str, origin: str, detail: str = "") -> None:
        now = time.monotonic()
        key = (kind, source)
        # Keyed on the real source, never on a client header, and capped overall: a flood must not rotate service.log.
        if now - self._rejections_logged.get(key, -_REJECTION_LOG_EVERY_S) < _REJECTION_LOG_EVERY_S:
            return
        if now - self._rejection_window[0] >= _REJECTION_LOG_EVERY_S:
            if self._rejection_window[1] > _REJECTION_LOG_PER_MINUTE:
                log.warning(
                    "host websocket refused: %d more refusals were not logged in the minute from %s",
                    self._rejection_window[1] - _REJECTION_LOG_PER_MINUTE,
                    time.strftime("%H:%M:%S", time.gmtime(self._rejection_window[2])),
                )
            self._rejection_window = [now, 0, time.time()]
        self._rejection_window[1] += 1
        if self._rejection_window[1] > _REJECTION_LOG_PER_MINUTE:
            return
        if len(self._rejections_logged) >= _REJECTION_LOG_KEYS:
            self._rejections_logged.clear()
        self._rejections_logged[key] = now
        suffix = f" [{_loggable(detail)}]" if detail else ""
        log.warning("host websocket refused: %s%s (from=%s)", kind, suffix, origin)

    def _note_unlisted_proxy(self, ws: ServerConnection, source: str) -> None:
        if not _unlisted_proxy(ws, self._ws_trusted_proxies):
            return
        self._ws_metrics.unlisted_proxy_refusals += 1
        now = time.monotonic()
        if now - self._unlisted_proxy_logged_at < _UNLISTED_PROXY_LOG_GAP_S:
            return
        if now - self._unlisted_proxies_logged.get(source, -_UNLISTED_PROXY_LOG_EVERY_S) < _UNLISTED_PROXY_LOG_EVERY_S:
            return
        if len(self._unlisted_proxies_logged) >= _UNLISTED_PROXY_LOG_KEYS:
            self._unlisted_proxies_logged.clear()
        self._unlisted_proxies_logged[source] = now
        self._unlisted_proxy_logged_at = now
        log.warning(
            "host websocket: %s sends X-Forwarded-For but ALPI_HOST_WS_TRUSTED_PROXIES does not list it; "
            "if it is your reverse proxy, its clients share one limit and one client's failures refuse the "
            "others, so list its address there (any client can send that header: list only your own proxy)",
            source,
        )

    def _release_preauth(self, source: str, held: bool) -> bool:
        if held:
            remaining = self._ws_preauth.get(source, 0) - 1
            if remaining > 0:
                self._ws_preauth[source] = remaining
            else:
                self._ws_preauth.pop(source, None)
        return False

    async def _authenticate_websocket_message(
        self, message: str | bytes, send: SendCoro, *, source: str | None = None, origin: str = "",
        log_key: str = "",
    ) -> tuple[str, dict[str, Any], "AuthMeta"] | None | object:
        body: Any = None
        meta: AuthMeta | None = None
        raw_token = ""
        try:
            line = message if isinstance(message, str) else message.decode("utf-8")
            if source is not None and len(line) > _PREAUTH_PARSE_CHARS:
                token = _raw_auth_token(line)
                if token is None:
                    self._ws_metrics.auth_failures += 1
                    self._ws_auth_failures.admit(source, None)
                    self._log_rejection("large first frame without one usable token", log_key, origin)
                    await send({"id": None, "error": {"code": -32000, "message": "auth-failed"}})
                    return None
                raw_token = token
                meta = await workers.run("auth", _check_token_meta, {"params": {"auth_token": token}}, True)
                if not meta.valid:
                    body = {"id": None}
            if body is None:
                body = json.loads(line)
        except (UnicodeDecodeError, ValueError, RecursionError):
            self._ws_metrics.protocol_failures += 1
            if source is not None:
                self._ws_auth_failures.admit(source, None)
                self._log_rejection("unreadable first frame", log_key, origin)
            await send({
                "id": None,
                "error": {"code": -32700, "message": "parse-error"},
            })
            return None
        if not isinstance(body, dict):
            self._ws_metrics.protocol_failures += 1
            if source is not None:
                self._ws_auth_failures.admit(source, None)
                self._log_rejection("first frame is not a request", log_key, origin)
            await send({
                "id": None,
                "error": {"code": -32600, "message": "invalid-request"},
            })
            return None
        if meta is None or meta.valid:
            meta = await workers.run("auth", _check_token_meta, body, True)
        if not meta.valid:
            params = body.get("params") if isinstance(body.get("params"), dict) else {}
            kind = (
                "no token sent" if not (params.get("auth_token") or raw_token)
                else "connection disabled" if meta.reason == "connection-disabled"
                else "connection expired" if meta.reason == "connection-expired"
                else "invalid token"
            )
            self._log_rejection(kind, log_key, origin, str(body.get("method") or "?"))
            device_key = f"{meta.connection_id}|{meta.device_id}" if meta.device_id else None
            if source is not None and device_key is not None:
                if self._ws_device_failures.exceeded(device_key):
                    return _DEVICE_THROTTLED
                self._ws_device_failures.admit(device_key, None)
            elif source is not None:
                self._ws_auth_failures.admit(source, None)
            self._ws_metrics.auth_failures += 1
            if device_key is not None:
                from alpi.host import admin_audit
                from alpi.host.connection_context import ConnectionContext
                await workers.run(
                    "auth", admin_audit.record_auth_failed,
                    self.home,
                    str(body.get("method") or ""),
                    ConnectionContext(
                        connection_id=meta.connection_id, device_id=meta.device_id,
                        source="remote", role=meta.role or "",
                    ),
                )
            error: dict[str, Any] = {"code": -32000, "message": "auth-failed"}
            if meta.reason:
                error["data"] = _auth_failure_data(meta.reason)
            await send({"id": body.get("id"), "error": error})
            return None
        return line, body, meta

    def _register_websocket_identity(self, ws: ServerConnection, meta: "AuthMeta") -> bool:
        key = (meta.connection_id, meta.device_id)
        sockets = self._ws_by_device[key]
        if len(sockets) >= self._ws_max_connections_per_device:
            if not sockets:
                self._ws_by_device.pop(key, None)
            return False
        sockets.add(ws)
        self._ws_identities[ws] = key
        self._ws_policies[ws] = _auth_policy(meta.role, meta.scope, meta.session_scope)
        return True

    def _awaiting_policy_reply(self, ws: ServerConnection) -> bool:
        started = self._ws_policy_replies.get(ws)
        return started is not None and time.monotonic() - started < WS_POLICY_REPLY_GRACE_SECONDS

    async def _admit_websocket(self, ws: ServerConnection, meta: "AuthMeta") -> bool:
        if self._register_websocket_identity(ws, meta):
            return True
        sockets = list(self._ws_by_device.get((meta.connection_id, meta.device_id), ()))
        self._evict_sockets(await self._unresponsive_sockets(sockets))
        return self._register_websocket_identity(ws, meta)

    async def _unresponsive_sockets(
        self, sockets: list[ServerConnection],
    ) -> list[ServerConnection]:
        async def ping_and_wait(ws: ServerConnection) -> None:
            await (await ws.ping())

        async def answers(ws: ServerConnection) -> bool:
            try:
                await asyncio.wait_for(ping_and_wait(ws), timeout=self._ws_probe_timeout)
            except Exception:  # noqa: BLE001
                return False
            return True

        verdicts = await asyncio.gather(*(answers(ws) for ws in sockets))
        return [ws for ws, alive in zip(sockets, verdicts) if not alive]

    def _evict_sockets(self, sockets: list[ServerConnection]) -> None:
        caller = asyncio.current_task()
        for ws in sockets:
            if ws not in self._ws_identities:
                continue
            self._ws_metrics.stale_connections_evicted += 1
            task = self._ws_tasks.get(ws)
            self._unregister_websocket(ws)
            ws.transport.abort()
            if task is not None and task is not caller:
                task.cancel()

    def _unregister_websocket(self, ws: ServerConnection) -> None:
        self._ws_connections.discard(ws)
        self._ws_revoking.pop(ws, None)
        self._ws_tasks.pop(ws, None)
        self._ws_policies.pop(ws, None)
        self._ws_policy_replies.pop(ws, None)
        key = self._ws_identities.pop(ws, None)
        if key is None:
            return
        sockets = self._ws_by_device.get(key)
        if sockets is not None:
            sockets.discard(ws)
            if not sockets:
                self._ws_by_device.pop(key, None)

    def _begin_device_rpc(self, meta: "AuthMeta") -> bool:
        key = (meta.connection_id, meta.device_id)
        active = self._ws_rpc_counts.get(key, 0)
        if active >= self._ws_max_rpcs_per_device:
            self._ws_metrics.device_rpcs_rejected += 1
            return False
        self._ws_rpc_counts[key] = active + 1
        return True

    def _end_device_rpc(self, meta: "AuthMeta") -> None:
        key = (meta.connection_id, meta.device_id)
        active = self._ws_rpc_counts.get(key, 0)
        if active <= 1:
            self._ws_rpc_counts.pop(key, None)
        else:
            self._ws_rpc_counts[key] = active - 1

    async def close_device_websockets(
        self, connection_id: str, device_id: str, *,
        exclude_task: asyncio.Task[Any] | None = None,
    ) -> int:
        return await self._close_sockets(
            list(self._ws_by_device.get((connection_id, device_id), ())),
            "Device authorization revoked",
            exclude_task,
        )

    async def _close_sockets(
        self, sockets: list[ServerConnection], reason: str,
        exclude_task: asyncio.Task[Any] | None = None,
    ) -> int:
        if not sockets:
            return 0
        now = time.monotonic()
        cancel: list[ServerConnection] = []
        for ws in sockets:
            state = self._ws_revoking.get(ws)
            if state is None:
                state = (now, 0)
                self._ws_metrics.revoked_connections += 1
            first_seen, attempts = state
            if attempts == 0 or now >= first_seen + attempts * self._ws_revocation_retry:
                cancel.append(ws)
                attempts += 1
            self._ws_revoking[ws] = (first_seen, attempts)
        await asyncio.gather(*(
            ws.close(code=1008, reason=reason)
            for ws in sockets
        ), return_exceptions=True)
        caller = exclude_task or asyncio.current_task()
        for ws in cancel:
            task = self._ws_tasks.get(ws)
            if task is not None and task is not caller:
                task.cancel()
        return len(sockets)

    async def close_connection_websockets(self, connection_id: str) -> int:
        identities = [key for key in self._ws_by_device if key[0] == connection_id]
        if not identities:
            return 0
        caller = asyncio.current_task()
        closed = await asyncio.gather(*(
            self.close_device_websockets(*key, exclude_task=caller)
            for key in identities
        ))
        return sum(closed)

    async def _watch_websocket_authorizations(self) -> None:
        while True:
            await asyncio.sleep(self._ws_auth_recheck)
            if not self._ws_identities:
                continue
            checked = set(self._ws_identities)
            try:
                active = await workers.run("auth", _authorization_policies)
            except Exception:  # noqa: BLE001
                log.exception("cannot verify active WebSocket authorizations")
                active = {}
            stale = [key for key in self._ws_by_device if key not in active]
            changed = []
            for ws in checked:
                key = self._ws_identities.get(ws)
                current = active.get(key)
                if (
                    current is not None
                    and self._ws_policies.get(ws) != current
                    and not self._awaiting_policy_reply(ws)
                ):
                    changed.append(ws)
            caller = asyncio.current_task()
            if stale:
                await asyncio.gather(*(
                    self.close_device_websockets(*key, exclude_task=caller)
                    for key in stale
                ))
            if changed:
                await self._close_sockets(changed, "Authorization changed", caller)

    async def _handle_request(
        self, line: str, send: SendCoro, require_token: bool = False,
        authenticated: "AuthMeta | None" = None,
        bootstrap: bool = False,
    ) -> None:
        try:
            body = json.loads(line)
        except (ValueError, RecursionError):
            log.debug("malformed JSON on host transport; dropping")
            return
        if require_token:
            send = _without_internal_detail(send)
        # Unix socket is the source of trust; treat as admin-equivalent.
        role = "admin"
        profile_scope: list[str] = []
        from alpi.host.connection_context import ConnectionContext, use as use_connection
        request_context = ConnectionContext(
            connection_id="bootstrap" if bootstrap else "host",
            source="bootstrap" if bootstrap else "local",
            role="member" if bootstrap else "admin",
        )
        method = str(body.get("method") or "")
        audit_params = body.get("params") if isinstance(body.get("params"), dict) else {}
        remote_meta: AuthMeta | None = None
        if require_token:
            meta = authenticated or await workers.run("auth", _check_token_meta, body)
            valid, role, profile_scope = meta
            if not valid:
                from alpi.host import admin_audit
                denied_context = ConnectionContext(
                    connection_id=meta.connection_id or "unauthenticated",
                    device_id=meta.device_id or None,
                    source="remote",
                    role=meta.role or "",
                )
                await workers.run(
                    "auth", admin_audit.record_auth_failed,
                    self.home,
                    method,
                    denied_context,
                )
                error: dict[str, Any] = {"code": -32000, "message": "auth-failed"}
                if meta.reason:
                    error["data"] = _auth_failure_data(meta.reason)
                await send({
                    "id": body.get("id"),
                    "error": error,
                })
                return
            if isinstance(meta, AuthMeta):
                request_context = ConnectionContext(
                    connection_id=meta.connection_id,
                    device_id=meta.device_id,
                    source="remote",
                    role=meta.role or "member",
                    session_scope=meta.session_scope,
                    provisioner=meta.provisioner,
                    profile_scope=tuple(meta.scope),
                    variables=meta.variables,
                )
                remote_meta = meta
        if bootstrap and method != "host.connections.exchange_pairing":
            await send({
                "id": body.get("id"),
                "error": {"code": -32001, "message": "forbidden"},
            })
            return
        if require_token and method == "host.connections.exchange_pairing":
            from alpi.host import admin_audit
            await asyncio.to_thread(
                admin_audit.record_denied,
                self.home,
                method,
                audit_params,
                request_context,
            )
            await send({
                "id": body.get("id"),
                "error": {
                    "code": -32001,
                    "message": "forbidden",
                    "data": {"detail": "pairing exchange is pre-authentication only"},
                },
            })
            return
        if require_token and method in _LOCAL_ONLY_METHODS:
            self._log_forbidden(request_context, method, "%s blocked over remote transport", _loggable(method))
            from alpi.host import admin_audit
            await asyncio.to_thread(
                admin_audit.record_denied,
                self.home,
                method,
                audit_params,
                request_context,
            )
            await send({
                "id": body.get("id"),
                "error": {
                    "code": -32001,
                    "message": "forbidden",
                    "data": {"detail": "method is local-only"},
                },
            })
            return
        if require_token and method in ("host.config.set_field", "host.config.unset_field"):
            params = body.get("params") if isinstance(body.get("params"), dict) else {}
            if _touches_local_only_config(str(params.get("key") or "")):
                self._log_forbidden(request_context, method, "config key %s is local-only", _loggable(params.get("key")))
                from alpi.host import admin_audit
                await asyncio.to_thread(
                    admin_audit.record_denied,
                    self.home,
                    method,
                    audit_params,
                    request_context,
                )
                await send({
                    "id": body.get("id"),
                    "error": {
                        "code": -32001,
                        "message": "forbidden",
                        "data": {"detail": "config key is local-only"},
                    },
                })
                return
        if (
            require_token and method in _ADMIN_METHODS and role != "admin"
            and not _self_service_allowed(method, remote_meta, audit_params)
        ):
            self._log_forbidden(request_context, method, "%s blocked for role=%s", _loggable(method), _loggable(role))
            from alpi.host import admin_audit
            await asyncio.to_thread(
                admin_audit.record_denied,
                self.home,
                method,
                audit_params,
                request_context,
            )
            await send({
                "id": body.get("id"),
                "error": {
                    "code": -32001,
                    "message": "forbidden",
                    "data": {"detail": "admin role required"},
                },
            })
            return
        # Empty profile_scope = unrestricted; admin role bypasses by design. For scoped members, REQUIRE params.profile explicit + in scope on every profile-aware method (default would otherwise let a missing/empty profile fall through to the daemon's "default" profile).
        if (
            require_token
            and role != "admin"
            and profile_scope
            and method not in _SCOPE_FREE_METHODS
        ):
            params = body.get("params") if isinstance(body.get("params"), dict) else {}
            target = params.get("profile")
            if (not isinstance(target, str) or not target) and method == "host.clarification.respond":
                from alpi.host import clarification
                target = clarification.pending_profile(params.get("request_id"))
            if not isinstance(target, str) or not target:
                self._log_forbidden(
                    request_context, method, "%s requires explicit profile for scoped token", _loggable(method),
                )
                await send({
                    "id": body.get("id"),
                    "error": {
                        "code": -32001,
                        "message": "forbidden",
                        "data": {"detail": "method requires an explicit profile for scoped device"},
                    },
                })
                return
            if target not in profile_scope:
                self._log_forbidden(
                    request_context, method, "%s blocked for token, profile=%s not in scope=%s",
                    _loggable(method), _loggable(target), _loggable_list(profile_scope),
                )
                await send({
                    "id": body.get("id"),
                    "error": {
                        "code": -32001,
                        "message": "forbidden",
                        "data": {"detail": "profile not in device scope"},
                    },
                })
                return
        # Normalise `params` to dict up front — handlers assume `(params or {}).get(...)` shape; an array/string body otherwise surfaces as a confusing internal-error.
        raw_params = body.get("params")
        if raw_params is not None and not isinstance(raw_params, dict):
            await send({
                "id": body.get("id"),
                "error": {
                    "code": -32602,
                    "message": "invalid-params",
                    "data": {"detail": "params must be an object"},
                },
            })
            return
        scoped = require_token and role != "admin" and bool(profile_scope)
        member = require_token and role != "admin"
        if require_token:
            async def send_filtered(payload: dict[str, Any]) -> None:
                out = payload
                if scoped:
                    out = _filter_payload_by_scope(method, out, profile_scope)
                    if out is None:
                        return
                if member:
                    out = _redact_payload_by_role(method, out)
                    if out is None:
                        return
                out = _filter_session_events(method, out, request_context)
                if out is None:
                    return
                await send(out)
            delivery = send_filtered
        else:
            delivery = send
        with use_connection(request_context):
            if remote_meta is not None and not self._begin_device_rpc(remote_meta):
                await delivery({
                    "id": body.get("id"),
                    "error": {
                        "code": -32029,
                        "message": "too-many-requests",
                        "data": {"detail": "device RPC concurrency limit reached"},
                    },
                })
                return
            try:
                if method in self.stream_handlers:
                    await self._dispatch_stream(body, delivery)
                    return
                response = await self._dispatch(body, expose_internal_errors=not (bootstrap or require_token))
                from alpi.host import admin_audit
                if admin_audit.is_audited(method):
                    await asyncio.to_thread(
                        admin_audit.record_request,
                        self.home,
                        method,
                        raw_params or {},
                        response,
                    )
                if response is not None:
                    await delivery(response)
            finally:
                if remote_meta is not None:
                    self._end_device_rpc(remote_meta)

    async def _dispatch(
        self, body: dict[str, Any], *, expose_internal_errors: bool = True,
    ) -> dict[str, Any] | None:
        request_id = body.get("id")
        method = str(body.get("method") or "")
        params = body.get("params") or {}
        handler = self.handlers.get(method)
        if handler is None:
            return {
                "id": request_id,
                "error": {"code": -32601, "message": "method-not-found"},
            }
        try:
            out = handler(params, self)
            if asyncio.iscoroutine(out):
                out = await out
        except HandlerError as e:
            return {
                "id": request_id,
                "error": {"code": e.code, "message": e.message, "data": e.data},
            }
        except Exception as e:  # noqa: BLE001
            log.exception("handler %s crashed", method)
            error: dict[str, Any] = {
                "code": -32603,
                "message": "internal-error",
            }
            if expose_internal_errors:
                error["data"] = {"detail": str(e)}
            return {
                "id": request_id,
                "error": error,
            }
        return {"id": request_id, "result": out or {}}

    async def _dispatch_stream(
        self, body: dict[str, Any], send: SendCoro,
    ) -> None:
        request_id = body.get("id")
        method = str(body.get("method") or "")
        params = body.get("params") or {}
        handler = self.stream_handlers[method]

        async def send_frame(frame: dict[str, Any]) -> None:
            await send({"id": request_id, **frame})

        try:
            await handler(params, self, send_frame)
        except HandlerError as e:
            await send_frame({
                "error": {"code": e.code, "message": e.message, "data": e.data},
            })
        except (websockets.ConnectionClosed, ConnectionResetError, BrokenPipeError):
            return
        except Exception as e:  # noqa: BLE001
            log.exception("stream handler %s crashed", method)
            await send_frame({
                "error": {
                    "code": -32603,
                    "message": "internal-error",
                    "data": {"detail": str(e)},
                },
            })


_PRIVATE_RANGES = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
)


def _is_private_or_overlay(addr: str) -> bool:
    if is_tailscale_ip(addr):
        return True
    try:
        ip = ipaddress.ip_address(addr)
    except ValueError:
        return False
    return any(ip in net for net in _PRIVATE_RANGES)


_PAIRING_REJECTED = -32011
_Networks = tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]


def _parse_networks(raw: str) -> _Networks:
    out: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
    for item in str(raw or "").split(","):
        item = item.strip()
        if not item:
            continue
        try:
            out.append(ipaddress.ip_network(item, strict=False))
        except ValueError:
            log.warning("ignoring invalid ALPI_HOST_WS_TRUSTED_PROXIES entry: %r", item)
    return tuple(out)


def _in_networks(addr: str, networks: _Networks) -> bool:
    try:
        ip = ipaddress.ip_address(addr)
    except ValueError:
        return False
    return any(ip in net for net in networks)


def _source_bucket(address: str) -> str:
    # One IPv6 subscriber holds a whole /64; keying by full address would give each rotation a fresh budget.
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    if ip.version == 4:
        return str(ip)
    if ip.ipv4_mapped is not None:
        return str(ip.ipv4_mapped)
    if not ip.is_global:
        return str(ip)
    return str(ipaddress.ip_network(f"{ip}/64", strict=False))


def _ws_source_key(peer_host: str | None, forwarded_for: str | None, trusted: _Networks = ()) -> str:
    peer = str(peer_host or "").strip() or "unknown"
    if not forwarded_for or not _in_networks(peer, trusted):
        return _source_bucket(peer)
    # Walk right to left past the proxies we trust; the first other hop is the client. Any unparsable hop means the header is not ours to trust.
    for hop in reversed([hop.strip() for hop in forwarded_for.split(",")]):
        try:
            ip = ipaddress.ip_address(hop)
        except ValueError:
            return _source_bucket(peer)
        if not _in_networks(str(ip), trusted):
            return _source_bucket(str(ip)) if "%" not in hop else _source_bucket(peer)
    return _source_bucket(peer)


def _unlisted_proxy(ws: ServerConnection, trusted: _Networks = ()) -> bool:
    remote = getattr(ws, "remote_address", None)
    try:
        ip = ipaddress.ip_address(remote[0] if isinstance(remote, tuple) and remote else "")
    except ValueError:
        return False
    ip = getattr(ip, "ipv4_mapped", None) or ip
    # A public peer that sends the header is a client relabelling itself, not a proxy in front of the daemon.
    if ip.is_global or _in_networks(str(ip), trusted):
        return False
    headers = getattr(getattr(ws, "request", None), "headers", None)
    try:
        return bool(headers is not None and str(headers.get("X-Forwarded-For") or "").strip())
    except Exception:  # noqa: BLE001
        return False


_UNLISTED_PROXY_LOG_EVERY_S = 3600.0
_UNLISTED_PROXY_LOG_GAP_S = 60.0
_UNLISTED_PROXY_LOG_KEYS = 64
_REJECTION_LOG_EVERY_S = 60.0
_REJECTION_LOG_PER_MINUTE = 120
_REJECTION_LOG_KEYS = 4096
_FORBIDDEN_LOG_PER_CONNECTION = 20
_LOGGABLE = re.compile(r"[A-Za-z0-9._-]{1,64}")


def _ws_origin(ws: ServerConnection, source: str, trusted: _Networks = ()) -> str:
    # For the log only: an untrusted X-Forwarded-For is shown, never used to key limits.
    if trusted:
        return source
    headers = getattr(getattr(ws, "request", None), "headers", None)
    try:
        forwarded = headers.get("X-Forwarded-For") if headers is not None else None
    except Exception:  # noqa: BLE001
        forwarded = None
    if not forwarded:
        return source
    hops = []
    for hop in str(forwarded)[:200].split(","):
        hop = hop.strip()
        # An IPv6 scope id is free text that ip_address() keeps verbatim.
        if "%" in hop or not hop.isascii():
            return source
        try:
            hops.append(str(ipaddress.ip_address(hop)))
        except ValueError:
            return source
    return f"{source} forwarded-for={','.join(hops[:4])}" if hops else source


def _ws_source(ws: ServerConnection, trusted: _Networks = ()) -> str:
    remote = getattr(ws, "remote_address", None)
    peer = remote[0] if isinstance(remote, tuple) and remote else None
    headers = getattr(getattr(ws, "request", None), "headers", None)
    forwarded_for = None
    if headers is not None and trusted:
        try:
            forwarded_for = headers.get("X-Forwarded-For")
        except Exception:  # noqa: BLE001
            forwarded_for = None
    return _ws_source_key(peer, forwarded_for, trusted)


def _is_safe_bind(addr: str, allow_public: bool = False) -> bool:
    # Inputs come from resolve_bind_host: 0.0.0.0, a local IP, or a hostname —
    # public IPs are already gated there. This is defence-in-depth.
    if not str(addr).strip():
        return False
    if addr == "0.0.0.0":  # all interfaces; resolve_bind_host's safe default
        return True
    if is_tailscale_ip(addr):
        return True
    try:
        ip = ipaddress.ip_address(addr)
    except ValueError:
        return True  # hostname — resolved at bind time, a bad one fails there
    if ip.is_loopback:
        return False
    if any(ip in net for net in _PRIVATE_RANGES):
        return True
    return allow_public  # a public IP only with the explicit opt-in


def _redact_payload_by_role(method: str, payload: dict[str, Any]) -> dict[str, Any] | None:
    # Strip Settings-only fields from rich profile.detail blob; admin role bypasses this wrapper entirely so the redaction only kicks in for member tokens.
    if not isinstance(payload, dict):
        return payload
    # Live event frame: {event, data, at, seq}. Drop entirely when its kind exposes an admin-only surface.
    if "data" in payload and _is_member_blocked_event(payload.get("event")):
        return None
    result = payload.get("result")
    if not isinstance(result, dict):
        return payload
    if method == "host.profile.detail":
        redacted = {k: v for k, v in result.items() if k in _MEMBER_DETAIL_KEEP}
        return {**payload, "result": redacted}
    if method == "host.settings.profile_snapshot":
        redacted = {k: v for k, v in result.items() if k not in _SNAPSHOT_ADMIN_SECTIONS}
        detail = redacted.get("detail")
        if isinstance(detail, dict):
            redacted["detail"] = {k: v for k, v in detail.items() if k in _MEMBER_DETAIL_KEEP}
        return {**payload, "result": redacted}
    if method == "host.tools.list":
        kept = {k: v for k, v in result.items() if k != "mcp_servers"}
        if isinstance(kept.get("tools"), list):
            kept["tools"] = [{**row, "unavailable_reason": "", "denied_by": [], "denied_actions": [], "switchable": False} if isinstance(row, dict) else row for row in kept["tools"]]
        return {**payload, "result": kept}
    if method == "host.events.history":
        events = result.get("events")
        if isinstance(events, list):
            result["events"] = [
                ev for ev in events
                if not (isinstance(ev, dict) and _is_member_blocked_event(ev.get("event")))
            ]
    return payload


def _session_event_visible(data: Any, ctx: Any, strict: bool = False) -> bool:
    if isinstance(data, dict) and data.get("parked") is True:
        return ctx.role == "admin"
    if not isinstance(data, dict) or not data.get("connection_id"):
        return not strict
    if data["connection_id"] != ctx.connection_id:
        return False
    if ctx.role == "admin" or ctx.session_scope != "device" or not data.get("device_id"):
        return True
    return data["device_id"] == ctx.device_id


_PROMPT_EVENTS = frozenset({
    "clarification.request", "clarification.resolved",
    "approval.request", "approval.resolved",
})

_OWNERLESS_HIDDEN_EVENTS = frozenset({"chat.turn_done", "file_mutations"}) | _PROMPT_EVENTS

_OWNED_EVENTS = frozenset({
    "session_changed", "chat.turn_done", "file_mutations",
    "clarification.request", "clarification.resolved",
    "approval.request", "approval.resolved",
})


def _filter_session_events(method: str, payload: dict[str, Any], ctx: Any) -> dict[str, Any] | None:
    if not isinstance(payload, dict):
        return payload
    owned_events = _PROMPT_EVENTS if ctx.role == "admin" else _OWNED_EVENTS
    if "data" in payload and payload.get("event") in owned_events:
        strict = payload.get("event") in _OWNERLESS_HIDDEN_EVENTS
        return payload if _session_event_visible(payload.get("data"), ctx, strict) else None
    if method == "host.events.history":
        result = payload.get("result")
        events = result.get("events") if isinstance(result, dict) else None
        if isinstance(events, list):
            result["events"] = [
                ev for ev in events
                if not isinstance(ev, dict) or ev.get("event") not in owned_events
                or _session_event_visible(
                    ev.get("data"), ctx, ev.get("event") in _OWNERLESS_HIDDEN_EVENTS,
                )
            ]
    return payload


def _filter_payload_by_scope(
    method: str, payload: dict[str, Any], scope: list[str],
) -> dict[str, Any] | None:
    if not isinstance(payload, dict):
        return payload
    # Event-stream frame: {event, data: {profile, …}, at, seq}. Drop entirely when out of scope.
    if "event" in payload and "data" in payload:
        target = (payload.get("data") or {}).get("profile")
        if target and target not in scope:
            return None
        return payload
    result = payload.get("result")
    if not isinstance(result, dict):
        return payload
    if method == "host.profiles.list":
        rows = result.get("profiles")
        if isinstance(rows, list):
            result["profiles"] = [
                r for r in rows
                if (isinstance(r, str) and r in scope)
                or (isinstance(r, dict) and r.get("name") in scope)
            ]
    elif method == "host.profile.summaries":
        rows = result.get("profiles")
        if isinstance(rows, list):
            result["profiles"] = [
                r for r in rows
                if isinstance(r, dict) and r.get("name") in scope
            ]
    elif method == "host.workgroups.list":
        rows = result.get("workgroups")
        if isinstance(rows, list):
            result["workgroups"] = [
                w for w in rows
                if isinstance(w, dict) and w.get("profile") in scope
            ]
    elif method == "host.settings.profile_snapshot":
        wg = result.get("workgroups")
        if isinstance(wg, dict) and isinstance(wg.get("workgroups"), list):
            wg["workgroups"] = [
                w for w in wg["workgroups"]
                if isinstance(w, dict) and w.get("profile") in scope
            ]
    elif method == "host.activity.list":
        for section in ("needs_you", "running", "scheduled"):
            rows = result.get(section)
            if isinstance(rows, list):
                result[section] = [
                    r for r in rows
                    if isinstance(r, dict) and r.get("profile") in scope
                ]
    elif method in ("host.approval.pending", "host.clarification.pending"):
        rows = result.get("requests")
        if isinstance(rows, list):
            result["requests"] = [
                r for r in rows
                if isinstance(r, dict) and r.get("profile") in scope
            ]
    elif method == "host.events.history":
        events = result.get("events")
        if isinstance(events, list):
            result["events"] = [
                ev for ev in events
                if not (
                    isinstance(ev, dict)
                    and isinstance(ev.get("data"), dict)
                    and ev["data"].get("profile")
                    and ev["data"]["profile"] not in scope
                )
            ]
    return payload


def _migrate_credential_store() -> bool:
    from alpi.host import connections as connections_mod

    if not (connections_mod.store_path().exists() or connections_mod.legacy_store_path().exists()):
        return True
    try:
        connections_mod.load_store()
    except Exception as exc:  # noqa: BLE001
        log.error("host credential store migration failed; remote access stays closed: %s", exc)
        return False
    return True


def _check_token(body: dict[str, Any]) -> bool:
    return bool(_check_token_meta(body).valid)


def _check_token_role(body: dict[str, Any]) -> tuple[bool, str]:
    valid, role, _ = _check_token_meta(body)
    return valid, role


AuthPolicy = tuple[str, frozenset[str], str]


def _auth_policy(role: str, scope: Any, session_scope: str) -> AuthPolicy:
    return role, frozenset(scope), session_scope


def _authorization_policies() -> dict[tuple[str, str], AuthPolicy | None]:
    from alpi.host import connections as connections_mod

    if connections_mod.store_path().exists():
        data = connections_mod.load_auth_store()
        ttl = connections_mod.token_ttl_seconds()
        return {
            (connection["id"], device["id"]): _auth_policy(
                connection["role"], connection["profile_scope"], connection["session_scope"],
            )
            for connection in data["connections"]
            if connection["status"] == "active" and not connections_mod.connection_ended(connection)
            for device in connection["devices"]
            if device["status"] == "active"
            and device.get("token_hash")
            and not connections_mod.device_expired(device, ttl, role=connection["role"])
        }
    from alpi.host import devices as devices_mod

    return {
        (f"legacy_{row['token'][-8:]}", f"legacy_{row['token'][-8:]}"): None
        for row in devices_mod.load()
        if row.get("token")
    }


def _active_authorizations() -> set[tuple[str, str]]:
    return set(_authorization_policies())


def _frame_text(payload: dict[str, Any]) -> str:
    return scrub_surrogates(json.dumps(payload, separators=(",", ":"), ensure_ascii=False))


@dataclass(frozen=True)
class AuthMeta:
    valid: bool
    role: str
    scope: list[str]
    connection_id: str = ""
    device_id: str = ""
    reason: str = ""
    session_scope: str = "connection"
    provisioner: bool = False
    variables: dict[str, Any] | None = None

    def __iter__(self):
        yield self.valid
        yield self.role
        yield self.scope


def _clean_close(closed: websockets.ConnectionClosed) -> bool:
    frame = closed.rcvd
    return frame is not None and frame.code in (1000, 1001)


def _raw_auth_token(line: str) -> str | None:
    matches = _RAW_AUTH_TOKEN.finditer(line)
    first = next(matches, None)
    return first.group(1) if first is not None and next(matches, None) is None else None


def _preauth_pairing_request(message: str | bytes) -> str | None:
    if len(message) > _PAIRING_MAX_CHARS:
        return None
    try:
        line = message if isinstance(message, str) else message.decode("utf-8")
        body = json.loads(line)
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    if not isinstance(body, dict) or body.get("method") != "host.connections.exchange_pairing":
        return None
    return line


def _loggable(value: Any) -> str:
    # Anything a client sends is reduced to an identifier before it reaches a log line, so it cannot forge one.
    text = str(value)
    return text if _LOGGABLE.fullmatch(text) else "?"


def _loggable_list(values: Any) -> str:
    items = list(values) if isinstance(values, (list, tuple, set, frozenset)) else [values]
    text = ",".join(_loggable(item) for item in items[:16])
    return text if len(text) <= 120 and len(items) <= 16 else text[:120] + "…"


def _actor_id(value: Any) -> str:
    text = str(value or "")
    if not text:
        return "-"
    # A legacy id embeds the last characters of its token, which must not reach a log.
    return "legacy" if text.startswith("legacy_") else _loggable(text)


def _actor(ctx: Any) -> str:
    return f"connection={_actor_id(ctx.connection_id)} device={_actor_id(ctx.device_id)}"


def _auth_failure_data(reason: str) -> dict[str, Any]:
    # Clients before CONN.EXPIRES treat any reason but connection-disabled as a revocation and drop the token.
    if reason == "connection-expired":
        return {"reason": "connection-disabled", "ended": True}
    return {"reason": reason}


def _check_token_meta(body: dict[str, Any], quiet: bool = False) -> AuthMeta:
    from alpi.host import connections as connections_mod

    params = body.get("params") or {}
    token = str(params.get("auth_token") or "")
    method = str(body.get("method") or "?")
    if connections_mod.store_path().exists():
        auth = connections_mod.authenticate(token)
    else:
        from alpi.host import devices as devices_mod
        valid, role, scope = devices_mod.validate_and_lookup(token)
        if valid:
            return AuthMeta(True, role, scope, f"legacy_{token[-8:]}", f"legacy_{token[-8:]}")
        auth = connections_mod.AuthResult(False)
    if not auth.valid:
        if quiet:
            pass
        elif not token:
            log.warning("host auth-failed: no token sent (method=%s)", _loggable(method))
        elif auth.reason == "connection-disabled":
            log.warning("host auth-failed: connection disabled (method=%s)", _loggable(method))
        elif auth.reason == "connection-expired":
            log.warning("host auth-failed: connection expired (method=%s)", _loggable(method))
        else:
            log.warning(
                "host auth-failed: invalid token (len=%d, method=%s)",
                len(token), _loggable(method),
            )
        return AuthMeta(
            False,
            "",
            [],
            auth.connection_id,
            auth.device_id,
            auth.reason,
        )
    return AuthMeta(
        True,
        auth.role,
        list(auth.profile_scope),
        auth.connection_id,
        auth.device_id,
        session_scope=auth.session_scope,
        provisioner=auth.provisioner,
        variables=auth.variables,
    )
