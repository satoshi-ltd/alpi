import { useRef, useState } from "react";
import { LEGACY_EFFORTS, effortAt, effortLabel } from "../../../common/reasoningEfforts.mjs";
import styles from "./EffortSlider.module.css";

const STEP_KEYS = { ArrowRight: 1, ArrowLeft: -1 };

export default function EffortSlider({ value = "", levels = LEGACY_EFFORTS, accent = null, label = "Reasoning effort", flush = false, onChange }) {
  const trackRef = useRef(null);
  const [preview, setPreview] = useState(null);
  const shown = preview ?? value ?? "";
  const at = levels.indexOf(shown);
  const last = levels.length - 1;
  const ratio = (i) => (last > 0 ? i / last : 0);

  const stopAt = (clientX) => {
    const box = trackRef.current?.getBoundingClientRect();
    if (!box || box.width <= 0) return null;
    return effortAt((clientX - box.left) / box.width, levels);
  };
  const commit = (level) => {
    setPreview(null);
    if (level != null && level !== (value ?? "")) onChange?.(level);
  };
  const onKeyDown = (event) => {
    if (event.key === "Home" || event.key === "End") {
      event.preventDefault();
      event.stopPropagation();
      commit(levels[event.key === "Home" ? 0 : last]);
      return;
    }
    const step = STEP_KEYS[event.key];
    if (!step) return;
    event.preventDefault();
    event.stopPropagation();
    if (at < 0 && step < 0) return;
    commit(levels[Math.min(Math.max(at + step, 0), last)]);
  };

  return (
    <div className={`${styles.effort} ${flush ? styles.flush : ""}`.trim()}>
      <div className={styles.head}>
        <span className={styles.name}>{effortLabel(shown)}</span>
        {value ? (
          <button
            type="button"
            className={styles.reset}
            onClick={() => {
              commit("");
              trackRef.current?.focus();
            }}
          >
            Use default
          </button>
        ) : (
          <span className={styles.hint}>provider decides</span>
        )}
      </div>
      <div
        ref={trackRef}
        role="slider"
        tabIndex={0}
        aria-label={label}
        aria-valuemin={0}
        aria-valuemax={last}
        aria-valuenow={at < 0 ? undefined : at}
        aria-valuetext={effortLabel(shown)}
        className={styles.track}
        style={accent ? { "--c": accent } : undefined}
        onKeyDown={onKeyDown}
        onPointerDown={(event) => {
          if (event.button !== 0 || event.ctrlKey) return;
          event.currentTarget.setPointerCapture?.(event.pointerId);
          setPreview(stopAt(event.clientX));
        }}
        onPointerMove={(event) => {
          if (preview != null && event.buttons & 1) setPreview(stopAt(event.clientX) ?? preview);
        }}
        onPointerUp={(event) => {
          if (preview != null) commit(stopAt(event.clientX) ?? preview);
        }}
        onPointerCancel={() => setPreview(null)}
      >
        {at >= 0 && <span className={styles.fill} style={{ "--at": ratio(at) }} />}
        {levels.map((level, i) => (
          i === at ? null : <span key={level} className={`${styles.dot} ${at >= 0 && i < at ? styles.dotOn : ""}`} style={{ "--at": ratio(i) }} />
        ))}
        {at >= 0 && <span className={styles.thumb} style={{ "--at": ratio(at) }} />}
      </div>
    </div>
  );
}
