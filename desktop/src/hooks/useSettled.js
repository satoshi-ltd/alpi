import { useEffect, useRef, useState } from "react";

export function useSettled(loading, resetKey = null) {
  const [settled, setSettled] = useState(false);
  const started = useRef(false);
  const key = useRef(resetKey);
  if (key.current !== resetKey) {
    key.current = resetKey;
    started.current = false;
    if (settled) setSettled(false);
  }
  useEffect(() => {
    if (loading) started.current = true;
    else if (started.current) setSettled(true);
  }, [loading, resetKey]);
  return settled;
}
