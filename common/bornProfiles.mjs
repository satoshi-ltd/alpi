import { WAKE_ASK_MS } from "./markWake.mjs";

export const BORN_MS = WAKE_ASK_MS;

const at = new Map();

export function markBorn(name, now = Date.now()) {
  for (const [key, stamp] of at) if (now - stamp >= BORN_MS) at.delete(key);
  at.set(name, now);
}

export function isBorn(name, now = Date.now()) {
  const stamp = at.get(name);
  return stamp !== undefined && now - stamp < BORN_MS;
}

export function forgetBorn() {
  at.clear();
}
