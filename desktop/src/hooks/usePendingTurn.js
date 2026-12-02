import { useCallback, useMemo, useRef, useSyncExternalStore } from "react";
import { pendingTurnForView } from "../lib/pendingTurnForView.js";
import { storeNothing, storeSubscribe } from "../lib/turnsStore.js";

export function usePendingTurn(store, { view, activeProfileName, activeConnectionId }) {
  const read = useCallback(
    () => pendingTurnForView({ pendingTurns: store.get(), view, activeProfileName, activeConnectionId }),
    [store, view, activeProfileName, activeConnectionId],
  );
  return useSyncExternalStore(storeSubscribe(store), store ? read : storeNothing());
}

const FOREGROUND_FIELDS = ["requestId", "at", "sessionId", "profile", "connectionId"];
const FOREGROUND_FLAGS = ["error", "ended", "settling", "interrupted"];

export function useForegroundTurn(store, { view, activeProfileName, activeConnectionId }) {
  const last = useRef({ key: "", value: null });
  const read = useCallback(() => {
    const turn = pendingTurnForView({ pendingTurns: store.get(), view, activeProfileName, activeConnectionId });
    if (!turn) {
      last.current = { key: "", value: null };
      return null;
    }
    const key = JSON.stringify([...FOREGROUND_FIELDS.map((f) => turn[f] ?? null), ...FOREGROUND_FLAGS.map((f) => !!turn[f])]);
    if (last.current.key !== key) {
      const value = {};
      for (const f of FOREGROUND_FIELDS) value[f] = turn[f] ?? null;
      for (const f of FOREGROUND_FLAGS) value[f] = !!turn[f];
      last.current = { key, value };
    }
    return last.current.value;
  }, [store, view, activeProfileName, activeConnectionId]);
  return useSyncExternalStore(store.subscribe, read);
}

export function usePendingProfiles(store, activeConnectionId) {
  const read = useCallback(() => {
    const names = [];
    for (const t of Object.values(store.get())) {
      if ((t.connectionId ?? null) === activeConnectionId && !names.includes(t.profile)) names.push(t.profile);
    }
    return names.sort().join("\n");
  }, [store, activeConnectionId]);
  const key = useSyncExternalStore(store.subscribe, read);
  return useMemo(() => new Set(key ? key.split("\n") : []), [key]);
}
