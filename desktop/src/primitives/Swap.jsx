import { useEffect, useRef, useState } from "react";
import styles from "./Swap.module.css";

export const swapDir = (from, to) => (Number(to) < Number(from) ? -1 : 1);

export default function Swap({ k, dir = 1, className = "", children }) {
  const last = useRef(children);
  const [state, setState] = useState({ k, prev: null, dir, n: 0 });
  if (state.k !== k) setState({ k, prev: last.current, dir, n: state.n + 1 });
  useEffect(() => {
    last.current = children;
  });
  const prev = state.k === k ? state.prev : null;
  const settle = (e) => {
    if (e.target === e.currentTarget) setState((s) => (s.n === state.n ? { ...s, prev: null } : s));
  };
  return (
    <span className={`${styles.swap} ${className}`.trim()} data-swap={prev != null ? "" : undefined} style={{ "--swap-dir": state.dir }}>
      {prev != null ? (
        <span key={`out${state.n}`} className={styles.out} aria-hidden="true">{prev}</span>
      ) : null}
      <span key={`in${state.n}`} className={prev != null ? styles.in : styles.rest} onAnimationEnd={prev != null ? settle : undefined}>
        {children}
      </span>
    </span>
  );
}
