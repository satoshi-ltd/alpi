import { useEffect, useState } from "react";
import { invoke } from "@tauri-apps/api/core";

import Button from "../primitives/Button.jsx";
import Textarea from "../primitives/Textarea.jsx";
import { Icon } from "../primitives/icons.jsx";
import Dropdown from "../primitives/Dropdown.jsx";
import { SKIP_QUESTION, stopAsking } from "../../../common/approval.mjs";
import { AskHead, Reason, standingFor, useAnswer, useRemaining } from "./ApprovalParts.jsx";
import styles from "./InlineRequest.module.css";
import { isComposing } from "../lib/composition.js";

function useResponder(command, request, onResolved, { keepOnReject }) {
  const id = request?.request_id ?? null;
  const { busy, err, refuse, answer } = useAnswer(id);
  const respond = (choice) => answer(async () => {
    const res = await invoke(command, { requestId: id, choice });
    if (res && res.ok === false) {
      refuse(res.reason || "request no longer pending");
      if (keepOnReject) return;
    }
    onResolved?.(id, choice);
  });
  return { busy, err, respond };
}

function escapeTo(action) {
  return (e) => {
    if (e.key !== "Escape" || e.defaultPrevented) return;
    // The menu renders in a portal and its events still bubble here: its Escape closes the menu and must not answer.
    if (!e.currentTarget.contains(e.target) || e.currentTarget.querySelector('[aria-expanded="true"]')) return;
    e.preventDefault();
    e.stopPropagation();
    action();
  };
}

export function InlineApproval({ request, onResolved, asker = null, manages = true }) {
  const { busy, err, respond } = useResponder("approval_respond", request, onResolved, { keepOnReject: false });
  const remaining = useRemaining(request?.deadline);
  if (!request) return null;
  const standing = standingFor(request, manages);
  return (
    <div
      role="group"
      aria-label="Allow this command?"
      className={styles.card}
      onKeyDown={escapeTo(() => respond("deny"))}
    >
      <AskHead request={request} asker={asker} timing={remaining === null ? null : `denied in ${remaining} s`} />
      <pre className={styles.command}>{request.command}</pre>
      {request.cwd ? <div className={styles.cwd}>cwd {request.cwd}</div> : null}
      <Reason pattern={request.pattern} />
      <div className={styles.actions}>
        <Button variant="secondary" size="sm" onClick={() => respond("deny")} disabled={busy}>Deny</Button>
        <Button variant="primary" size="sm" onClick={() => respond("once")} disabled={busy}>Allow once</Button>
        {standing.length ? (
          <Dropdown portal align="left" width={320} trigger={{ label: stopAsking(request.pattern) }} disabled={busy}>
            {({ close }) => standing.map((option) => (
              <Dropdown.Row key={option.value} caption={option.hint} onClick={() => { close(); respond(option.value); }}>{option.label}</Dropdown.Row>
            ))}
          </Dropdown>
        ) : null}
      </div>
      {err ? <div className={styles.error}>{err}</div> : null}
    </div>
  );
}

function modeFor(req) {
  if (req.multi) return "multi";
  if (!req.allow_other && req.choices?.length === 2) return "confirm";
  return "single";
}

export function InlineClarification({ request, onResolved }) {
  const { busy, err, respond } = useResponder("clarification_respond", request, onResolved, { keepOnReject: true });
  const remaining = useRemaining(request?.deadline);
  const [picked, setPicked] = useState([]);
  const [otherMode, setOtherMode] = useState(false);
  const [otherText, setOtherText] = useState("");
  useEffect(() => {
    setPicked([]);
    setOtherMode(false);
    setOtherText("");
  }, [request?.request_id]);
  if (!request) return null;
  const mode = modeFor(request);
  const choices = request.choices ?? [];
  const send = (text) => {
    const v = String(text || "").trim();
    if (v) respond(v);
  };
  const toggle = (label) => setPicked((prev) => (prev.includes(label) ? prev.filter((p) => p !== label) : [...prev, label]));

  return (
    <div
      role="group"
      aria-label={request.question}
      className={styles.card}
      onKeyDown={escapeTo(() => respond(SKIP_QUESTION))}
    >
      <div className={styles.head}>
        <Icon name="sparkle" size={14} className={styles.ask} />
        <span className={styles.title}>{request.question}</span>
        {remaining !== null && <span className={`tnum ${styles.countdown}`}>auto-cancel in {remaining}s</span>}
      </div>
      {mode === "confirm" ? (
        <div className={styles.actions}>
          <Button variant="secondary" size="sm" onClick={() => respond(choices[1].label)} disabled={busy}>{choices[1].label}</Button>
          <Button variant="primary" size="sm" onClick={() => respond(choices[0].label)} disabled={busy}>{choices[0].label}</Button>
        </div>
      ) : mode === "multi" ? (
        <>
          <div className={styles.choices}>
            {choices.map((c) => (
              <Button
                key={c.label}
                variant="secondary"
                size="sm"
                active={picked.includes(c.label)}
                aria-pressed={picked.includes(c.label)}
                onClick={() => toggle(c.label)}
                disabled={busy}
              >
                {c.label}
              </Button>
            ))}
          </div>
          <div className={styles.actions}>
            <Button variant="secondary" size="sm" onClick={() => respond(SKIP_QUESTION)} disabled={busy}>Skip</Button>
            <Button variant="primary" size="sm" onClick={() => respond(JSON.stringify(picked))} disabled={busy || picked.length === 0}>
              {picked.length > 0 ? `Continue · ${picked.length}` : "Continue"}
            </Button>
          </div>
        </>
      ) : (
        <>
          <div className={styles.choices}>
            {choices.map((c) => (
              <Button key={c.label} variant="secondary" size="sm" onClick={() => respond(c.label)} disabled={busy || otherMode} title={c.description || undefined}>
                {c.label}
              </Button>
            ))}
            {request.allow_other && !otherMode && (
              <Button variant="ghost" size="sm" onClick={() => setOtherMode(true)} disabled={busy}>Type your own…</Button>
            )}
          </div>
          {request.allow_other && otherMode && (
            <div className={styles.other}>
              <Textarea
                value={otherText}
                onChange={(e) => setOtherText(e.target.value)}
                placeholder="Type your answer…"
                autoFocus
                rows={2}
                disabled={busy}
                className={styles.otherInput}
                onKeyDown={(e) => {
                  if (isComposing(e)) return;
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    send(otherText);
                  }
                  if (e.key === "Escape") {
                    e.preventDefault();
                    e.stopPropagation();
                    setOtherMode(false);
                    setOtherText("");
                  }
                }}
              />
              <Button variant="primary" size="sm" onClick={() => send(otherText)} disabled={busy || !otherText.trim()}>Send</Button>
            </div>
          )}
        </>
      )}
      {err ? <div className={styles.error}>{err}</div> : null}
    </div>
  );
}
