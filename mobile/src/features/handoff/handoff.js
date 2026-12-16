import { MARK_SIZES } from '../../../../common/agentMarks.mjs';
import { useSyncExternalStore } from 'react';

export const LIFT_TIMEOUT_MS = 700;
// A missed transition end must never leave the header mark hidden for the life of the screen.
export const LAND_TIMEOUT_MS = 1200;

let flight = null;
let liftTimer = null;
const listeners = new Set();

function set(next) {
  flight = next;
  for (const fn of listeners) fn();
}

function subscribe(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}

export const currentHandoff = () => flight;

export function beginHandoff({ name, shape, accent, from }) {
  clearTimeout(liftTimer);
  set({ name, shape, accent, from, to: null, motion: null, phase: 'lift' });
  liftTimer = setTimeout(() => {
    if (flight?.name === name && flight.phase === 'lift') set(null);
  }, LIFT_TIMEOUT_MS);
}

export function aimHandoff(name, to, motion) {
  if (flight?.name !== name || flight.phase !== 'lift' || !motion) return false;
  clearTimeout(liftTimer);
  set({ ...flight, to, motion, phase: 'open' });
  liftTimer = setTimeout(() => {
    if (flight?.name === name && flight.phase === 'open') landHandoff(name);
  }, LAND_TIMEOUT_MS);
  return true;
}

export function landHandoff(name) {
  if (flight?.name !== name || !flight.to) return;
  if (flight.phase === 'open' || flight.phase === 'back') set({ ...flight, phase: 'rest' });
}

export function reaimHandoff(name, to) {
  if (flight?.name !== name || flight.phase !== 'rest' || !to) return false;
  const at = flight.to;
  if (at && at.x === to.x && at.y === to.y && at.width === to.width && at.height === to.height) return true;
  set({ ...flight, to });
  return true;
}

export function flyBack(name, motion) {
  if (flight?.name !== name || flight.phase !== 'rest' || !motion) return false;
  set({ ...flight, motion, phase: 'back' });
  return true;
}

export function endHandoff(name) {
  if (name == null || flight?.name === name) {
    clearTimeout(liftTimer);
    set(null);
  }
}

export const flying = (f, name) => !!f && f.name === name && (f.phase === 'open' || f.phase === 'back');

export function useHandoff() {
  return useSyncExternalStore(subscribe, currentHandoff, currentHandoff);
}

export function useMarkAway(name) {
  const snap = () => flying(flight, name);
  return useSyncExternalStore(subscribe, snap, snap);
}

export function landingSize(to) {
  return Number.isFinite(to?.width) && to.width > 0 ? to.width : MARK_SIZES.list;
}

export function flightPath(from, to, fromSize, toSize) {
  const cx = from.x + from.width / 2;
  const cy = from.y + from.height / 2;
  return {
    left: cx - fromSize / 2,
    top: cy - fromSize / 2,
    dx: to.x + to.width / 2 - cx,
    dy: to.y + to.height / 2 - cy,
    scale: toSize / fromSize,
  };
}
