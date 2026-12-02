import { useCallback, useRef } from 'react';

import { useDebouncedCallback } from '../../hooks/useDebouncedCallback';

export const TURN_ECHO_MS = 2000;
const REFRESH_DELAY_MS = 400;

export function namesOpenSession(changedId, openId) {
  return !changedId || !openId || changedId === openId;
}

function echoesFinishedTurn(event, finished) {
  const changedId = event?.data?.id;
  return (
    !!finished &&
    !!changedId &&
    changedId === finished.sessionId &&
    event.data.in_flight !== true &&
    Date.now() - finished.at < TURN_ECHO_MS
  );
}

export function useSessionRefresh({ sessionId, refreshList, refreshSession }) {
  const dueRef = useRef(null);
  const finishedRef = useRef(null);

  const readDue = useDebouncedCallback(() => {
    const due = dueRef.current;
    dueRef.current = null;
    if (!due) return;
    refreshList();
    if (due.session) refreshSession();
  }, REFRESH_DELAY_MS);

  const request = useCallback((changedId) => {
    const due = dueRef.current;
    dueRef.current = {
      session: !!due?.session || namesOpenSession(changedId, sessionId),
      onlySession: due ? (due.onlySession && due.onlySession === changedId ? changedId : null) : changedId || null,
    };
    readDue();
  }, [sessionId, readDue]);

  const refresh = useCallback(() => request(null), [request]);

  const onSessionChanged = useCallback((event) => {
    if (echoesFinishedTurn(event, finishedRef.current)) return;
    request(event?.data?.id || null);
  }, [request]);

  // Call right before the reads a finished turn makes: they cover a session_changed already queued for that session and the one the daemon emits for its last save.
  const turnFinished = useCallback((finishedSessionId) => {
    finishedRef.current = finishedSessionId ? { sessionId: finishedSessionId, at: Date.now() } : null;
    if (finishedSessionId && dueRef.current?.onlySession === finishedSessionId) dueRef.current = null;
  }, []);

  return { refresh, onSessionChanged, turnFinished };
}
