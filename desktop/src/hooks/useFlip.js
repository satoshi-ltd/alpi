import { useEffect, useLayoutEffect, useRef } from "react";
import { SPRING_MS, springLinear } from "../../../common/springs.mjs";
import { layoutBox } from "../lib/layoutBox.js";

const SCROLL_QUIET_MS = 160;

const still = () => typeof window === "undefined" || typeof window.matchMedia !== "function" || window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function positions(root) {
  const out = new Map();
  for (const el of root.querySelectorAll("[data-flip]")) {
    const { top, left } = layoutBox(el, root);
    out.set(el.getAttribute("data-flip"), { el, top, left });
  }
  return out;
}

const order = (root) => Array.from(root.querySelectorAll("[data-flip]"), (el) => el.getAttribute("data-flip")).join("\n");

export default function useFlip(existing) {
  const own = useRef(null);
  const ref = existing ?? own;
  const last = useRef(null);
  const lastOrder = useRef(null);
  const scrolledAt = useRef(0);
  const refresh = useRef(0);

  useEffect(() => {
    const mark = (e) => {
      const root = ref.current;
      if (root && (e.target === document || root.contains(e.target) || e.target.contains?.(root))) scrolledAt.current = Date.now();
    };
    document.addEventListener("scroll", mark, { capture: true, passive: true });
    return () => {
      document.removeEventListener("scroll", mark, { capture: true });
      if (refresh.current) cancelAnimationFrame(refresh.current);
    };
  }, [ref]);

  useLayoutEffect(() => {
    const root = ref.current;
    if (!root) return;
    const keys = order(root);
    if (keys === lastOrder.current) {
      if (!refresh.current && typeof requestAnimationFrame === "function") {
        refresh.current = requestAnimationFrame(() => {
          refresh.current = 0;
          if (ref.current && order(ref.current) === lastOrder.current) last.current = positions(ref.current);
        });
      }
      return;
    }
    lastOrder.current = keys;
    const next = positions(root);
    const prev = last.current;
    last.current = next;
    if (!prev || still() || Date.now() - scrolledAt.current < SCROLL_QUIET_MS) return;
    const easing = springLinear("surface");
    for (const [key, { el, top, left }] of next) {
      if (typeof el.animate !== "function") continue;
      const was = prev.get(key);
      if (!was) {
        if (prev.size) el.animate([{ opacity: 0, transform: "scale(0.98)" }, { opacity: 1, transform: "none" }], { duration: SPRING_MS.surface, easing });
        continue;
      }
      const dx = was.left - left;
      const dy = was.top - top;
      if (Math.abs(dx) < 1 && Math.abs(dy) < 1) continue;
      el.animate([{ transform: `translate(${dx}px, ${dy}px)` }, { transform: "none" }], { duration: SPRING_MS.surface, easing });
    }
  });

  return ref;
}
