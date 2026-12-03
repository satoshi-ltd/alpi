import { useLayoutEffect, useRef, useState } from "react";
import styles from "./GlideFill.module.css";
import { layoutBox } from "../lib/layoutBox.js";

const HIDDEN = { top: 0, left: 0, width: 0, height: 0, shown: false, moves: 0, jump: true, axis: "y", far: false };


export default function GlideFill({ selector = '[aria-current="page"]' }) {
  const ref = useRef(null);
  const [box, setBox] = useState(HIDDEN);

  useLayoutEffect(() => {
    const group = ref.current?.parentElement;
    if (!group) return undefined;
    group.setAttribute("data-glide-group", "");
    let marked = null;
    const mark = (el) => {
      if (marked === el) return;
      marked?.removeAttribute("data-glide-on");
      el?.setAttribute("data-glide-on", "");
      marked = el;
    };
    const place = () => {
      const el = group.querySelector(selector);
      mark(el);
      setBox((prev) => {
        if (!el) return prev.shown ? { ...prev, shown: false } : prev;
        const next = layoutBox(el, group);
        const same = prev.shown && ["top", "left", "width", "height"].every((k) => Math.abs(prev[k] - next[k]) < 0.5);
        if (same) return prev;
        const dx = Math.abs(prev.left - next.left);
        const dy = Math.abs(prev.top - next.top);
        const moved = prev.shown && dx + dy >= 1;
        if (!moved) return { ...next, shown: true, jump: !prev.shown, moves: prev.moves, axis: prev.axis, far: prev.far };
        const axis = dx > dy ? "x" : "y";
        // Only a move past the neighbouring item stretches; a one-step move just glides.
        const far = axis === "x" ? dx > next.width * 1.5 : dy > next.height * 1.5;
        return { ...next, shown: true, jump: false, moves: prev.moves + 1, axis, far };
      });
    };
    place();
    const mo = typeof MutationObserver === "undefined" ? null : new MutationObserver(place);
    mo?.observe(group, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ["aria-current", "aria-selected", "hidden", "class"] });
    const ro = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(place);
    ro?.observe(group);
    return () => {
      mo?.disconnect();
      ro?.disconnect();
      mark(null);
      group.removeAttribute("data-glide-group");
    };
  }, [selector]);

  return (
    <span
      ref={ref}
      aria-hidden="true"
      data-glide-fill=""
      data-jump={box.jump || undefined}
      className={styles.fill}
      style={{
        transform: `translate(${box.left}px, ${box.top}px)`,
        width: box.width,
        height: box.height,
        opacity: box.shown ? 1 : 0,
      }}
    >
      <span key={box.moves} className={box.moves && box.far ? styles.stretch : styles.still} data-axis={box.axis} />
    </span>
  );
}
