import { useSyncExternalStore } from 'react';

let state = { enabled: false, locked: false, covered: false, coverColor: '#000' };
const listeners = new Set();

export function setLockState(patch) {
  const next = { ...state, ...patch };
  if (Object.keys(next).every((k) => next[k] === state[k])) return;
  state = next;
  for (const fn of listeners) fn();
}

export function getLockState() {
  return state;
}

function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export function useLockState() {
  return useSyncExternalStore(subscribe, getLockState, getLockState);
}

export function useAppHidden() {
  const s = useLockState();
  return s.locked || s.covered;
}

export function useAppLocked() {
  return useLockState().locked;
}
