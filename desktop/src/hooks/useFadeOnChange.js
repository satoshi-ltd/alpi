import { useLayoutEffect, useRef } from "react";
import { SPRING_MS, springLinear } from "../../../common/springs.mjs";

const still = () => typeof window === "undefined" || typeof window.matchMedia !== "function" || window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// Not from zero: quick ⌘1–9 switching must never flash an empty pane.
export const FADE_FROM = 0.6;

export default function useFadeOnChange(key) {
  const ref = useRef(null);
  const last = useRef(key);
  useLayoutEffect(() => {
    if (last.current === key) return;
    last.current = key;
    const el = ref.current;
    if (!el || typeof el.animate !== "function" || still()) return;
    el.animate([{ opacity: FADE_FROM }, { opacity: 1 }], { duration: SPRING_MS.surface, easing: springLinear("surface") });
  }, [key]);
  return ref;
}
