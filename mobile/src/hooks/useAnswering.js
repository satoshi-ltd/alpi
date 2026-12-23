import { useCallback, useRef, useState } from 'react';

import { NOT_SHOWN, justShown, shownRequest } from '../../../common/approval.mjs';

export function useJustShown(id) {
  const shown = useRef(NOT_SHOWN);
  shown.current = shownRequest(shown.current, id);
  return () => justShown(shown.current);
}

// Kept per request: another one can take the sheet while an answer is still on its way.
export function useAnswering(id) {
  const [sending, setSending] = useState([]);
  const [failure, setFailure] = useState(null);
  const refuse = useCallback((text) => setFailure({ id, text }), [id]);
  const start = useCallback(() => {
    setFailure((last) => (last?.id === id ? null : last));
    setSending((ids) => [...ids, id]);
    return () => setSending((ids) => ids.filter((other) => other !== id));
  }, [id]);
  return { busy: sending.includes(id), error: failure?.id === id ? failure.text : null, refuse, start };
}
