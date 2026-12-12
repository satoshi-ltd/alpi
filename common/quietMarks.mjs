import { TWIN_SHAPE } from "./shapes.mjs";

export const QUIET = Object.freeze({
  activity: Object.freeze({ state: "idle", own: false }),
  notifications: Object.freeze({ state: "done", own: false }),
  schedule: Object.freeze({ state: "idle", own: true }),
  unreachable: Object.freeze({ state: "offline", own: false }),
  loadFailed: Object.freeze({ state: "failed", own: false }),
});

export function quietMark(kind, owner = null) {
  const { state, own } = QUIET[kind];
  const mine = own && owner?.shape;
  return { shape: mine ? owner.shape : TWIN_SHAPE, color: mine ? owner.accent : undefined, state };
}
