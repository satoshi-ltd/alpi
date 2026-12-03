import { useEffect, useRef, useState } from "react";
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

export const ANNOUNCE = { starting: "Starting the microphone", listening: "Recording", transcribing: "Transcribing…" };

export function timeLeft(seconds, limit = LIMIT_S) {
  const left = limit - seconds;
  return left <= WARN_S ? `${Math.max(0, left)}s left` : null;
}

export default function DictationWave({ level, seconds = 0, state = "listening" }) {
  const label = state === "transcribing" ? "Transcribing…" : null;
  const box = useRef(null);
  const bars = useRef([]);
  const [count, setCount] = useState(FALLBACK_BARS);
  const reduced = still();

  useEffect(() => {
    const el = box.current;
    if (!el || typeof ResizeObserver === "undefined") return undefined;
    const ro = new ResizeObserver(([entry]) => setCount(barCount(entry.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, [label]);

  useEffect(() => {
    if (label || reduced) return undefined;
    const history = new Array(count).fill(0);
    let frame = 0;
    let last = 0;
    let peak = 0;
    const tick = (now) => {
      peak = Math.max(peak, level?.current ?? 0);
      if (now - last >= SAMPLE_MS) {
        last = now;
        history.shift();
        history.push(peak);
        peak = 0;
        for (let i = 0; i < count; i++) {
          const b = bars.current[i];
          if (b) b.style.height = barHeight(history[i]) + "px";
        }
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [level, label, count, reduced]);

  const clock = Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
  const left = state === "listening" ? timeLeft(seconds) : null;
  return (
    <div className={styles.wave}>
      <span className={styles.announce} role="status" aria-live="polite">{ANNOUNCE[state] ?? ""}</span>
      {label ? (
        <span className={styles.label}>{label}</span>
      ) : (
        <>
          <span ref={box} className={styles.bars} aria-hidden="true">
            {Array.from({ length: count }, (_, i) => <span key={i} ref={(el) => { bars.current[i] = el; }} className={styles.bar} />)}
          </span>
          {left ? <span className={"tnum " + styles.label}>{left}</span> : reduced ? <span className={"tnum " + styles.label} aria-hidden="true">{clock}</span> : null}
        </>
      )}
    </div>
  );
}
