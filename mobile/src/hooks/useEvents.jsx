import { createContext, useCallback, useContext, useEffect, useMemo, useRef } from 'react';
import { AppState } from 'react-native';

import { useEndpoint } from '../lib/EndpointContext';
import { endpointHost } from '../lib/endpoint';
import { STREAM_CONNECTED } from '../lib/streamEvents';

const EventsContext = createContext(null);

const RECONNECT_MIN_MS = 1000;
const RECONNECT_MAX_MS = 30000;
// Daemon pings every 25s — a stream silent past three pings is a half-dead link (Tailscale drop without RST), not a quiet daemon.
const STALE_STREAM_MS = 75000;
const WATCHDOG_TICK_MS = 20000;
const RESUME_STALE_MS = 30000;
// Must match HISTORY_MAX in alpi/host/events.py: the daemon clamps to it and tail-truncates, so asking for less discards recoverable events.
const BACKFILL_LIMIT = 500;
const HELD_MAX = 500;

const appIsActive = () => {
  const state = AppState?.currentState;
  return state == null || state === 'active';
};
const mustReachScreen = (payload) => /\.(request|resolved)$/.test(payload?.event ?? '');
const heldKey = (payload) => {
  const data = payload?.data ?? {};
  return [payload?.event, data.profile, data.wg_id, data.id, data.job_id, data.request_id].join('|');
};

export function EventsProvider({ children }) {
  const { endpoint, call, callStream } = useEndpoint();
  // Refs, not deps: the stream lives and dies with endpointKey alone, whatever identity call/callStream have.
  const callRef = useRef(call);
  callRef.current = call;
  const callStreamRef = useRef(callStream);
  callStreamRef.current = callStream;
  const endpointKey = endpoint ? `${endpoint.id}|${endpointHost(endpoint)}|${endpoint.token}` : null;
  const listenersRef = useRef(new Set());
  const backgroundListenersRef = useRef(new Set());
  const heldRef = useRef([]);
  const heldLostRef = useRef(false);
  const activeRef = useRef(appIsActive());
  // seq is the canonical backfill pivot; wall-clock `at` is informational only (NTP skew, suspend/resume).
  const lastSeqRef = useRef(0);
  const seenSeqsRef = useRef(new Set());

  const fanOut = useCallback((payload) => {
    const seq = typeof payload?.seq === 'number' ? payload.seq : null;
    if (seq !== null) {
      if (seenSeqsRef.current.has(seq)) return;
      seenSeqsRef.current.add(seq);
      // Cap at 1024 to bound memory while preserving live↔replay dedupe overlap.
      if (seenSeqsRef.current.size > 1024) {
        const arr = Array.from(seenSeqsRef.current);
        seenSeqsRef.current = new Set(arr.slice(arr.length - 512));
      }
      if (seq > lastSeqRef.current) lastSeqRef.current = seq;
    }
    if (payload.receivedAt == null) payload.receivedAt = Date.now();
    for (const fn of backgroundListenersRef.current) {
      try { fn(payload); } catch { /* */ }
    }
    if (!activeRef.current && appIsActive()) {
      activeRef.current = true;
      releaseHeldRef.current?.();
    }
    if (activeRef.current) {
      for (const fn of listenersRef.current) {
        try { fn(payload); } catch { /* */ }
      }
      return;
    }
    if (payload?.event === STREAM_CONNECTED) {
      heldLostRef.current = true;
      return;
    }
    const held = heldRef.current;
    held.push(payload);
    if (held.length <= HELD_MAX) return;
    const key = heldKey(payload);
    const twin = mustReachScreen(payload) ? -1 : held.findIndex((p, i) => i < held.length - 1 && heldKey(p) === key);
    if (twin !== -1) {
      held.splice(twin, 1);
      return;
    }
    const drop = held.findIndex((p) => !mustReachScreen(p));
    held.splice(drop === -1 ? 0 : drop, 1);
    heldLostRef.current = true;
  }, []);

  const releaseHeld = useCallback(() => {
    const held = heldRef.current;
    const lost = heldLostRef.current;
    heldRef.current = [];
    heldLostRef.current = false;
    const replay = lost ? [{ event: STREAM_CONNECTED, data: {}, at: Date.now() / 1000, seq: null }, ...held] : held;
    for (const payload of replay) {
      for (const fn of listenersRef.current) {
        try { fn(payload); } catch { /* */ }
      }
    }
  }, []);
  const releaseHeldRef = useRef(releaseHeld);
  releaseHeldRef.current = releaseHeld;

  useEffect(() => {
    if (!endpointKey) return undefined;
    // seq is per-daemon — endpoint swap invalidates the cursor.
    lastSeqRef.current = 0;
    seenSeqsRef.current = new Set();
    heldRef.current = [];
    heldLostRef.current = false;
    activeRef.current = appIsActive();
    let cancelled = false;
    let attempt = 0;
    let handle = null;
    let retryTimer = null;

    const scheduleRetry = () => {
      if (cancelled) return;
      const delay = Math.min(RECONNECT_MAX_MS, RECONNECT_MIN_MS * 2 ** Math.min(attempt, 5));
      attempt += 1;
      retryTimer = setTimeout(connect, delay);
    };

    const backfill = async () => {
      if (lastSeqRef.current <= 0) return;
      try {
        const res = await callRef.current('host.events.history', {
          after_seq: lastSeqRef.current,
          limit: BACKFILL_LIMIT,
        });
        // Stale-after-swap guard: post-await events belong to the old daemon's seq space; must not fanOut.
        if (cancelled) return;
        const items = res?.events ?? [];
        for (const it of items) {
          if (!it?.event) continue;
          fanOut({
            event: it.event,
            data: it.data ?? {},
            at: typeof it.at === 'number' ? it.at : Date.now() / 1000,
            seq: typeof it.seq === 'number' ? it.seq : null,
            receivedAt: 0,
          });
        }
        if (typeof res?.next_seq === 'number' && res.next_seq > lastSeqRef.current) {
          lastSeqRef.current = res.next_seq;
        }
      } catch { /* */ }
    };

    let lastFrameAt = Date.now();

    const connect = () => {
      if (cancelled) return;
      handle = callStreamRef.current(
        'host.events.subscribe',
        {},
        {
          onFrame: (frame) => {
            if (cancelled) return;
            lastFrameAt = Date.now();
            const event = frame?.event;
            if (!event) return;
            // `subscribed` handshake reply carries the daemon's seq cursor — anchor head on first connect, else backfill the gap.
            if (event === 'subscribed') {
              attempt = 0;
              const anchor = typeof frame.next_seq === 'number' ? frame.next_seq : 0;
              if (lastSeqRef.current === 0 && anchor > 0) {
                lastSeqRef.current = anchor;
              } else {
                backfill();
              }
              fanOut({ event: STREAM_CONNECTED, data: {}, at: Date.now() / 1000, seq: null });
              return;
            }
            // 'ping' is the daemon's stream keepalive — transport-level, never fans out.
            if (event === 'ping') return;
            if (event === 'done' || event === 'error' || event === 'interrupted') return;
            const at = typeof frame.at === 'number' ? frame.at : Date.now() / 1000;
            const seq = typeof frame.seq === 'number' ? frame.seq : null;
            fanOut({ event, data: frame.data ?? {}, at, seq });
          },
          onError: () => {
            if (cancelled) return;
            handle = null;
            scheduleRetry();
          },
          onDone: () => {
            if (cancelled) return;
            handle = null;
            scheduleRetry();
          },
        },
      );
    };

    const forceReconnect = () => {
      if (cancelled) return;
      lastFrameAt = Date.now();
      if (retryTimer) {
        clearTimeout(retryTimer);
        retryTimer = null;
      }
      handle?.cancel?.();
      handle = null;
      attempt = 0;
      connect();
    };

    const watchdog = setInterval(() => {
      if (cancelled || !handle) return;
      if (Date.now() - lastFrameAt > STALE_STREAM_MS) forceReconnect();
    }, WATCHDOG_TICK_MS);

    const appStateSub = AppState.addEventListener('change', (state) => {
      if (cancelled) return;
      const wasActive = activeRef.current;
      activeRef.current = state === 'active';
      if (state !== 'active') return;
      const reconnecting = Date.now() - lastFrameAt > RESUME_STALE_MS;
      if (reconnecting) heldLostRef.current = false;
      if (!wasActive) releaseHeld();
      // Resume from background: the OS may have killed the socket without an error — reconnect now instead of waiting out the watchdog.
      if (Date.now() - lastFrameAt > RESUME_STALE_MS) forceReconnect();
    });

    connect();

    return () => {
      cancelled = true;
      clearInterval(watchdog);
      appStateSub?.remove?.();
      if (retryTimer) clearTimeout(retryTimer);
      handle?.cancel?.();
    };
  }, [endpointKey, fanOut, releaseHeld]);

  const subscribe = useCallback((fn, { background = false } = {}) => {
    const set = background ? backgroundListenersRef.current : listenersRef.current;
    set.add(fn);
    return () => set.delete(fn);
  }, []);

  const value = useMemo(() => ({ subscribe }), [subscribe]);
  return (
    <EventsContext.Provider value={value}>{children}</EventsContext.Provider>
  );
}

export function useEvents() {
  return useContext(EventsContext) ?? { subscribe: () => () => {} };
}

// fnRef pattern lets callers pass inline arrows without re-subscribing every render.
export function useEventEffect(kinds, fn, { background = false } = {}) {
  const { subscribe } = useEvents();
  const list = Array.isArray(kinds) ? kinds : [kinds];
  const key = list.join(',');
  const fnRef = useRef(fn);
  useEffect(() => {
    fnRef.current = fn;
  }, [fn]);
  useEffect(() => {
    const unsub = subscribe((ev) => {
      if (list.includes(ev.event)) fnRef.current?.(ev);
    }, { background });
    return unsub;
  }, [subscribe, key, background]); // eslint-disable-line react-hooks/exhaustive-deps
}
