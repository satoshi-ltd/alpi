import { useCallback, useRef, useSyncExternalStore } from "react";
import { subscribeTts } from "../lib/tts.js";

export function useTtsKind(key) {
  const last = useRef(null);
  const subscribe = useCallback(
    (onChange) => subscribeTts((state) => {
      last.current = state ?? null;
      onChange();
    }),
    [],
  );
  const read = useCallback(() => (last.current?.key === key ? last.current.kind : null), [key]);
  return useSyncExternalStore(subscribe, read);
}
