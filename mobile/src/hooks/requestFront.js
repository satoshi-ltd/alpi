import { useEffect, useSyncExternalStore } from 'react';

import { SHEET_EXIT_MS, UNMOUNT_BUFFER } from '../lib/springs';

const HANDOFF_MS = SHEET_EXIT_MS + UNMOUNT_BUFFER;
// A live approval has 60 s and a live question 300 s; a parked request waits a day.
const RANK = { approval: 1, clarification: 0 };

const wants = new Map();
const listeners = new Set();
let front = null;
let leaving = null;
let clearAt = 0;
let timer = null;

function show(domain) {
  front = domain;
  for (const fn of listeners) fn();
}

// iOS drops a Modal presented while another is still up or dismissing, so one request sheet shows at a time and the next waits for its exit.
function settle() {
  const next = [...wants].sort((a, b) => b[1] - a[1])[0]?.[0] ?? null;
  if (next === front) return;
  clearTimeout(timer);
  if (front) {
    leaving = front;
    clearAt = Date.now() + HANDOFF_MS;
    show(null);
  }
  if (!next) return;
  const wait = next === leaving ? 0 : clearAt - Date.now();
  if (wait > 0) timer = setTimeout(() => { clearAt = 0; settle(); }, Math.min(wait, HANDOFF_MS));
  else show(next);
}

function want(domain, rank) {
  if (rank === null) wants.delete(domain);
  else wants.set(domain, rank);
  settle();
}

const subscribe = (fn) => {
  listeners.add(fn);
  return () => listeners.delete(fn);
};

export function useRequestFront(domain, request) {
  const rank = request ? (request.parked ? 0 : 2) + (RANK[domain] ?? 0) : null;
  useEffect(() => { want(domain, rank); }, [domain, rank]);
  useEffect(() => () => want(domain, null), [domain]);
  return useSyncExternalStore(subscribe, () => front === domain);
}
