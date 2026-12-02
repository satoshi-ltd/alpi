export function createTurnsStore() {
  const ref = { current: {} };
  const listeners = new Set();
  return {
    ref,
    get: () => ref.current,
    set(update) {
      const next = typeof update === "function" ? update(ref.current) : update;
      if (next === ref.current) return;
      ref.current = next;
      for (const fn of [...listeners]) fn();
    },
    subscribe(fn) {
      listeners.add(fn);
      return () => listeners.delete(fn);
    },
  };
}

const NO_STORE = () => () => {};
const NOTHING = () => null;

export function storeSubscribe(store) {
  return store ? store.subscribe : NO_STORE;
}

export function storeNothing() {
  return NOTHING;
}
