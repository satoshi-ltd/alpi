import { useMemo, useState } from "react";
import { invoke } from "@tauri-apps/api/core";

import { Button, DialogFooter, Eyebrow, IconBtn, Modal, Textarea, Tip } from "../primitives/index.js";
import { SKIP_QUESTION, parkedNote } from "../../../common/approval.mjs";
import { AskHead, useAnswer, useRemaining } from "./ApprovalParts.jsx";
import { CheckIcon, EditIcon, XIcon } from "../primitives/icons.jsx";
import styles from "./ClarificationModal.module.css";
import { isComposing } from "../lib/composition.js";

const EMPTY_DRAFT = { otherText: "", otherMode: false, picked: [] };

function modeFor(current) {
  if (!current) return "single";
  if (current.multi) return "multi";
  if (!current.allow_other && current.choices?.length === 2) return "confirm";
  return "single";
}

export default function ClarificationModal({ requests, onResolved, onLater, profiles = [] }) {
  const current = requests[0] ?? null;
  const mode = modeFor(current);

  const id = current?.request_id ?? null;
  const { busy, err, refuse, answer } = useAnswer(id);
  const [drafts, setDrafts] = useState({});
  const { otherText, otherMode, picked } = drafts[id] ?? EMPTY_DRAFT;
  const edit = (change) => setDrafts((all) => {
    const draft = all[id] ?? EMPTY_DRAFT;
    return { ...all, [id]: { ...draft, ...change(draft) } };
  });
  const setOtherText = (text) => edit(() => ({ otherText: text }));
  const setOtherMode = (on) => edit(() => ({ otherMode: on }));

  const parked = !!current?.parked;
  const remaining = useRemaining(parked ? null : current?.deadline);

  const eyebrow = useMemo(() => {
    if (!current) return "";
    const tail = remaining !== null ? `auto-cancel in ${remaining}s` : null;
    return ["Question", tail].filter(Boolean).join(" · ");
  }, [current, remaining]);

  if (!current) return null;

  function respond(choice) {
    const text = (choice || "").trim();
    if (!text) {
      refuse("answer cannot be empty");
      return;
    }
    answer(async () => {
      const res = await invoke("clarification_respond", { requestId: id, choice: text });
      // Server-side validation can reject; keep the request and surface the reason so the user can retry.
      if (res && res.ok === false) refuse(res.reason || "request no longer pending");
      else onResolved?.(id, text);
    });
  }

  const skip = () => respond(SKIP_QUESTION);
  // A parked question keeps waiting, so leaving it answers nothing; leaving a live one cancels it.
  const cancel = parked ? () => { refuse(null); onLater?.(id); } : skip;

  function togglePick(label) {
    edit(({ picked: prev }) => ({ picked: prev.includes(label) ? prev.filter((p) => p !== label) : [...prev, label] }));
  }

  const asker = current.profile ? profiles.find((p) => p.name === current.profile) : null;
  const wait = parked ? (
    <>
      <Button variant="ghost" onClick={cancel} disabled={busy}>Decide later</Button>
      <Button variant="ghost" onClick={skip} disabled={busy}>Skip</Button>
    </>
  ) : null;

  return (
    <Modal open onClose={busy ? undefined : cancel} closeOnBackdrop={parked} width="var(--modal-md)" aria-label={current.question}>
      <div className={styles.head}>
        <div className={styles.headText}>
          {current.profile ? (
            <AskHead request={current} asker={asker} question />
          ) : null}
          <Eyebrow>{eyebrow}</Eyebrow>
          <div className={styles.question}>{current.question}</div>
          {parked ? <div className={styles.note}>{parkedNote(current)}</div> : null}
        </div>
        <Tip text="Close" side="down">
          <IconBtn aria-label="Close" onClick={cancel} disabled={busy}>
            <XIcon />
          </IconBtn>
        </Tip>
      </div>

      {mode === "multi" ? (
        <MultiBody choices={current.choices} picked={picked} onToggle={togglePick} busy={busy} />
      ) : mode === "confirm" ? null : (
        <SingleBody
          choices={current.choices}
          allowOther={current.allow_other}
          otherMode={otherMode}
          setOtherMode={setOtherMode}
          otherText={otherText}
          setOtherText={setOtherText}
          onPick={respond}
          busy={busy}
        />
      )}

      {err ? <div className={styles.error}>{err}</div> : null}

      {mode === "multi" ? (
        <DialogFooter
          leading={wait}
          primaryLabel={picked.length > 0 ? `Continue · ${picked.length}` : "Continue"}
          primaryDisabled={picked.length === 0}
          primaryLoading={busy}
          onPrimary={() => respond(JSON.stringify(picked))}
        />
      ) : mode === "confirm" ? (
        <DialogFooter
          leading={wait}
          onCancel={() => respond(current.choices[1].label)}
          cancelLabel={current.choices[1].label}
          primaryLabel={current.choices[0].label}
          primaryLoading={busy}
          onPrimary={() => respond(current.choices[0].label)}
        />
      ) : wait ? <DialogFooter leading={wait} /> : null}
    </Modal>
  );
}

function SingleBody({
  choices,
  allowOther,
  otherMode,
  setOtherMode,
  otherText,
  setOtherText,
  onPick,
  busy,
}) {
  return (
    <div className={styles.choices}>
      {choices.map((c) => (
        <button
          key={c.label}
          type="button"
          className={styles.row}
          onClick={() => onPick(c.label)}
          disabled={busy || otherMode}
        >
          <span className={styles.radio} />
          <span className={styles.rowLabel}>{c.label}</span>
        </button>
      ))}
      {allowOther && !otherMode ? (
        <button
          type="button"
          className={`${styles.row} ${styles.rowOther}`}
          onClick={() => setOtherMode(true)}
          disabled={busy}
        >
          <span className={styles.rowIcon}><EditIcon size={16} /></span>
          <span className={styles.rowLabelMuted}>Type your own…</span>
        </button>
      ) : null}
      {allowOther && otherMode ? (
        <div className={styles.otherBlock}>
          <Textarea
            value={otherText}
            onChange={(e) => setOtherText(e.target.value)}
            placeholder="Type your answer…"
            autoFocus
            rows={3}
            className={styles.otherInput}
            disabled={busy}
            onKeyDown={(e) => {
              if (isComposing(e)) return;
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                onPick(otherText);
              }
              if (e.key === "Escape") {
                e.preventDefault();
                e.stopPropagation();
                setOtherMode(false);
                setOtherText("");
              }
            }}
          />
          <div className={styles.otherActions}>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => { setOtherMode(false); setOtherText(""); }}
              disabled={busy}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              size="sm"
              onClick={() => onPick(otherText)}
              disabled={busy || !otherText.trim()}
            >
              Send
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}

function MultiBody({ choices, picked, onToggle, busy }) {
  return (
    <div className={styles.choices}>
      {choices.map((c) => {
        const checked = picked.includes(c.label);
        return (
          <button
            key={c.label}
            type="button"
            className={`${styles.row} ${checked ? styles.rowChecked : ""}`}
            onClick={() => onToggle(c.label)}
            disabled={busy}
          >
            <span className={`${styles.checkbox} ${checked ? styles.checkboxChecked : ""}`}>
              {checked ? <CheckIcon size={14} /> : null}
            </span>
            <span className={styles.rowLabel}>{c.label}</span>
          </button>
        );
      })}
    </div>
  );
}
