import { useEffect, useMemo, useRef, useState } from "react";
import { profileLabel } from "../lib/profile-display.js";
import { invoke } from "@tauri-apps/api/core";

import { DialogFooter, Fold, Icon, IconBtn, Modal, Tip } from "../primitives/index.js";
import { XIcon } from "../primitives/icons.jsx";
import styles from "./ApprovalModal.module.css";

const ALLOW_CHOICES = [
  { value: "once",    label: "Allow once",        hint: "just this invocation" },
  { value: "session", label: "Allow this session", hint: "remember until daemon restarts" },
  { value: "always",  label: "Always allow",       hint: "add to allowlist" },
];

// Closing the modal maps to "deny" — the safe default for an unattended caution/dangerous command.
export default function ApprovalModal({ requests, onResolved, profiles = [] }) {
  const live = requests[0] ?? null;
  const last = useRef(live);
  if (live) last.current = live;
  const current = live ?? last.current;
  const [busy, setBusy] = useState(false);
  const [outcome, setOutcome] = useState(null);
  const [err, setErr] = useState(null);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    setBusy(false);
    setErr(null);
    setOutcome(null);
  }, [live?.request_id]);

  useEffect(() => {
    if (!live?.deadline) return undefined;
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, [live?.deadline]);

  const remaining = current?.deadline
    ? Math.max(0, Math.round((current.deadline - now) / 1000))
    : null;

  const eyebrow = useMemo(() => {
    if (!current) return null;
    const severity = (current.severity || "caution").toLowerCase();
    const tail = remaining !== null ? `AUTO-DENY IN ${remaining}S` : null;
    return { severity, sevLabel: severity.toUpperCase(), tail };
  }, [current, remaining]);

  if (!current) return null;

  async function choose(choice) {
    if (busy) return;
    setBusy(true);
    setErr(null);
    setOutcome({ id: current.request_id, state: choice === "deny" ? "idle" : "done" });
    try {
      const res = await invoke("approval_respond", {
        requestId: current.request_id,
        choice,
      });
      if (res && res.ok === false) {
        setErr(res.reason || "request no longer pending");
      }
      onResolved?.(current.request_id, choice);
    } catch (e) {
      setErr(String(e?.message || e));
      setBusy(false);
      setOutcome(null);
    }
  }

  const asker = profiles.find((p) => p.name === current.profile);
  const deny = () => choose("deny");

  return (
    <Modal open={!!live} onClose={busy ? undefined : deny} closeOnBackdrop={false} width="var(--modal-md)" aria-label="Allow this command?">
      <div className={styles.head}>
        <div className={styles.headText}>
          <div className={styles.who}>
            {current.profile ? (
              <>
                <Fold shape={asker?.shape} color={asker?.accent || undefined} state={outcome?.id === current.request_id ? outcome.state : "needs"} seed={current.profile} />
                <span className={styles.profile}>{profileLabel(current.profile)}</span>
              </>
            ) : null}
            <span className={styles.surface}>wants to run a command</span>
            <span className={styles.dangerWrap} role="img" aria-label="needs your approval">
              <Icon name="triangle-alert" size="sm" color="var(--c-danger-text)" />
            </span>
          </div>
          {eyebrow.tail ? <div className={styles.deadline}>{eyebrow.tail.toLowerCase()}</div> : null}
          <div className={styles.title}>Allow this command?</div>
        </div>
        <Tip text="Close" side="down">
          <IconBtn aria-label="Close" onClick={deny} disabled={busy}>
            <XIcon />
          </IconBtn>
        </Tip>
      </div>

      <pre className={styles.command}>{current.command}</pre>
      {current.cwd ? <div className={styles.cwd}>cwd <span className={styles.cwdPath}>{current.cwd}</span></div> : null}

      <div className={styles.choices}>
        {ALLOW_CHOICES.map((c) => (
          <button
            key={c.value}
            type="button"
            className={styles.row}
            onClick={() => choose(c.value)}
            disabled={busy}
          >
            <div className={styles.rowLabel}>{c.label}</div>
            <div className={styles.rowHint}>{c.hint}</div>
          </button>
        ))}
      </div>

      {err ? <div className={styles.error}>{err}</div> : null}

      <DialogFooter primaryLabel="Deny" destructive primaryLoading={busy} onPrimary={deny} />
    </Modal>
  );
}
