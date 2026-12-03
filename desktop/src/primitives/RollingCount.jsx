import { useEffect, useRef } from "react";
import Swap, { swapDir } from "./Swap.jsx";

export function RollingCount({ n, k = String(n), children }) {
  const last = useRef(n);
  useEffect(() => {
    last.current = n;
  });
  return <Swap k={k} dir={swapDir(last.current, n)}>{children ?? n}</Swap>;
}
