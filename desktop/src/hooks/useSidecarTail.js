import { useEffect, useMemo, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { safeUnlisten } from "../lib/tauri-listen.js";
import { reconstructFromEvents } from "../lib/reconstructTurn.js";

const TAIL_POLL_MS = 1200;
const FOLLOW_RETRY_MS = 1500;
const PUBLISH_MS = 48;
const POLL_ONLY_MS = 10 * 60 * 1000;
const METHOD_NOT_FOUND = -32601;

const pollOnly = new Map();

export function _resetFollowSupport() {
  pollOnly.clear();
}

function pollsOnly(connKey) {
  const since = pollOnly.get(connKey);
  if (since == null) return false;
  if (Date.now() - since < POLL_ONLY_MS) return true;
  pollOnly.delete(connKey);
  return false;
}

export function useSidecarTail({ profile, sessionId, connectionId = null, stub, active, onDone }) {
  const owner = useMemo(() => ({}), [profile, sessionId, connectionId, stub?.at, stub?.user]);
  const [snapshot, setSnapshot] = useState(null);
  const onDoneRef = useRef(onDone);
  useEffect(() => { onDoneRef.current = onDone; }, [onDone]);

  useEffect(() => {
    if (!active || !profile || !sessionId) {
      setSnapshot((prev) => prev?.owner === owner && prev.turn.sawDone && prev.turn.error && prev.turn.assistant?.trim() ? prev : null);
      return undefined;
    }
    setSnapshot(null);
    const connKey = connectionId || "local";
    let cancelled = false;
    let events = [];
    let lastSeq = 0;
    let requestId = null;
    let done = false;
    let polling = pollsOnly(connKey);
    let followId = null;
    let unlisten = null;
    let retryTimer = null;
    let pollTimer = null;
    let publishTimer = null;

    const publish = () => {
      publishTimer = null;
      if (cancelled) return;
      setSnapshot({ owner, turn: { ...reconstructFromEvents(events), requestId, sawDone: done } });
    };
    const schedule = () => {
      if (publishTimer == null) publishTimer = setTimeout(publish, PUBLISH_MS);
    };
    const finish = () => {
      if (done) return;
      done = true;
      clearTimeout(publishTimer);
      publish();
      onDoneRef.current?.();
    };
    const absorb = (records) => {
      if (!records.length) return;
      for (const rec of records) {
        events.push(rec);
        lastSeq = Math.max(lastSeq, Number(rec.seq) || 0);
      }
      schedule();
      if (records.some((rec) => rec.frame?.event === "done")) finish();
    };

    const poll = async () => {
      pollTimer = null;
      if (cancelled || done) return;
      try {
        const res = await invoke("chat_events_since", { profile, sessionId, afterSeq: lastSeq, connectionId });
        if (cancelled) return;
        let records = res?.exists && Array.isArray(res.events) ? res.events : [];
        const owner = records.find((rec) => rec.request_id)?.request_id;
        let again = TAIL_POLL_MS;
        if (owner && owner !== requestId) {
          if (requestId) {
            events = [];
            lastSeq = 0;
            records = [];
            again = 0;
          }
          requestId = owner;
          schedule();
        }
        absorb(records);
        if (!done && !records.length && again && res?.in_flight === false) finish();
        if (!cancelled && !done) pollTimer = setTimeout(poll, again);
        return;
      } catch {}
      if (!cancelled && !done) pollTimer = setTimeout(poll, TAIL_POLL_MS);
    };

    const follow = () => {
      retryTimer = null;
      if (cancelled || done || polling) return;
      const mine = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`;
      followId = mine;
      Promise.resolve(invoke("chat_follow_stream", { followId: mine, profile, sessionId, afterSeq: lastSeq, turnRequestId: requestId, connectionId }))
        .catch(() => {
          if (cancelled || followId !== mine) return;
          followId = null;
          retryTimer = setTimeout(follow, FOLLOW_RETRY_MS);
        });
    };

    const onFollow = (event) => {
      const payload = event?.payload;
      if (cancelled || !payload || payload.follow_id !== followId) return;
      if (payload.end) {
        followId = null;
        if (!done && !polling) retryTimer = setTimeout(follow, FOLLOW_RETRY_MS);
        return;
      }
      const frame = payload.frame ?? {};
      if (frame.error) {
        if (frame.error.code === METHOD_NOT_FOUND) pollOnly.set(connKey, Date.now());
        polling = true;
        poll();
        return;
      }
      if (frame.event === "heartbeat") return;
      if (frame.event === "follow_start") {
        const next = frame.request_id ?? null;
        if (requestId && next !== requestId) {
          events = [];
          lastSeq = 0;
        }
        requestId = next;
        schedule();
        return;
      }
      if (frame.event === "follow_end") {
        if (!frame.in_flight) {
          finish();
          return;
        }
        events = [];
        lastSeq = 0;
        requestId = null;
        schedule();
        onDoneRef.current?.();
        return;
      }
      absorb([{ seq: frame.seq, ts: frame.ts, frame }]);
    };

    if (polling) {
      poll();
    } else {
      Promise.resolve()
        .then(() => listen("chat-follow", onFollow))
        .then((fn) => {
          if (cancelled) {
            safeUnlisten(fn);
            return;
          }
          unlisten = fn;
          follow();
        })
        .catch(() => {
          if (cancelled) return;
          polling = true;
          poll();
        });
    }

    return () => {
      cancelled = true;
      if (retryTimer) clearTimeout(retryTimer);
      if (pollTimer) clearTimeout(pollTimer);
      if (publishTimer) clearTimeout(publishTimer);
      if (followId) Promise.resolve(invoke("chat_follow_stop", { followId })).catch(() => {});
      if (unlisten) safeUnlisten(unlisten);
    };
  }, [profile, sessionId, connectionId, active, owner]);

  return snapshot?.owner === owner ? snapshot.turn : null;
}
