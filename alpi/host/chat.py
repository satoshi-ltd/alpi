from __future__ import annotations

import asyncio
import threading
import time
import uuid
from collections.abc import Iterator
from contextlib import aclosing, contextmanager
from pathlib import Path
from typing import Any

from alpi.host import _chat_events, workers
from alpi.host import server as host_server


_active_lock = threading.Lock()
_active: dict[tuple[str, str], Any] = {}  # (connection_id, request_id) -> Engine
_active_runs: dict[tuple[str, str], Any] = {}  # (profile, run_id) -> Engine
_session_active: dict[tuple[str, str], Any] = {}  # (profile, session_id) -> Engine
_session_locks: dict[tuple[str, str], asyncio.Lock] = {}
_HEARTBEAT_PERIOD_S = 5.0
_PRE_HEARTBEAT_PERIOD_S = 2.0
SEND_FRAME_TIMEOUT_SECONDS = 20.0
_CLAIMING = object()  # placeholder in _session_active while an existing session's turn is being prepared


def _request_key(request_id: str) -> tuple[str, str]:
    from alpi.host.connection_context import current
    return current().connection_id, request_id


def session_key(profile: str, session_id: str) -> tuple[str, str]:
    return (profile, session_id)


@contextmanager
def claim_idle_session(profile: str, session_id: str) -> Iterator[bool]:
    key = session_key(profile, session_id)
    claim = object()
    with _active_lock:
        claimed = key not in _session_active
        if claimed:
            _session_active[key] = claim
    try:
        yield claimed
    finally:
        if claimed:
            with _active_lock:
                if _session_active.get(key) is claim:
                    del _session_active[key]


def _get_session_lock(key: tuple[str, str]) -> asyncio.Lock:
    lock = _session_locks.get(key)
    if lock is None:
        lock = asyncio.Lock()
        _session_locks[key] = lock
    return lock


def register(server: host_server.Server) -> None:
    server.register_stream("host.chat.send", _data_chat_send)
    server.register_stream("host.chat.delegate", _data_chat_delegate)
    server.register("host.chat.cancel", _data_chat_cancel)
    server.register("host.chat.events_since", _data_chat_events_since)
    server.register_stream("host.chat.follow", _data_chat_follow)


async def _data_chat_delegate(
    params: dict[str, Any], server: host_server.Server, send_frame,
) -> None:
    from alpi.host.connection_context import (
        HOST_CONNECTION_ID,
        ConnectionContext,
        current,
        use,
    )

    if current().connection_id != HOST_CONNECTION_ID:
        raise host_server.HandlerError(-32001, "forbidden", data={"detail": "method is local-only"})
    connection_id = str((params or {}).get("connection_id") or "").strip()
    profile = str((params or {}).get("profile") or "").strip()
    from alpi.host.handlers import _check_id, _check_profile
    _check_id(connection_id, "connection_id")
    _check_profile(profile)

    from alpi.host import connections
    rows = await asyncio.to_thread(connections.list_connections)
    target = next(
        (
            row for row in rows
            if row.get("id") == connection_id and row.get("status") == "active" and not connections.connection_ended(row)
        ),
        None,
    )
    if target is None:
        raise host_server.HandlerError(
            -32004, "not-found", data={"detail": "active connection not found"},
        )
    role = str(target.get("role") or "member")
    scope = list(target.get("profile_scope") or [])
    if role != "admin" and scope and profile not in scope:
        raise host_server.HandlerError(
            -32001, "forbidden", data={"detail": "profile not in connection scope"},
        )

    forwarded = dict(params)
    forwarded.pop("connection_id", None)
    delegated = ConnectionContext(
        connection_id=connection_id,
        source="local-delegate",
        role=role,
        variables=target.get("variables") or {},
    )
    with use(delegated):
        await _data_chat_send(forwarded, server, send_frame)


def _resolve_home(profile: str) -> Path:
    from alpi.host.handlers import _resolve_home as _r

    return _r(profile)


def _persistable_frame(frame: dict[str, Any]) -> dict[str, Any]:
    if frame.get("event") != "tool_start":
        return frame
    from alpi.runs import persisted_tool_arguments
    from alpi.tool_hints import arg_hint

    name = str(frame.get("name") or "")
    raw_args = frame.get("args")
    args = persisted_tool_arguments(name, raw_args if isinstance(raw_args, dict) else {})
    return {
        **frame,
        "preview": arg_hint(name, args),
        "args": args,
    }


def _owns_staged_upload(home: Path, real: Path) -> bool:
    from alpi.host.attachments_rpc import caller_owns_upload
    return caller_owns_upload(home, real)


def _unstaged_attachment(home: Path, attachments: Any) -> str | None:
    from alpi import attachments as att
    from alpi.host.attachments_rpc import _stage_root
    from alpi.host.connection_context import current
    member = current().role != "admin"
    if not isinstance(attachments, list):
        return "(attachments must be a list)"
    if len(attachments) > att.MAX_ATTACHMENTS:
        return "(too many attachments)"
    try:
        root = _stage_root(home).resolve()
    except OSError:
        return "(no staging area)"
    for item in attachments:
        raw = str(item.get("path") or "") if isinstance(item, dict) else ""
        try:
            real = Path(raw).expanduser().resolve(strict=True) if raw else None
        except (OSError, RuntimeError, ValueError):
            real = None
        if real is None or not real.is_relative_to(root) or not real.is_file():
            return raw or "(no path)"
        if member and not _owns_staged_upload(home, real):
            return raw
    return None


async def _send_live(send_frame, frame: dict[str, Any]) -> bool:
    try:
        await asyncio.wait_for(send_frame(frame), timeout=SEND_FRAME_TIMEOUT_SECONDS)
    except Exception:
        return False
    return True


async def _data_chat_send(
    params: dict[str, Any],
    server: host_server.Server,
    send_frame,
) -> None:
    profile = str(params.get("profile") or "")
    text = str(params.get("text") or "").strip()
    request_id = str(params.get("request_id") or "")
    session_id = params.get("session_id")
    rewrite_from_turn = params.get("rewrite_from_turn")
    model_override = params.get("model")
    attachments = params.get("attachments") or None
    if (not text and not attachments) or not request_id:
        await send_frame({
            "event": "error",
            "text": "text (or attachments) and request_id required",
        })
        return

    if isinstance(model_override, str) and model_override:
        from alpi.host.connection_context import current
        if current().role != "admin":
            await send_frame({
                "event": "error",
                "text": "only an admin can run a turn on another model",
                "code": "forbidden",
            })
            return

    from alpi import variables as variables_mod
    from alpi.host.connection_context import HOST_CONNECTION_ID, current as current_connection
    owner_turn = current_connection().connection_id == HOST_CONNECTION_ID
    try:
        sent = variables_mod.parse(params["variables"]) if params.get("variables") is not None else None
        if not owner_turn:
            variables_mod.check(sent or {}, current_connection().variables)
    except variables_mod.VariablesError as exc:
        await send_frame({"event": "error", "text": str(exc), "code": exc.code})
        return

    home = _resolve_home(profile)
    from alpi.home import profile_name as resolved_profile_name
    run_profile = resolved_profile_name(home)

    if attachments:
        from alpi.host.connection_context import current
        if current().source == "remote":
            unstaged = await asyncio.to_thread(_unstaged_attachment, home, attachments)
            if unstaged is not None:
                await send_frame({
                    "event": "error",
                    "text": (
                        "a remote device must upload each attachment with "
                        f"host.attachments.stage first: {unstaged}"
                    ),
                })
                return

    if isinstance(session_id, str) and session_id:
        from alpi.host.connection_context import owns_session
        from alpi.host.sessions import session_owner
        try:
            owner = await asyncio.to_thread(session_owner, home, session_id)
        except FileNotFoundError:
            owner = None
        if owner is not None and not owns_session(*owner):
            await send_frame({"event": "error", "text": f"session not found: {session_id}"})
            return

    # @-mention shortcut mirrors the TUI.
    from alpi.alp import mention as alp_mention
    parsed = alp_mention.parse(text, home=home)
    if parsed is not None:
        if attachments:
            await send_frame({
                "event": "error",
                "text": "attachments aren't supported with @mentions",
            })
            return
        await _send_mention(
            home, parsed, request_id, session_id, send_frame, sent, owner_turn,
            profile=profile, rewrite_from_turn=rewrite_from_turn,
        )
        return

    from alpi.engine import AgentEvent
    from alpi.tool_hints import arg_hint

    if isinstance(session_id, str) and session_id:
        from alpi.host.handlers import _check_id
        _check_id(session_id, "session_id")

    from alpi import _timing
    request_key = _request_key(request_id)
    run_id = uuid.uuid4().hex
    _timing.mark(run_id, "received")

    def _prepare():
        import alpi.cli as cli_mod
        import alpi.engine as engine_mod
        from alpi import config as cfg_mod

        _timing.set_current(run_id)
        try:
            cfg = cfg_mod.load(home)
            if isinstance(model_override, str) and model_override:
                from alpi.providers.reasoning import apply_session_model_override
                apply_session_model_override(cfg, model_override)
            engine = engine_mod.Engine(home=home, cfg=cfg)
            if isinstance(session_id, str) and session_id:
                if not cli_mod._continue_specific_session(engine, home, session_id):
                    return cfg, None
            variables_mod.bind(engine.session, sent, inherit=owner_turn)
            if isinstance(session_id, str) and session_id:
                if rewrite_from_turn is not None:
                    _truncate_hydrated_session(engine, rewrite_from_turn)
            _timing.mark_current("session_hydrated")
            return cfg, engine
        finally:
            _timing.set_current(None)

    skey: tuple[str, str] | None = None
    busy = False
    if isinstance(session_id, str) and session_id:
        skey = session_key(profile, session_id)
        with _active_lock:
            if _session_active.get(skey) is not None:
                busy = True
            else:
                _session_active[skey] = _CLAIMING
    if busy:
        _timing.done(run_id)
        await send_frame({"event": "error", "text": "session already has a running turn", "code": "busy"})
        return

    engine = None
    cfg = None
    persisted_sid = ""
    session_lock: asyncio.Lock | None = None
    task = None
    heartbeat_task: asyncio.Task | None = None
    pre_hb_task: asyncio.Task | None = None
    lock_acquired = False
    server_stopping = False
    try:
        async def _pre_heartbeat() -> None:
            try:
                await send_frame({"event": "preparing"})
                while True:
                    await send_frame({"event": "heartbeat"})
                    await asyncio.sleep(_PRE_HEARTBEAT_PERIOD_S)
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
        pre_hb_task = asyncio.create_task(_pre_heartbeat())

        try:
            cfg, engine = await asyncio.to_thread(_prepare)
        except variables_mod.VariablesError as exc:
            await send_frame({"event": "error", "text": str(exc), "code": exc.code})
            return

        pre_hb_task.cancel()
        try:
            await pre_hb_task
        except (asyncio.CancelledError, Exception):  # noqa: BLE001
            pass
        pre_hb_task = None
        _timing.mark(run_id, "prepared")

        if engine is None:
            await send_frame({"event": "error", "text": f"session not found: {session_id}"})
            return

        # pin sid before the engine runs — events_since replay needs it pre-run
        effective_sid = session_id if isinstance(session_id, str) and session_id else engine.session.id
        persisted_sid = effective_sid
        if skey is None:
            skey = session_key(profile, effective_sid)
        with _active_lock:
            prev = _session_active.get(skey)
            if request_key in _active or (prev is not None and prev is not _CLAIMING and prev is not engine):
                busy = True
            else:
                engine.active_profile = profile
                engine.active_run_id = run_id
                _active[request_key] = engine
                _active_runs[(run_profile, run_id)] = engine
                _session_active[skey] = engine
        if busy:
            await send_frame({"event": "error", "text": "session already has a running turn", "code": "busy"})
            return
        session_lock = _get_session_lock(skey)
        await session_lock.acquire()
        lock_acquired = True

        from alpi.host.connection_context import current
        await workers.run(
            "sidecar",
            _chat_events.reset_for_turn,
            home,
            persisted_sid,
            request_id,
            current().connection_id,
            current().device_id or "",
        )

        stream_alive = True

        async def emit(frame: dict[str, Any]) -> None:
            nonlocal stream_alive
            # Persist FIRST: replay depends on the sidecar staying complete even after the wire is gone.
            try:
                await workers.run(
                    "sidecar", _chat_events.append, home, persisted_sid, request_id,
                    _persistable_frame(frame),
                )
            except Exception:  # noqa: BLE001
                pass
            if stream_alive and not await _send_live(send_frame, frame):
                stream_alive = False

        await emit({
            "event": "session_start", "session_id": persisted_sid,
            "model_used": cfg.model, "run_id": run_id,
        })

        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue()
        SENTINEL = object()

        def sink(ev: AgentEvent) -> None:
            loop.call_soon_threadsafe(queue.put_nowait, ev)

        parts: list[str] = []
        produced: list[dict] = []
        model_used = cfg.model

        async def _heartbeat_loop() -> None:
            while stream_alive:
                await asyncio.sleep(_HEARTBEAT_PERIOD_S)
                if not stream_alive:
                    return
                await emit({"event": "heartbeat"})

        save_failed = False
        streamed = False

        def run_engine() -> None:
            nonlocal save_failed
            try:
                engine.run_turn(text, emit=sink, attachments=attachments, run_id=run_id)
                try:
                    engine.save_session()
                except Exception:  # noqa: BLE001
                    save_failed = True
            except Exception as exc:  # noqa: BLE001
                # Surface engine failures before done so the client captures them.
                sink(AgentEvent(kind="error", text=f"engine error: {exc}"))
                _close_crashed_turn(engine, run_profile)
            finally:
                loop.call_soon_threadsafe(queue.put_nowait, SENTINEL)

        task = workers.submit("turn", run_engine)
        heartbeat_task = loop.create_task(_heartbeat_loop())
        _timing.mark(run_id, "stream_open")

        first_signal = False
        tool_started: dict[str, float] = {}
        tool_call_announced = False
        while True:
            item = await queue.get()
            if item is SENTINEL:
                break
            ev: AgentEvent = item
            if not first_signal and ev.kind in ("reasoning_delta", "assistant_delta", "tool_start"):
                _timing.mark(run_id, "first_delta")
                first_signal = True
            if ev.kind in ("tool_start", "assistant_delta"):
                tool_call_announced = False
            if ev.kind == "tool_start":
                started_at = time.time()
                tool_started[ev.tool_id] = started_at
                await emit({
                    "event": "tool_start",
                    "tool_id": ev.tool_id,
                    "name": ev.name,
                    "preview": arg_hint(ev.name, ev.args or {}),
                    "args": ev.args or {},
                    "started_at": started_at,
                })
            elif ev.kind == "tool_state":
                await emit({
                    "event": "tool_state",
                    "tool_id": ev.tool_id,
                    "name": ev.name,
                    "text": ev.text,
                    "ok": ev.ok,
                })
            elif ev.kind == "tool_end":
                ended_at = time.time()
                started_at = tool_started.pop(ev.tool_id, None)
                await emit({
                    "event": "tool_end",
                    "tool_id": ev.tool_id,
                    "name": ev.name,
                    "ok": ev.ok,
                    "output": _truncate(ev.output, 4000),
                    **({"duration_s": round(ended_at - started_at, 1)} if started_at is not None else {}),
                })
            elif ev.kind == "routing":
                model_used = ev.model or model_used
                await emit({"event": "routing", "text": ev.text, "model": ev.model})
            elif ev.kind == "reasoning_delta":
                await emit({"event": "reasoning_delta", "text": ev.text})
            elif ev.kind == "reasoning_done":
                await emit({"event": "reasoning_done", "seconds": ev.seconds})
            elif ev.kind == "assistant_delta":
                streamed |= bool(ev.text)
                await emit({"event": "assistant_delta", "text": ev.text})
            elif ev.kind == "model_state" and not tool_call_announced:
                tool_call_announced = True
                await emit({"event": "tool_calls_pending"})
            elif ev.kind == "error":
                await emit({"event": "error", "text": ev.text, **({"code": ev.code} if ev.code else {})})
            elif ev.kind == "interrupted":
                await emit({"event": "interrupted"})
            elif ev.kind == "auto_compact":
                await emit({
                    "event": "auto_compact",
                    "text": ev.text,
                    "tokens_before": ev.tokens_in,
                    "tokens_after": ev.tokens_out,
                })
            elif ev.kind == "usage":
                await emit({
                    "event": "usage",
                    "tokens_in": ev.tokens_in,
                    "tokens_out": ev.tokens_out,
                    "cached_in": ev.cached_in,
                    "context_tokens": ev.context_tokens,
                    "cost": ev.cost,
                    "model": ev.model,
                })
            elif ev.kind == "assistant_done" and ev.final:
                if ev.attachments:
                    produced.extend(ev.attachments)
                if ev.text.strip():
                    parts.append(ev.text)
        final = "\n\n".join(parts).strip()
        if save_failed and final and not streamed:
            await emit({"event": "assistant_delta", "text": final})
        await emit({
            "event": "reply",
            "text": final,
            "session_id": engine.session.id,
            "model_used": model_used,
            "run_id": run_id,
            **({"attachments": produced} if produced else {}),
        })
        if save_failed:
            await emit({
                "event": "error", "code": "save_failed",
                "text": "The final turn was not saved. Check completed actions before retrying.",
            })
        await emit({"event": "done", "session_id": engine.session.id, "run_id": run_id})
    except asyncio.CancelledError as exc:
        server_stopping = "server-stop" in exc.args
        if engine is not None:
            engine.request_interrupt("server-stop" if server_stopping else "connection-closed")
        raise
    finally:
        if pre_hb_task is not None:
            pre_hb_task.cancel()
            try:
                await pre_hb_task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
        if heartbeat_task is not None:
            heartbeat_task.cancel()
            try:
                await heartbeat_task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
        if task is not None and not server_stopping:
            while not task.done():
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    pass
            await task
        with _active_lock:
            if _active.get(request_key) is engine:
                _active.pop(request_key, None)
            _active_runs.pop((run_profile, run_id), None)
            if skey is not None and _session_active.get(skey) in (_CLAIMING, engine):
                _session_active.pop(skey, None)
        if lock_acquired and session_lock is not None:
            session_lock.release()
        _timing.done(run_id)


def _close_crashed_turn(engine: Any, profile: str) -> None:
    try:
        engine.save_session()
        return
    except Exception:  # noqa: BLE001
        pass
    session = getattr(engine, "session", None)
    try:
        from alpi.host import events as host_events
        host_events.emit("session_changed", {
            "profile": profile,
            "id": getattr(session, "id", ""),
            "subdir": getattr(session, "subdir", "sessions"),
            "connection_id": getattr(session, "connection_id", "host"),
            "device_id": getattr(session, "device_id", ""),
            "in_flight": False,
        })
    except Exception:  # noqa: BLE001
        pass


async def _send_mention(
    home: Path, parsed, request_id: str, session_id, send_frame,
    sent: dict[str, Any] | None = None, owner_turn: bool = True,
    *, profile: str = "", rewrite_from_turn: Any = None,
) -> None:
    """Execute an @-mention via ALP and persist the turn."""
    from alpi import cli, config, variables
    from alpi.engine import Engine
    from alpi.home import profile_name
    from alpi.host.handlers import _check_id

    resume = isinstance(session_id, str) and bool(session_id)
    if resume:
        _check_id(session_id, "session_id")

    engine = await asyncio.to_thread(lambda: Engine(home=home, cfg=config.load(home)))
    run_profile = profile or profile_name(home)
    with claim_idle_session(run_profile, session_id if resume else engine.session.id) as claimed:
        if not claimed:
            await send_frame({"event": "error", "text": "session already has a running turn", "code": "busy"})
            return
        if resume and not await asyncio.to_thread(cli._continue_specific_session, engine, home, session_id):
            await send_frame({"event": "error", "text": f"session not found: {session_id}"})
            return
        try:
            variables.bind(engine.session, sent, inherit=owner_turn)
        except variables.VariablesError as exc:
            await send_frame({"event": "error", "text": str(exc), "code": exc.code})
            return
        if resume and rewrite_from_turn is not None:
            _truncate_hydrated_session(engine, rewrite_from_turn)
        request_key = _request_key(request_id)
        with _active_lock:
            busy = request_key in _active
            if not busy:
                engine.active_profile = run_profile
                _active[request_key] = engine
        if busy:
            await send_frame({"event": "error", "text": "request already running", "code": "busy"})
            return
        parts: list[str] = []
        started = time.time()
        try:
            engine.mention_task = asyncio.create_task(
                _run_mention(home, parsed, request_id, send_frame, engine, run_profile, parts, started)
            )
            await engine.mention_task
        except asyncio.CancelledError:
            if asyncio.current_task().cancelling():
                raise
            session = engine.session
            session.log_turn(
                user=f"@{parsed.peer_id} {parsed.prompt}", assistant="".join(parts),
                tools=[], started_at=started, interrupted=True,
            )
            if not await _save_mention(engine.save_session):
                if await _send_live(send_frame, {
                    "event": "error", "code": "save_failed",
                    "text": "The interrupted turn was not saved. Check with the peer before retrying.",
                }):
                    await _send_live(send_frame, {"event": "done"})
                return
            if not resume and not await _send_live(send_frame, {"event": "session_start", "session_id": session.id}):
                return
            if await _send_live(send_frame, {"event": "interrupted"}):
                await _send_live(send_frame, {"event": "done", "session_id": session.id})
        finally:
            with _active_lock:
                _active.pop(request_key, None)


async def _save_mention(save_session) -> bool:
    save = asyncio.create_task(asyncio.to_thread(save_session))
    cancelled = None
    while not save.done():
        try:
            await asyncio.shield(save)
        except asyncio.CancelledError as exc:
            cancelled = exc
        except Exception:
            break
    if cancelled is not None:
        raise cancelled
    return save.exception() is None


async def _run_mention(home, parsed, request_id, send_frame, engine, run_profile, parts, started):
    import time as _time
    from alpi import session as sess
    from alpi.alp import mention as alp_mention
    from alpi.engine import _result_for_log
    from alpi.host import activity
    run_key = f"mention:{engine.session.id}"
    activity.start_run(
        run_profile, run_key, session_id=engine.session.id,
        title=activity.title_of(f"@{parsed.peer_id} {parsed.prompt}"), source="peer",
        connection_id=getattr(engine.session, "connection_id", "host"),
        device_id=getattr(engine.session, "device_id", ""),
    )
    try:
        tool_id = f"mention-{parsed.peer_id}-{request_id}"
        args = {"peer_id": parsed.peer_id, "prompt": parsed.prompt}
        stream_alive = await _send_live(send_frame, {
            "event": "tool_start", "tool_id": tool_id, "name": "peer",
            "preview": f"peer_id={parsed.peer_id}", "args": args,
            "started_at": started,
        })

        if not stream_alive:
            return

        async def emit(frame):
            nonlocal stream_alive
            if stream_alive:
                stream_alive = await _send_live(send_frame, frame)

        final_payload: dict = {}
        ok = True
        error_text = ""
        stream = alp_mention.execute_stream(
            home, parsed.peer_id, parsed.prompt, source_session=engine.session.id,
        )
        async with aclosing(stream):
            async for frame in stream:
                kind = frame.get("kind")
                if kind == "chunk":
                    delta = str(frame.get("text") or "")
                    if delta:
                        parts.append(delta)
                        await emit({"event": "assistant_delta", "text": delta})
                elif kind == "final":
                    final_payload = frame
                    break
                elif kind == "error":
                    ok = False
                    error_text = str(frame.get("text") or "unknown")
                    break

            engine.mention_task = None
        if ok:
            reply = alp_mention.reply_text(parsed.peer_id, final_payload, parts)
        else:
            reply = f"error: {error_text}"
        await emit({
            "event": "tool_end", "tool_id": tool_id, "name": "peer",
            "ok": ok, "output": _truncate(reply, 4000),
            "duration_s": round(_time.time() - started, 1),
        })

        engine.session.log_turn(
            user=f"@{parsed.peer_id} {parsed.prompt}",
            assistant=reply,
            tools=[sess.ToolLog(
                at=started, name="peer", args=args,
                result=_result_for_log("peer", reply), ok=ok,
                duration_s=_time.time() - started,
            )],
            started_at=started,
        )
        failed = not await _save_mention(engine.session.save)
        sid = engine.session.id
        if failed and not parts:
            await emit({"event": "assistant_delta", "text": reply})
        await emit({"event": "reply", "text": reply, "session_id": sid})
        if failed:
            await emit({
                "event": "error", "code": "save_failed",
                "text": "This turn was not saved locally. Check with the peer before retrying.",
            })
        await emit({"event": "done", "session_id": sid})
    finally:
        activity.end_run(run_profile, run_key)


async def _owned_session_home(profile: str, session_id: str) -> Path:
    if not session_id:
        raise host_server.HandlerError(
            -32602, "invalid-params",
            data={"detail": "session_id required"},
        )
    from alpi.host.handlers import _check_id
    _check_id(session_id, "session_id")
    home = _resolve_home(profile)
    from alpi.host.connection_context import owns_session
    from alpi.host.sessions import session_owner
    try:
        owner = await asyncio.to_thread(session_owner, home, session_id)
    except FileNotFoundError:
        owner = await asyncio.to_thread(_chat_events.owner, home, session_id)
        if owner is None:
            raise host_server.HandlerError(-32004, "not-found", data={"detail": "session not found"})
    if not owns_session(*owner):
        raise host_server.HandlerError(-32004, "not-found", data={"detail": "session not found"})
    return home


def _running_request(key: tuple[str, str]) -> tuple[bool, str]:
    with _active_lock:
        holder = _session_active.get(key)
        if holder is None:
            return False, ""
        for (_, request_id), engine in _active.items():
            if engine is holder:
                return True, request_id
    return True, ""


_FOLLOW_IDLE_WAIT_S = 1.0


async def _data_chat_follow(
    params: dict[str, Any], _server: host_server.Server, send_frame,
) -> None:
    profile = str((params or {}).get("profile") or "")
    session_id = str((params or {}).get("session_id") or "").strip()
    try:
        after_seq = max(0, int((params or {}).get("after_seq") or 0))
    except (TypeError, ValueError, OverflowError):
        after_seq = 0
    cursor_request = str((params or {}).get("turn_request_id") or "")
    home = await _owned_session_home(profile, session_id)
    key = session_key(profile, session_id)
    loop = asyncio.get_running_loop()
    wake = asyncio.Event()
    _chat_events.watch(home, session_id, loop, wake)
    turn_request = ""
    offset = 0
    last_sent = time.monotonic()

    async def send(frame: dict[str, Any]) -> None:
        nonlocal last_sent
        await send_frame(frame)
        last_sent = time.monotonic()

    try:
        while True:
            wake.clear()
            busy, request_id = _running_request(key)
            if not busy and not turn_request:
                await send({"event": "follow_end", "in_flight": False})
                return
            live = bool(request_id) and (not turn_request or request_id == turn_request)
            if request_id or turn_request:
                tail = await asyncio.to_thread(_chat_events.read_tail, home, session_id, offset)
                records = tail["records"]
                if not turn_request:
                    head = records[0] if records else {}
                    if head.get("kind") != "turn_start" or head.get("request_id") != request_id:
                        records = []
                    else:
                        turn_request = request_id
                        offset = tail["offset"]
                        if cursor_request != request_id:
                            after_seq = 0
                        await send({"event": "follow_start", "request_id": request_id, "session_id": session_id})
                else:
                    offset = tail["offset"]
                for rec in records:
                    if rec.get("request_id") != turn_request or (rec.get("kind") == "turn_start" and rec is not records[0]):
                        await send({"event": "follow_end", "in_flight": busy})
                        return
                    frame = rec.get("frame")
                    seq = int(rec.get("seq") or 0)
                    if not isinstance(frame, dict) or seq <= after_seq:
                        continue
                    await send({**frame, "seq": seq, "ts": rec.get("ts")})
                    if frame.get("event") == "done":
                        return
                if turn_request and (tail["truncated"] or not live):
                    await send({"event": "follow_end", "in_flight": busy})
                    return
            if time.monotonic() - last_sent >= _HEARTBEAT_PERIOD_S:
                await send({"event": "heartbeat"})
            try:
                await asyncio.wait_for(wake.wait(), timeout=_FOLLOW_IDLE_WAIT_S)
            except asyncio.TimeoutError:
                pass
    finally:
        _chat_events.unwatch(home, session_id, loop, wake)


async def _data_chat_events_since(
    params: dict[str, Any], _server: host_server.Server,
) -> dict[str, Any]:
    profile = str((params or {}).get("profile") or "")
    session_id = str((params or {}).get("session_id") or "").strip()
    after_seq_raw = (params or {}).get("after_seq")
    try:
        after_seq = int(after_seq_raw) if after_seq_raw is not None else 0
    except (TypeError, ValueError, OverflowError):
        after_seq = 0
    limit_raw = (params or {}).get("limit")
    try:
        limit = int(limit_raw) if limit_raw is not None else 1000
    except (TypeError, ValueError, OverflowError):
        limit = 1000
    home = await _owned_session_home(profile, session_id)
    in_flight = False
    if session_key(profile, session_id) in _session_active:
        in_flight = True
    events = await asyncio.to_thread(
        _chat_events.read_since, home, session_id, after_seq=after_seq, limit=limit,
    )
    return {**events, "in_flight": in_flight}


async def _data_chat_cancel(
    params: dict[str, Any], _server: host_server.Server,
) -> dict[str, Any]:
    request_id = str(params.get("request_id") or "").strip()
    if not request_id:
        return {"cancelled": False}
    with _active_lock:
        engine = _active.get(_request_key(request_id))
    if engine is None:
        return {"cancelled": False}
    from alpi.host.connection_context import current, owns_session
    caller = current()
    if caller.role != "admin" and caller.profile_scope and engine.active_profile not in caller.profile_scope:
        return {"cancelled": False}
    if not owns_session(
        getattr(engine.session, "connection_id", "host"),
        getattr(engine.session, "device_id", ""),
    ):
        return {"cancelled": False}
    if hasattr(engine, "mention_task"):
        task = engine.mention_task
        return {"cancelled": task is not None and not task.cancelling() and task.cancel()}
    engine.request_interrupt("cancel-rpc")
    return {"cancelled": True}


def active_run(profile: str, run_id: str):  # noqa: ANN201
    with _active_lock:
        engine = _active_runs.get((profile or "default", run_id))
        return engine if getattr(engine, "active_run_id", "") == run_id else None


def _truncate(text: str, cap: int) -> str:
    if not text:
        return ""
    if len(text) <= cap:
        return text
    return text[: cap - 1] + "…"


def _truncate_hydrated_session(engine, keep_turns: Any) -> None:  # noqa: ANN401
    try:
        keep = int(keep_turns)
    except (TypeError, ValueError):
        return
    keep = max(0, keep)
    turns = list(getattr(engine.session, "turns", []) or [])
    kept = turns[:keep]
    engine.session.turns = kept

    # The rebuilt list must keep the REAL system prompt at index 0 — the cache marker targets it, and dropping it would run the turn without persona/memory/guidance.
    head = getattr(engine, "_system_prompt", "") or ""
    messages: list[dict[str, Any]] = (
        [{"role": "system", "content": head}] if head else []
    )
    messages.append({
        "role": "system",
        "content": (
            "NOTE: the conversation below is a previous session that was "
            "resumed. You already have this context — do not call "
            "`session_search` to recover it. Refer to the messages directly."
        ),
    })
    from alpi import attachments as _att
    from alpi.session import clarification_messages, turn_replayable, with_host_context
    for turn in kept:
        if not turn_replayable(turn):
            continue
        user = getattr(turn, "user", "")
        atts = getattr(turn, "attachments", None)
        if user or atts:
            marker = _att.describe_meta(atts)
            text = f"{user}\n{marker}".strip() if marker else user
            text = with_host_context(text, getattr(turn, "host_context", "") or "")
            messages.append({"role": "user", "content": text})
        messages.extend(clarification_messages(turn))
        produced = _att.describe_produced(getattr(turn, "output_attachments", None))
        if getattr(turn, "assistant", "") or produced:
            atext = f"{turn.assistant}\n{produced}".strip() if produced else turn.assistant
            if atext:
                messages.append({"role": "assistant", "content": atext})
    engine.session.messages = messages
    engine._expected_rewrite = "rewrite_from_turn"
    if hasattr(engine, "_last_relay_peer"):
        from alpi.session import relay_peer_from_host_context
        engine._last_relay_peer = relay_peer_from_host_context(
            getattr(kept[-1], "host_context", "") if kept else "",
        )
    engine.session.input_tokens = 0
    engine.session.output_tokens = 0
    engine.session.cost_usd = 0.0
    # The discarded branch's cache share must not pollute the surviving conversation's hit rate.
    engine.session.cached_input_tokens = 0
    engine.session.cache_measured_input_tokens = 0
    engine.session.last_ctx_tokens = 0


__all__ = ["register"]
