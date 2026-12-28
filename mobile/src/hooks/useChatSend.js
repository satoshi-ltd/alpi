import { useCallback, useEffect, useRef, useState } from 'react';

import { useEndpoint } from '../lib/EndpointContext';
import { describeError } from '../lib/rpc.js';
import { MAX_STREAMED_CHARS, MAX_TOOL_FIELD_CHARS, MAX_TURN_TOOLS } from '../features/chat/turnFrames';

let _seq = 0;
function nextRequestId() {
  _seq += 1;
  return `m-${Date.now().toString(36)}-${_seq.toString(36)}`;
}

// Watchdog: 15s without frames triggers sidecar replay (Tailscale "open socket, no bytes" case). Daemon heartbeat is 5s — 15s = 3 missed beats.
const STALL_THRESHOLD_MS = 15000;
const STALL_POLL_INTERVAL_MS = 2500;
const REPLAY_PAGE = 1000;
const REPLAY_MAX_PAGES = 200;

export { MAX_STREAMED_CHARS, MAX_TOOL_FIELD_CHARS, MAX_TURN_TOOLS };

function capped(current, more) {
  const next = current + (typeof more === 'string' ? more : '');
  return next.length > MAX_STREAMED_CHARS ? next.slice(0, MAX_STREAMED_CHARS) : next;
}

function clip(value, limit = MAX_TOOL_FIELD_CHARS) {
  return typeof value === 'string' && value.length > limit ? value.slice(0, limit) : value;
}

function clipArgs(args) {
  if (args == null || typeof args === 'string') return clip(args);
  try {
    return JSON.stringify(args).length > MAX_TOOL_FIELD_CHARS ? { truncated: true } : args;
  } catch {
    return { truncated: true };
  }
}

export function useChatSend({ profile, sessionId, onCompleted }) {
  const { call, callStream } = useEndpoint();
  const [pendingTurn, setPendingTurn] = useState(null);
  const turnRef = useRef(null);
  const handleRef = useRef(null);
  const requestIdRef = useRef(null);
  const activeRef = useRef(null);
  // assistant_delta arrives ~30-80/s; rAF buffer caps re-renders at ≤60Hz.
  const deltaBufRef = useRef('');
  const reasoningBufRef = useRef('');
  const rafRef = useRef(null);
  // Last frame timestamp (live or recovered) — watchdog pivot.
  const lastFrameAtRef = useRef(0);
  const watchdogTimerRef = useRef(null);
  const replayInFlightRef = useRef(false);

  const onCompletedRef = useRef(onCompleted);
  useEffect(() => {
    onCompletedRef.current = onCompleted;
  }, [onCompleted]);

  useEffect(
    () => () => {
      // detach() not cancel() — unmount must NOT interrupt long-running daemon tools.
      handleRef.current?.detach?.();
      if (rafRef.current) cancelAnimationFrame(rafRef.current);
      if (watchdogTimerRef.current) clearInterval(watchdogTimerRef.current);
    },
    [],
  );

  // turnRef leads the state: a continuation resumed after an await must read who owns the slot NOW, which a React updater argument cannot tell it.
  const writeTurn = useCallback((next) => {
    const value = typeof next === 'function' ? next(turnRef.current) : next;
    turnRef.current = value;
    setPendingTurn(value);
  }, []);

  const ownedTurn = useCallback((requestId) => {
    const cur = turnRef.current;
    return cur && cur.req === requestId ? cur : null;
  }, []);

  const settleTurn = useCallback(
    (requestId) => {
      if (ownedTurn(requestId)) writeTurn(null);
    },
    [ownedTurn, writeTurn],
  );

  const flushDeltas = useCallback(() => {
    rafRef.current = null;
    if (!turnRef.current) return;
    const chunk = deltaBufRef.current;
    const rchunk = reasoningBufRef.current;
    if (!chunk && !rchunk) return;
    deltaBufRef.current = '';
    reasoningBufRef.current = '';
    writeTurn((cur) => {
      const next = { ...cur };
      if (chunk) next.assistant = capped(cur.assistant ?? '', chunk);
      if (rchunk) next.reasoning = capped(cur.reasoning ?? '', rchunk);
      if (chunk) next.reasoningOpen = false;
      else if (rchunk) next.reasoningOpen = true;
      return next;
    });
  }, [writeTurn]);

  const cancel = useCallback(() => {
    const active = activeRef.current;
    handleRef.current?.cancel?.();
    handleRef.current = null;
    requestIdRef.current = null;
    activeRef.current = null;
    deltaBufRef.current = '';
    reasoningBufRef.current = '';
    if (rafRef.current) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (watchdogTimerRef.current) {
      clearInterval(watchdogTimerRef.current);
      watchdogTimerRef.current = null;
    }
    if (!active) return;
    writeTurn((cur) => (cur ? { ...cur, pending: false, cancelled: true } : cur));
    let ret;
    try {
      ret = onCompletedRef.current?.({
        ok: false,
        cancelled: true,
        sessionId: active.sessionId,
        userText: active.userText,
        baseline: active.baseline,
      });
    } catch { /* */ }
    Promise.resolve(ret).catch(() => {}).then(() => settleTurn(active.req));
  }, [settleTurn, writeTurn]);

  const send = useCallback(
    (text, options = {}) => {
      const trimmed = (text ?? '').trim();
      const attachments = options.attachments?.length ? options.attachments : null;
      if ((!trimmed && !attachments) || !profile) return null;
      handleRef.current?.cancel?.();
      deltaBufRef.current = '';
      reasoningBufRef.current = '';
      if (rafRef.current) {
        cancelAnimationFrame(rafRef.current);
        rafRef.current = null;
      }
      const requestId = nextRequestId();
      const baseline = options.baseline ?? null;
      requestIdRef.current = requestId;
      activeRef.current = { req: requestId, sessionId: sessionId ?? null, userText: trimmed, baseline };
      lastFrameAtRef.current = Date.now();
      if (watchdogTimerRef.current) clearInterval(watchdogTimerRef.current);
      writeTurn({
        req: requestId,
        baseline,
        at: Math.floor(Date.now() / 1000),
        user: trimmed,
        assistant: '',
        reasoning: '',
        tools: [],
        pending: true,
        attachments: attachments ?? undefined,
      });
      const params = {
        profile,
        text: trimmed,
        request_id: requestId,
      };
      if (sessionId) params.session_id = sessionId;
      if (options.model) params.model = options.model;
      if (attachments) {
        params.attachments = attachments.map((a) => ({ path: a.path, name: a.name, mime: a.mime }));
      }
      if (Number.isInteger(options.rewriteFromTurn)) {
        params.rewrite_from_turn = options.rewriteFromTurn;
      }

      // Daemon mints session_id for new threads — surface via onCompleted so caller pins it before next send.
      let streamSessionId = sessionId ?? null;

      const applyFrame = (frame, ts) => {
        const event = frame?.event;
        if (!event) return;
        lastFrameAtRef.current = Date.now();
        if (frame.session_id) {
          streamSessionId = frame.session_id;
          if (activeRef.current?.req === requestId) activeRef.current.sessionId = streamSessionId;
        }
        if (event === 'session_start') {
          writeTurn((cur) => ({ ...cur, sessionId: streamSessionId, runId: frame.run_id ?? cur.runId ?? null }));
          return;
        }
        if (event === 'assistant_delta') {
          deltaBufRef.current = capped(deltaBufRef.current, frame.text);
          if (rafRef.current == null) {
            rafRef.current = requestAnimationFrame(flushDeltas);
          }
        } else if (event === 'reasoning_delta') {
          reasoningBufRef.current = capped(reasoningBufRef.current, frame.text);
          if (rafRef.current == null) {
            rafRef.current = requestAnimationFrame(flushDeltas);
          }
        } else if (event === 'tool_start') {
          // Attach reasoning+prose since the last tool to THIS tool, then reset — that per-tool split is what renders the turn interleaved.
          const pendingProse = deltaBufRef.current;
          const pendingReasoning = reasoningBufRef.current;
          deltaBufRef.current = '';
          reasoningBufRef.current = '';
          writeTurn((cur) => {
            const tools = [...(cur.tools ?? [])];
            const existing = tools.findIndex((t) => t.tool_id === frame.tool_id);
            const segment = [cur.reasoning, pendingReasoning, cur.note, `${cur.assistant ?? ''}${pendingProse}`]
              .map((s) => (s ?? '').trim())
              .filter(Boolean)
              .join('\n\n');
            const next = {
              tool_id: frame.tool_id ?? frame.name,
              name: frame.name,
              args: clipArgs(frame.args ?? frame.preview),
              ok: null,
              at: Number.isFinite(frame.started_at) ? frame.started_at : Number.isFinite(ts) ? ts : Date.now() / 1000,
            };
            if (segment) next.reasoning = clip(segment, MAX_STREAMED_CHARS);
            if (existing >= 0) tools[existing] = { ...tools[existing], ...next };
            else if (tools.length < MAX_TURN_TOOLS) tools.push(next);
            return { ...cur, tools, reasoning: '', assistant: '', note: '', reasoningOpen: false };
          });
        } else if (event === 'tool_calls_pending') {
          const pendingProse = deltaBufRef.current;
          deltaBufRef.current = '';
          writeTurn((cur) => {
            const said = `${cur.assistant ?? ''}${pendingProse}`.trim();
            if (!said) return cur;
            return { ...cur, assistant: '', note: clip([cur.note, said].filter(Boolean).join('\n\n'), MAX_STREAMED_CHARS) };
          });
        } else if (event === 'tool_state') {
          writeTurn((cur) => {
            const tools = (cur.tools ?? []).map((t) =>
              t.tool_id === frame.tool_id
                ? { ...t, ok: frame.ok ?? t.ok, text: clip(frame.text) }
                : t,
            );
            return { ...cur, tools };
          });
        } else if (event === 'tool_end') {
          const endTs = Number.isFinite(ts) ? ts : Date.now() / 1000;
          writeTurn((cur) => {
            const tools = (cur.tools ?? []).map((t) =>
              t.tool_id === frame.tool_id
                ? {
                    ...t,
                    ok: frame.ok ?? true,
                    output: clip(frame.output),
                    duration_s: Number.isFinite(frame.duration_s) ? frame.duration_s : Math.max(0, endTs - (t.at ?? endTs)),
                  }
                : t,
            );
            return { ...cur, tools };
          });
        } else if (event === 'reasoning_done') {
          const pendingReasoning = reasoningBufRef.current;
          reasoningBufRef.current = '';
          const seconds = Number(frame.seconds);
          writeTurn((cur) => ({
            ...cur,
            reasoning: capped(cur.reasoning ?? '', pendingReasoning),
            reasoned_s: (cur.reasoned_s ?? 0) + (Number.isFinite(seconds) && seconds > 0 ? seconds : 0),
            reasoning_spans: [
              ...(cur.reasoning_spans ?? []).slice(-(MAX_TURN_TOOLS - 1)),
              { seconds: Number.isFinite(seconds) && seconds > 0 ? seconds : 0, before_tool: (cur.tools ?? []).length },
            ],
            reasoningOpen: false,
          }));
        } else if (event === 'reply') {
          deltaBufRef.current = '';
          reasoningBufRef.current = '';
          writeTurn((cur) => ({ ...cur, assistant: typeof frame.text === 'string' ? clip(frame.text, MAX_STREAMED_CHARS) : cur.assistant ?? '' }));
        }
      };

      // Rebuild pendingTurn from sidecar (host.chat.events_since seq=0). Reset state first — daemon returns the FULL turn, would double-apply over live-stream text otherwise.
      const tryRecoverFromSidecar = async () => {
        if (!streamSessionId || !profile) return false;
        try {
          const records = [];
          let after = 0;
          for (let page = 0; page < REPLAY_MAX_PAGES; page += 1) {
            const replay = await call('host.chat.events_since', {
              profile,
              session_id: streamSessionId,
              after_seq: after,
              limit: REPLAY_PAGE,
            });
            if (requestIdRef.current !== requestId) return false;
            const chunk = Array.isArray(replay?.events) ? replay.events : [];
            records.push(...chunk.filter(rec => !rec?.request_id || rec.request_id === handleRef.current?.requestId));
            if (chunk.length < REPLAY_PAGE) break;
            after = chunk.reduce((m, rec) => Math.max(m, Number(rec?.seq) || 0), after);
          }
          // Empty sidecar → bail, keep partial preview (don't wipe what live stream already showed).
          if (records.length === 0) return false;
          deltaBufRef.current = '';
          if (rafRef.current) {
            cancelAnimationFrame(rafRef.current);
            rafRef.current = null;
          }
          writeTurn((cur) => ({ ...cur, assistant: '', note: '', reasoning: '', reasoned_s: 0, reasoning_spans: [], reasoningOpen: false, tools: [], error: null }));
          let saveError = null;
          let sawDone = false;
          for (const rec of records) {
            const f = rec?.frame ?? rec;
            applyFrame(f, rec?.ts);
            if (f?.event === 'error' && f.code === 'save_failed') saveError = new Error(f.text);
            if (f?.event === 'done') sawDone = true;
          }
          flushDeltas();
          if (!sawDone && !saveError) return false;
          if (watchdogTimerRef.current) {
            clearInterval(watchdogTimerRef.current);
            watchdogTimerRef.current = null;
          }
          handleRef.current?.cancel?.();
          requestIdRef.current = null;
          if (activeRef.current?.req === requestId) activeRef.current = null;
          handleRef.current = null;
          writeTurn((cur) => ({ ...cur, pending: false, error: saveError?.message ?? null }));
          try {
            await onCompletedRef.current?.({
              ok: !saveError,
              ...(saveError ? { error: saveError } : {}),
              sessionId: streamSessionId,
              recovered: true,
              userText: trimmed,
              baseline,
            });
          } catch { /* */ }
          if (!saveError) settleTurn(requestId);
          return true;
        } catch {
          return false;
        }
      };

      watchdogTimerRef.current = setInterval(() => {
        if (requestIdRef.current !== requestId) return;
        if (replayInFlightRef.current) return;
        const silent = Date.now() - (lastFrameAtRef.current || 0);
        if (silent < STALL_THRESHOLD_MS) return;
        replayInFlightRef.current = true;
        tryRecoverFromSidecar()
          .then((recovered) => {
            if (recovered && watchdogTimerRef.current) {
              clearInterval(watchdogTimerRef.current);
              watchdogTimerRef.current = null;
            }
          })
          .finally(() => {
            replayInFlightRef.current = false;
            if (requestIdRef.current === requestId) lastFrameAtRef.current = Date.now();  // back off the watchdog after one attempt
          });
      }, STALL_POLL_INTERVAL_MS);

      const handle = callStream(params.method ?? 'host.chat.send', params, {
        cancelMethod: 'host.chat.cancel',
        // Daemon emit() in alpi/host/chat.py: tool_start | tool_state | tool_end | assistant_delta | reply | done | heartbeat | error | interrupted | reasoning_delta | reasoning_done | auto_compact | tool_calls_pending.
        onFrame: (frame) => {
          if (requestIdRef.current !== requestId) return;
          applyFrame(frame);
        },
        onDone: async () => {
          if (requestIdRef.current !== requestId) return;
          if (rafRef.current) {
            cancelAnimationFrame(rafRef.current);
            rafRef.current = null;
          }
          flushDeltas();
          if (watchdogTimerRef.current) {
            clearInterval(watchdogTimerRef.current);
            watchdogTimerRef.current = null;
          }
          requestIdRef.current = null;
          if (activeRef.current?.req === requestId) activeRef.current = null;
          handleRef.current = null;
          writeTurn((cur) => ({ ...cur, pending: false }));
          try {
            await onCompletedRef.current?.({
              ok: true,
              sessionId: streamSessionId,
              userText: trimmed,
              baseline,
            });
          } catch { /* */ }
          settleTurn(requestId);
        },
        onError: async (err) => {
          if (requestIdRef.current !== requestId) return;
          const recovered = err?.data?.code !== 'save_failed' && await tryRecoverFromSidecar();
          if (recovered || requestIdRef.current !== requestId) return;
          if (rafRef.current) {
            cancelAnimationFrame(rafRef.current);
            rafRef.current = null;
          }
          if (watchdogTimerRef.current) {
            clearInterval(watchdogTimerRef.current);
            watchdogTimerRef.current = null;
          }
          flushDeltas();
          requestIdRef.current = null;
          if (activeRef.current?.req === requestId) activeRef.current = null;
          handleRef.current = null;
          writeTurn((cur) => ({ ...cur, error: describeError(err), pending: false }));
          try {
            const ret = onCompletedRef.current?.({
              ok: false,
              error: err,
              sessionId: streamSessionId,
              userText: trimmed,
              baseline,
            });
            if (ret && typeof ret.then === 'function') ret.catch(() => {});
          } catch { /* */ }
        },
      });
      handleRef.current = handle;
      return requestId;
    },
    [call, callStream, profile, sessionId, flushDeltas, settleTurn, writeTurn],
  );

  const isSending = useCallback(() => !!turnRef.current?.pending, []);

  return {
    send,
    cancel,
    isSending,
    pendingTurn,
    isStreaming: !!pendingTurn?.pending,
  };
}
