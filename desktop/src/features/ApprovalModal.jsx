import { useEffect, useId, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";

import { Button, Modal } from "../primitives/index.js";
import { useNotify } from "../primitives/Notification.jsx";
import { profileLabel } from "../lib/profile-display.js";
import { askTail, parkedNote, stopAsking } from "../../../common/approval.mjs";
import { toastFailed } from "../../../common/toastSpec.mjs";
import { AskHead, Reason, standingFor, useAnswer, useRemaining } from "./ApprovalParts.jsx";
import styles from "./ApprovalModal.module.css";

export default function ApprovalModal({ requests, onResolved, onLater, manages = true, profiles = [] }) {
  const notify = useNotify();
  const standingId = useId();
  const live = requests[0] ?? null;
  const last = useRef(live);
  if (live) last.current = live;
  const current = live ?? last.current;
  const answering = useAnswer(live?.request_id ?? null);
  const { err, refuse, answer } = answering;
  const busy = answering.busy || !live;
  const [outcome, setOutcome] = useState(null);
  const remaining = useRemaining(live && !live.parked ? live.deadline : null);

  useEffect(() => { setOutcome(null); }, [live?.request_id]);

  if (!current) return null;

  const choose = (choice) => answer(async () => {
    const id = current.request_id;
    setOutcome({ id, state: choice === "deny" ? "idle" : "done" });
    try {
      const res = await invoke("approval_respond", { requestId: id, choice });
      if (res && res.ok === false) {
        notify(toastFailed("That answer came too late", res.reason || "request no longer pending", { subject: current.profile }));
      }
    } catch (e) {
      setOutcome((shown) => (shown?.id === id ? null : shown));
      throw e;
    }
    onResolved?.(id, choice);
  });

  const { parked } = current;
  const asker = profiles.find((p) => p.name === current.profile);
  const deny = () => choose("deny");
  // A parked request keeps waiting, so leaving it answers nothing; leaving a live one denies it.
  const dismiss = parked ? () => { refuse(null); onLater?.(current.request_id); } : deny;
  const standing = standingFor(current, manages);

  return (
    <Modal
      open={!!live}
      onClose={busy ? undefined : dismiss}
      closeOnBackdrop={!!parked}
      width="var(--modal-md)"
      aria-label={parked ? `${profileLabel(current.profile ?? "")} ${askTail(current)}: allow this command?` : "Allow this command?"}
    >
      <div className={styles.body}>
        <AskHead
          request={current}
          asker={asker}
          state={outcome?.id === current.request_id ? outcome.state : "needs"}
          timing={remaining === null ? null : `denied in ${remaining} s`}
        />

        <div className={styles.what}>
          <pre className={styles.command}>{current.command}</pre>
          {current.cwd ? <div className={styles.cwd}>cwd <span className={styles.cwdPath}>{current.cwd}</span></div> : null}
        </div>

        <Reason pattern={current.pattern} />
        {parked ? <div className={styles.note}>{parkedNote(current)}</div> : null}

        <div className={styles.answers}>
          {parked ? <Button variant="ghost" className={styles.later} onClick={dismiss} disabled={busy}>Decide later</Button> : null}
          <Button variant="secondary" onClick={deny} disabled={busy}>Deny</Button>
          <Button variant="primary" onClick={() => choose("once")} disabled={busy}>{parked ? "Allow and run" : "Allow once"}</Button>
        </div>

        {standing.length ? (
          <div className={styles.standing} role="group" aria-labelledby={standingId}>
            <div id={standingId} className={styles.standingTitle}>{stopAsking(current.pattern, profileLabel(current.profile ?? ""))}</div>
            <div className={styles.standingRows}>
              {standing.map((option) => (
                <button key={option.value} type="button" className={styles.row} onClick={() => choose(option.value)} disabled={busy}>
                  <span className={styles.rowLabel}>{option.label}</span>
                  <span className={styles.rowHint}>{option.hint}</span>
                </button>
              ))}
            </div>
          </div>
        ) : null}

        {err ? <div className={styles.error}>{err}</div> : null}
      </div>
    </Modal>
  );
}
