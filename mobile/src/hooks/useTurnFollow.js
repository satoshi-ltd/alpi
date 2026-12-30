import { useCallback, useEffect, useMemo, useRef, useState } from 'react';

import { useEndpoint } from '../lib/EndpointContext';
import { applyTurnFrame, followedTurn } from '../features/chat/turnFrames';

const METHOD_NOT_FOUND = -32601;
const TURN_ERROR = -32003;
const RETRY_MS = 1500;
const RETRY_MAX_MS = 15000;
const POLL_MS = 1200;
const POLL_PAGE = 1000;
const PUBLISH_MS = 16;
const STALL_MS = 15000;
const STALL_CHECK_MS = 2500;
const POLL_ONLY_MS = 10 * 60 * 1000;

const pollOnly = new Map();

export function _resetFollowSupport() {
  pollOnly.clear();
}

function pollsOnly(endpointId) {
  const since = pollOnly.get(endpointId);
  if (since == null) return false;
  if (Date.now() - since < POLL_ONLY_MS) return true;
  pollOnly.delete(endpointId);
  return false;
}

export function useTurnFollow({ profile, sessionId, stub, active, onDone }) {
  const { endpoint, call, callStream } = useEndpoint();
  const [snapshot, setSnapshot] = useState(null);
  const requestRef = useRef(null);
  const onDoneRef = useRef(onDone);
  useEffect(() => {
    onDoneRef.current = onDone;
  }, [onDone]);
  const callRef = useRef(call);
  callRef.current = call;
  const streamRef = useRef(callStream);
  streamRef.current = callStream;
  const endpointId = endpoint?.id ?? null;
  const owner = useMemo(() => ({}), [profile, sessionId, endpointId]);
  const stubRef = useRef(stub);
  stubRef.current = stub;
  const turn = snapshot?.owner === owner ? snapshot.turn : null;
  const retained = !!stub && !!turn && !turn.pending && turn.at === stub.at && turn.user === stub.user
    && (active || (!!turn.error && !!turn.assistant?.trim()));

  useEffect(() => {
    requestRef.current = null;
    if (!active || retained || !profile || !sessionId || !endpointId) {
      if (!retained) setSnapshot(null);
      return undefined;
    }
    let cancelled = false;
    let current = followedTurn(null, sessionId);
    let lastSeq = 0;
    let done = false;
    let polling = pollsOnly(endpointId);
    let handle = null;
    let failures = 0;
    let generation = 0;
    let lastFrameAt = Date.now();
    let retryTimer = null;
    let pollTimer = null;
    let publishTimer = null;
    setSnapshot({ owner, turn: current });

    const publish = () => {
      publishTimer = null;
      if (!cancelled) setSnapshot({ owner, turn: current });
    };
    const schedule = () => {
      if (publishTimer == null) publishTimer = setTimeout(publish, PUBLISH_MS);
    };
    const finish = () => {
      if (done) return;
      done = true;
      requestRef.current = null;
      clearTimeout(publishTimer);
      current = { ...current, pending: false, user: stubRef.current?.user, at: stubRef.current?.at };
      publish();
      onDoneRef.current?.();
    };
    const absorb = (frame, ts) => {
      const seq = Number(frame?.seq) || 0;
      if (seq > lastSeq) lastSeq = seq;
      current = applyTurnFrame(current, frame, ts);
      schedule();
    };
    const restart = () => {
      current = followedTurn(null, sessionId);
      lastSeq = 0;
      schedule();
    };
    const backoff = () => Math.min(RETRY_MAX_MS, RETRY_MS * 2 ** Math.min(failures, 4));

    const poll = async () => {
      pollTimer = null;
      if (cancelled || done) return;
      let delay = POLL_MS;
      try {
        const res = await callRef.current('host.chat.events_since', { profile, session_id: sessionId, after_seq: lastSeq, limit: POLL_PAGE });
        if (cancelled) return;
        failures = 0;
        let records = Array.isArray(res?.events) ? res.events : [];
        const owner = records.find((rec) => rec?.request_id)?.request_id ?? null;
        if (owner && requestRef.current && owner !== requestRef.current) {
          restart();
          records = [];
          delay = 0;
        }
        if (owner) requestRef.current = owner;
        if (records.length >= POLL_PAGE) delay = 0;
        for (const rec of records) {
          const frame = rec?.frame ?? {};
          absorb({ ...frame, seq: rec?.seq }, rec?.ts);
          if (frame.event === 'done') finish();
        }
        if (!done && !records.length && res?.in_flight === false) finish();
      } catch {
        failures += 1;
        delay = backoff();
      }
      if (!cancelled && !done) pollTimer = setTimeout(poll, delay);
    };

    const retry = () => {
      if (cancelled || done || polling) return;
      retryTimer = setTimeout(follow, backoff());
      failures += 1;
    };

    function follow() {
      retryTimer = null;
      if (cancelled || done || polling) return;
      lastFrameAt = Date.now();
      const params = { profile, session_id: sessionId, after_seq: lastSeq };
      if (requestRef.current) params.turn_request_id = requestRef.current;
      generation += 1;
      const gen = generation;
      const mine = streamRef.current('host.chat.follow', params, {
        onFrame: (frame) => {
          if (cancelled || gen !== generation) return;
          lastFrameAt = Date.now();
          failures = 0;
          const event = frame?.event;
          if (event === 'heartbeat') return;
          if (event === 'follow_start') {
            const next = frame.request_id ?? null;
            if (requestRef.current && next !== requestRef.current) restart();
            requestRef.current = next;
            return;
          }
          if (event === 'follow_end') {
            const ended = handle;
            handle = null;
            generation += 1;
            ended?.detach?.();
            if (frame.in_flight) {
              requestRef.current = null;
              restart();
              onDoneRef.current?.();
              retry();
            } else {
              finish();
            }
            return;
          }
          absorb(frame, frame.ts);
        },
        onDone: (frame) => {
          if (gen !== generation) return;
          handle = null;
          generation += 1;
          if (cancelled) return;
          if (frame?.event === 'interrupted') {
            failures = 0;
            retry();
            return;
          }
          finish();
        },
        onError: (err) => {
          if (gen !== generation) return;
          handle = null;
          generation += 1;
          if (cancelled || done) return;
          if (err?.code === METHOD_NOT_FOUND) {
            pollOnly.set(endpointId, Date.now());
            polling = true;
            poll();
            return;
          }
          if (err?.code === TURN_ERROR) {
            const seq = Number(err?.data?.seq) || 0;
            if (seq > lastSeq) lastSeq = seq;
            current = { ...current, error: err.message || 'The turn failed' };
            if (err.data?.code === 'save_failed') {
              finish();
              return;
            }
            schedule();
            failures = 0;
            retry();
            return;
          }
          if (err?.transport !== true && Number.isInteger(err?.code)) {
            polling = true;
            poll();
            return;
          }
          retry();
        },
      });
      if (gen === generation) handle = mine;
    }

    const stallTimer = setInterval(() => {
      if (cancelled || done || polling || !handle) return;
      if (Date.now() - lastFrameAt < STALL_MS) return;
      const stale = handle;
      handle = null;
      generation += 1;
      stale.detach?.();
      follow();
    }, STALL_CHECK_MS);

    if (polling) poll();
    else follow();

    return () => {
      cancelled = true;
      clearInterval(stallTimer);
      clearTimeout(retryTimer);
      clearTimeout(pollTimer);
      clearTimeout(publishTimer);
      handle?.detach?.();
    };
  }, [active, profile, sessionId, endpointId, owner, retained]);

  const cancel = useCallback(() => {
    const requestId = requestRef.current;
    if (!requestId) return false;
    callRef.current('host.chat.cancel', { request_id: requestId }).catch(() => {});
    return true;
  }, []);

  const shown = useMemo(
    () => ((active && turn?.pending) || retained ? { ...turn, user: stub?.user ?? '', at: stub?.at, attachments: stub?.attachments } : null),
    [active, retained, turn, stub],
  );

  return { turn: shown, cancel };
}
