import { useEffect, useState } from "react";
import { COMPOSER_LIGHT, composerLightTones } from "../../../common/composerLight.mjs";
import { radii } from "../../../common/tokens.mjs";
import { useReducedMotion } from "../lib/useBusyVisible.js";
import { useWindowFocus } from "../lib/windowFocus.js";
import styles from "./ComposerLight.module.css";

const RX = radii.sheet - COMPOSER_LIGHT.width / 2;
const ARC = `${COMPOSER_LIGHT.arc * 100} ${100 - COMPOSER_LIGHT.arc * 100}`;

function useLightPresence(light, instant) {
  const key = light ? `${light.kind}:${light.warm ? 1 : 0}` : "";
  const [held, setHeld] = useState(light);
  useEffect(() => {
    if (light) {
      setHeld(light);
      return undefined;
    }
    if (instant) {
      setHeld(null);
      return undefined;
    }
    const timer = setTimeout(() => setHeld(null), COMPOSER_LIGHT.exitMs);
    return () => clearTimeout(timer);
  }, [key, instant]);
  return { shown: light ?? (instant ? null : held), leaving: !light && !instant && !!held };
}

function Ring({ kind, still }) {
  const width = COMPOSER_LIGHT.width;
  const common = { x: 0, y: 0, width: "100%", height: "100%", rx: RX, ry: RX, pathLength: 100, fill: "none", strokeWidth: width };
  if (kind === "travel" && !still) {
    return (
      <>
        <rect {...common} className={styles.track} />
        <rect {...common} strokeWidth={width * 3} strokeDasharray={ARC} className={`${styles.arc} ${styles.arcGlow}`} />
        <rect {...common} strokeDasharray={ARC} className={styles.arc} />
      </>
    );
  }
  return <rect {...common} />;
}

function LightBody({ light, accent, leaving, still }) {
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const frame = requestAnimationFrame(() => setReady(true));
    return () => cancelAnimationFrame(frame);
  }, []);
  const lightTones = composerLightTones(accent, "light", light.warm);
  const darkTones = composerLightTones(accent, "dark", light.warm);
  const vars = {
    "--light-core-light": lightTones.core,
    "--light-wash-light": lightTones.wash,
    "--light-core-dark": darkTones.core,
    "--light-wash-dark": darkTones.wash,
    "--light-width": `${COMPOSER_LIGHT.width}px`,
    "--light-track": COMPOSER_LIGHT.track,
  };
  const kind = still && light.kind === "breathe" ? "steady" : light.kind;
  const visible = (ready || still) && !leaving;
  return (
    <span
      aria-hidden="true"
      data-composer-light={light.kind}
      data-warm={light.warm || undefined}
      data-leaving={leaving || undefined}
      data-still={still || undefined}
      className={`${styles.light} ${visible ? styles.visible : ""} ${still ? styles.still : ""}`}
      style={vars}
    >
      <span className={`${styles.inner} ${kind === "breathe" ? styles.breathe : ""}`}>
        <span className={styles.glow} />
        <svg className={styles.ring} focusable="false">
          <Ring kind={kind} still={still} />
        </svg>
      </span>
    </span>
  );
}

export default function ComposerLight({ light = null, accent = null }) {
  const reduced = useReducedMotion();
  const focused = useWindowFocus();
  const still = reduced || !focused;
  const { shown, leaving } = useLightPresence(light, still);
  if (!shown) return null;
  return <LightBody light={shown} accent={accent} leaving={leaving} still={still} />;
}
