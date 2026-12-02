import {
  fetchFullSession,
  fetchSessionDetail,
  isDeltaBase,
  isSessionGone,
} from "./session-fetch.js";
import { loadCachedSession, saveCachedSession } from "./session-cache.js";

const TAIL_TURNS = 60;
const BACKFILL_CHUNK_TURNS = 100;
const RETRY_AFTER_FAILURE_MS = 5000;

const usable = (data, sessionId) => !!data && data.id === sessionId && Array.isArray(data.turns);
const offsetOf = (data) => (Number.isInteger(data?.turnsOffset) ? data.turnsOffset : 0);
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const SHOWN_WAIT_STEP_MS = 5;
const SHOWN_WAIT_STEPS = 50;

export function sessionFromSlice(res) {
  const data = { ...res.session, in_flight: res.inFlight };
  if (res.kind != null) data.kind = res.kind;
  if (res.totalTurns != null) {
    data.totalTurns = res.totalTurns;
    if (res.turnsOffset > 0) {
      data.turnsOffset = res.turnsOffset;
      data.partialTail = true;
    }
  }
  return data;
}

export function prependOlderTurns(prev, res) {
  if (!prev || !Array.isArray(prev.turns)) return { data: prev, action: "skip" };
  const prevOffset = Number.isInteger(prev.turnsOffset) ? prev.turnsOffset : 0;
  if (prevOffset <= 0) return { data: prev, action: "skip" };
  const chunk = Array.isArray(res.session?.turns) ? res.session.turns : [];
  if (res.totalTurns == null || (res.turnsOffset === 0 && chunk.length >= res.totalTurns)) {
    return { data: sessionFromSlice(res), action: "replace" };
  }
  if (res.totalTurns < prevOffset + prev.turns.length) {
    return { data: prev, action: "restart" };
  }
  if (res.turnsOffset + chunk.length !== prevOffset) return { data: prev, action: "skip" };
  const data = { ...prev, turns: [...chunk, ...prev.turns], totalTurns: res.totalTurns };
  if (res.turnsOffset > 0) {
    data.turnsOffset = res.turnsOffset;
  } else {
    delete data.turnsOffset;
    delete data.partialTail;
  }
  return { data, action: "applied" };
}

export function createSessionOpener({
  activeConnectionIdRef,
  sessionDataRef = null,
  setSessionData,
  setSessionSync,
  isChatSessionData,
  onGone,
  onNonChat,
  onError = null,
  fetchDetail = fetchSessionDetail,
  fetchFull = fetchFullSession,
  loadCached = loadCachedSession,
  saveCached = saveCachedSession,
}) {
  function open(profile, sessionId) {
    const connId = activeConnectionIdRef.current;
    let cancelled = false;
    const live = () => !cancelled && activeConnectionIdRef.current === connId;
    const sync = (s) => {
      if (live()) setSessionSync(s);
    };

    const cached = loadCached(connId, profile, sessionId);
    setSessionData(cached?.data ?? null);

    let base = null;
    async function prependChunk() {
      const shown = sessionDataRef?.current;
      const cur = usable(shown, sessionId) && !shown.displayOnly ? shown : base;
      if (!live() || !usable(cur, sessionId) || cur.displayOnly) return false;
      const offset = Number.isInteger(cur.turnsOffset) ? cur.turnsOffset : 0;
      if (offset <= 0) return false;
      const res = await fetchDetail(profile, sessionId, {
        beforeTurn: offset,
        maxTurns: BACKFILL_CHUNK_TURNS,
        connectionId: connId,
      });
      if (!live()) return false;
      const r = prependOlderTurns(cur, res);
      if (r.action === "restart") {
        const data = await fetchFull(profile, sessionId, { connectionId: connId });
        if (!live()) return false;
        saveCached(connId, profile, sessionId, data);
        setSessionData(data);
        base = data;
        return false;
      }
      if (r.action === "skip") return false;
      base = r.data;
      saveCached(connId, profile, sessionId, r.data, { persist: false });
      // Re-derive against the true prev so concurrent delta-appends at the tail are never clobbered.
      setSessionData((prev) => {
        const rr = prependOlderTurns(prev, res);
        return rr.action === "applied" || rr.action === "replace" ? rr.data : prev;
      });
      const left = Number.isInteger(r.data.turnsOffset) ? r.data.turnsOffset : 0;
      if (left <= 0) saveCached(connId, profile, sessionId, r.data);
      return left > 0;
    }

    let loading = null;
    let wantAll = false;
    let failedAt = 0;
    let again = false;
    const run = (all) => {
      if (all) wantAll = true;
      if (loading) {
        again = again || all;
        return loading;
      }
      if (Date.now() - failedAt < RETRY_AFTER_FAILURE_MS) return Promise.resolve();
      loading = drain().finally(() => {
        loading = null;
        if (!again) return;
        again = false;
        run(true);
      });
      return loading;
    };
    async function drain() {
      try {
        while ((await prependChunk()) && wantAll) await shownCaughtUp();
      } catch (e) {
        failedAt = Date.now();
        if (!live()) return;
        onError?.(e, connId, profile, sessionId);
        if (wantAll) setTimeout(() => { if (live()) run(true); }, RETRY_AFTER_FAILURE_MS);
      }
    }
    async function shownCaughtUp() {
      for (let i = 0; i < SHOWN_WAIT_STEPS; i += 1) {
        const shown = sessionDataRef?.current;
        if (!live() || !usable(shown, sessionId) || !base || offsetOf(shown) <= offsetOf(base)) return;
        await pause(SHOWN_WAIT_STEP_MS);
      }
    }

    (async () => {
      try {
        let data;
        if (cached?.data && isDeltaBase(cached.data) && cached.data.id === sessionId && cached.data.turns.length > 0) {
          sync({ phase: "refresh" });
          data = await fetchFull(profile, sessionId, { known: cached.data, connectionId: connId });
        } else {
          sync({ phase: "refresh" });
          const res = await fetchDetail(profile, sessionId, {
            tailTurns: TAIL_TURNS,
            connectionId: connId,
          });
          data = sessionFromSlice(res);
        }
        if (!live()) return;
        if (!isChatSessionData(data)) {
          sync(null);
          onNonChat?.(connId, profile, sessionId);
          return;
        }
        saveCached(connId, profile, sessionId, data);
        setSessionData(data);
        base = data;
        sync(null);
        if (wantAll) run(true);
      } catch (e) {
        sync(null);
        if (isSessionGone(e)) {
          if (live()) onGone?.(connId, profile, sessionId);
          return;
        }
        if (live()) onError?.(e, connId, profile, sessionId);
      }
    })();

    const cancel = () => {
      cancelled = true;
    };
    cancel.loadEarlier = () => run(false);
    cancel.loadAll = () => run(true);
    return cancel;
  }

  return { open };
}
