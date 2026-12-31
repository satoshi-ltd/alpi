import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import styles from "./DictationWave.module.css";

export const BAR_PX = 2;
export const GAP_PX = 3;
export const MAX_PX = 24;
export const SAMPLE_MS = 60;
export const LIMIT_S = 300;
export const WARN_S = 30;
const FALLBACK_BARS = 64;

const still = () => typeof window === "undefined" || typeof window.matchMedia !== "function" || window.matchMedia("(prefers-reduced-motion: reduce)").matches;

export function barCount(width) {
  return width > 0 ? Math.max(1, Math.floor((width + GAP_PX) / (BAR_PX + GAP_PX))) : FALLBACK_BARS;
}

export function barHeight(level) {
  return Math.max(BAR_PX, Math.round(Math.min(1, Math.max(0, level)) * MAX_PX));
}

export const ANNOUNCE = { preparing: "Downloading the speech model", starting: "Starting the microphone", listening: "Recording", transcribing: "Transcribing…" };

export function timeLeft(seconds, limit = LIMIT_S) {
  const left = limit - seconds;
  return left <= WARN_S ? `${Math.max(0, left)}s left` : null;
}

export const SLOW_MS = 5000;
const MAX_HISTORY = 600;

export default function DictationWave({ level, seconds = 0, state = "listening", progress = 0, compact = false }) {
  const box = useRef(null);
  const bars = useRef([]);
  const [count, setCount] = useState(FALLBACK_BARS);
  const [slow, setSlow] = useState(false);
  const reduced = still();
  const sampling = state === "listening";
  const working = state === "transcribing";

  useEffect(() => {
    const el = box.current;
    if (!el || typeof ResizeObserver === "undefined") return undefined;
    const ro = new ResizeObserver(([entry]) => setCount(barCount(entry.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    setSlow(false);
    if (!working) return undefined;
    const t = setTimeout(() => setSlow(true), SLOW_MS);
    return () => clearTimeout(t);
  }, [working]);

  // The recording outlives sampling and width changes: the newest bar always sits at the right end.
  const history = useRef([]);
  const paint = useCallback(() => {
    const h = history.current;
    for (let i = 0; i < count; i++) {
      const b = bars.current[i];
      if (b) b.style.height = barHeight(h[h.length - count + i] ?? 0) + "px";
    }
  }, [count]);

  useEffect(() => {
    if (state === "starting") history.current = [];
  }, [state]);

  useLayoutEffect(paint, [paint]);

  useEffect(() => {
    if (!sampling || reduced) return undefined;
    let frame = 0;
    let last = 0;
    let peak = 0;
    const tick = (now) => {
      peak = Math.max(peak, level?.current ?? 0);
      if (now - last >= SAMPLE_MS) {
        last = now;
        history.current.push(peak);
        if (history.current.length > MAX_HISTORY) history.current.splice(0, history.current.length - MAX_HISTORY);
        peak = 0;
        paint();
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [level, sampling, reduced, paint]);

  const clock = Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
  const left = sampling ? timeLeft(seconds) : null;
  const note = state === "preparing" ? `Downloading speech model · ${Math.round(progress * 100)}%` : working ? (slow ? "Still transcribing · " + clock + " of audio" : null) : left ?? (reduced ? clock : null);
  return (
    <div className={styles.wave} data-state={state} data-compact={compact || undefined}>
      <span className={styles.announce} role="status" aria-live="polite">{ANNOUNCE[state] ?? ""}</span>
      <span ref={box} className={styles.bars} aria-hidden="true" data-sweep={working || undefined} style={{ "--n": count }}>
        {Array.from({ length: count }, (_, i) => <span key={i} ref={(el) => { bars.current[i] = el; }} className={styles.bar} style={{ "--i": i }} />)}
      </span>
      {note ? <span className={"tnum " + styles.label} data-note="">{note}</span> : null}
    </div>
  );
}
