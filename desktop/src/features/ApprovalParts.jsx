import { useEffect, useRef, useState } from "react";

import { Fold } from "../primitives/index.js";
import { NOT_SHOWN, askReason, askTail, clockAt, justShown, shownRequest, standingAnswers, standingCopy } from "../../../common/approval.mjs";
import { profileLabel } from "../lib/profile-display.js";
import styles from "./ApprovalParts.module.css";

export function useRemaining(deadline) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!deadline) return undefined;
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, [deadline]);
  return deadline ? Math.max(0, Math.round((deadline - now) / 1000)) : null;
}

// Everything is kept per request: another one can take the form while an answer is still on its way.
export function useAnswer(id) {
  const shown = useRef(NOT_SHOWN);
  shown.current = shownRequest(shown.current, id);
  const [sending, setSending] = useState([]);
  const [failure, setFailure] = useState(null);
  const busy = sending.includes(id);
  const refuse = (text) => setFailure({ id, text });

  async function answer(send) {
    if (busy || justShown(shown.current)) return;
    setFailure((last) => (last?.id === id ? null : last));
    setSending((ids) => [...ids, id]);
    try {
      await send();
    } catch (e) {
      refuse(String(e?.message || e));
    } finally {
      setSending((ids) => ids.filter((other) => other !== id));
    }
  }

  return { busy, err: failure?.id === id ? failure.text : null, refuse, answer };
}

export function standingFor(request, manages) {
  const profile = profileLabel(request.profile ?? "") || "this profile";
  return standingAnswers(request).map((answer) => standingCopy(answer, { profile, manages, listed: Array.isArray(request.grants) }));
}

export function AskHead({ request, asker, state = "needs", question = false, timing = null }) {
  const since = request.parked && request.askedAt ? `since ${clockAt(request.askedAt)}` : null;
  const right = request.parked ? since : timing;
  return (
    <div className={styles.head}>
      {request.profile ? (
        <>
          <Fold shape={asker?.shape} color={asker?.accent || undefined} state={state} seed={request.profile} size={28} />
          <span className={styles.name}>{profileLabel(request.profile)}</span>
        </>
      ) : null}
      <span className={styles.tail}>{askTail(request, question)}</span>
      {right ? <span className={`tnum ${styles.timing}`}>{right}</span> : null}
    </div>
  );
}

export function Reason({ pattern }) {
  const text = askReason(pattern);
  return text ? <div className={styles.reason}>{text}</div> : null;
}
