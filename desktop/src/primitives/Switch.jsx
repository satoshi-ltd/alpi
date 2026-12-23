import { useEffect, useRef, useState } from "react";
import styles from "./Switch.module.css";

export default function Switch({ on = false, label, disabled = false, onChange }) {
  const [shown, setShown] = useState(!!on);
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);
  const onRef = useRef(on);
  onRef.current = on;
  useEffect(() => { setShown(!!on); }, [on]);

  async function flip() {
    if (busyRef.current) return;
    const next = !shown;
    busyRef.current = true;
    setBusy(true);
    setShown(next);
    try {
      if ((await onChange?.(next)) === false) setShown(!!onRef.current);
    } catch {
      setShown(!!onRef.current);
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }

  return (
    <button
      type="button"
      role="switch"
      aria-checked={shown}
      aria-label={label}
      aria-busy={busy || undefined}
      disabled={disabled}
      className={styles.switch}
      onClick={flip}
    >
      <span className={styles.thumb} />
    </button>
  );
}
