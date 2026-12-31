import { platformKeys } from "../lib/platform.js";
import { forwardRef, useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { Button, Fold, SendButton } from "./index.js";
import ComposerLight from "./ComposerLight.jsx";
import DictationText from "./DictationText.jsx";
import DictationWave from "./DictationWave.jsx";
import MorphIcon from "./MorphIcon.jsx";
import Tip from "./Tip.jsx";
import styles from "./Composer.module.css";
import { isComposing } from "../lib/composition.js";

export default function Composer({
  value,
  onChange,
  onSubmit,
  onCancel = null,
  stopping = false,
  disabled = false,
  busy = false,
  canSend = true,
  placeholder = "Send a message…",
  sendTitle = `Send (${platformKeys("⌘↵")})`,
  disabledTitle = "Type a message",
  leading = null,
  leftActions = null,
  focusOnOpen = null,
  mentions,
  mentionsAtStart = false,
  onMentionsOpen,
  accent = null,
  topBar = null,
  minHeight = null,
  reason = null,
  reasonAction = null,
  onReasonAction = null,
  dictation = null,
  light = null,
}) {
  const recording = !!dictation && dictation.state !== "idle";
  const dictState = dictation?.state ?? "idle";
  const spoken = recording && !!(dictation.live?.final || dictation.live?.open);
  const textareaRef = useRef(null);
  const stopRingRef = useRef(null);
  const wasRecording = useRef(false);
  const valueRef = useRef(value);
  valueRef.current = value;
  const beforeDictation = useRef("");
  const [landed, setLanded] = useState(null);
  useEffect(() => {
    if (dictState === "starting") beforeDictation.current = valueRef.current ?? "";
    if (dictState === "listening") stopRingRef.current?.focus();
    if (dictState === "idle" && wasRecording.current) {
      const el = textareaRef.current;
      const held = document.activeElement;
      const ours = !held || held === document.body || el?.closest("[data-composer]")?.contains(held);
      if (el && !el.disabled && ours) {
        el.focus();
        el.setSelectionRange?.(el.value.length, el.value.length);
      }
    }
    wasRecording.current = dictState !== "idle";
  }, [dictState]);
  useEffect(() => {
    if (disabled && recording) dictation.cancel?.();
  }, [disabled, recording, dictation]);
  const heard = dictation?.heard ?? 0;
  const lastHeard = useRef(heard);
  useEffect(() => {
    if (heard === lastHeard.current) return;
    lastHeard.current = heard;
    const range = landedRange(beforeDictation.current, valueRef.current ?? "");
    if (range) setLanded({ ...range, value: valueRef.current, n: heard });
  }, [heard]);
  useEffect(() => {
    if (!landed) return undefined;
    const t = setTimeout(() => setLanded(null), LANDED_MS);
    return () => clearTimeout(t);
  }, [landed]);
  const showLanded = landed && landed.value === value ? landed : null;
  const mirrorRef = useRef(null);
  // The mirror must wrap exactly like the field: same scrollbar gutter, same scroll offset.
  const alignMirror = () => {
    const m = mirrorRef.current;
    const ta = textareaRef.current;
    if (!m || !ta) return;
    m.style.paddingRight = `${Math.max(0, ta.offsetWidth - ta.clientWidth)}px`;
    m.scrollTop = ta.scrollTop;
  };
  useLayoutEffect(alignMirror);
  const popoverRef = useRef(null);
  const popoverId = useId();
  const composingRef = useRef(false);
  const [settled, setSettled] = useState(0);
  const [mentionState, setMentionState] = useState(null);
  const isMentionOpen = mentionState != null && mentionState.items.length > 0;
  const isPopoverShown = mentionState != null;
  useEffect(() => {
    if (isPopoverShown) onMentionsOpen?.();
  }, [isPopoverShown, onMentionsOpen]);
  const activeOptionId = isMentionOpen ? `${popoverId}-${mentionState.selected}` : undefined;

  useEffect(() => {
    if (!isMentionOpen) return;
    popoverRef.current?.querySelector('[aria-selected="true"]')?.scrollIntoView?.({ block: "nearest" });
  }, [isMentionOpen, mentionState?.selected]);

  useEffect(() => {
    composingRef.current = false;
    setSettled((n) => n + 1);
  }, [disabled]);

  useEffect(() => {
    if (focusOnOpen == null || disabled) return;
    const held = document.activeElement;
    if (held && held !== document.body && !held.closest("[inert]")) return;
    textareaRef.current?.focus({ preventScroll: true });
  }, [focusOnOpen, disabled]);

  useEffect(() => {
    const ta = textareaRef.current;
    if (!ta || composingRef.current) return;
    ta.style.height = "auto";
    const floor = minHeight || 0;
    const target = Math.min(220, Math.max(floor, ta.scrollHeight));
    ta.style.height = `${target}px`;
    ta.style.overflowY = ta.scrollHeight > 220 ? "auto" : "hidden";
  }, [value, minHeight, settled]);

  function recomputeMentionContext() {
    const ta = textareaRef.current;
    if (composingRef.current) return;
    if (!ta) return;
    const caret = ta.selectionStart ?? value.length;
    const found = getMentionContext(value, caret);
    const ctx = found && mentionsAtStart && value.slice(0, found.startIndex).trim() ? null : found;
    if (!ctx) {
      if (mentionState) setMentionState(null);
      return;
    }
    if (!mentions) {
      if (mentionState) setMentionState(null);
      return;
    }
    const q = ctx.query.toLowerCase();
    const items = q
      ? mentions.filter(
          (m) =>
            m.id.toLowerCase().includes(q) ||
            (m.hint || "").toLowerCase().includes(q),
        )
      : mentions;
    setMentionState((prev) => ({
      startIndex: ctx.startIndex,
      query: ctx.query,
      items,
      selected: prev && prev.selected < items.length ? prev.selected : 0,
    }));
  }

  useEffect(() => {
    recomputeMentionContext();
  }, [value, mentions, settled]);

  function selectMention(item) {
    if (item.status && item.status !== "on" && item.status !== "?") return;
    const ta = textareaRef.current;
    if (!ta || !mentionState) return;
    const caret = ta.selectionStart ?? value.length;
    const before = value.slice(0, mentionState.startIndex);
    const after = value.slice(caret);
    const inserted = `@${item.id} `;
    const next = `${before}${inserted}${after}`;
    onChange?.(next);
    setMentionState(null);
    const newCaret = before.length + inserted.length;
    requestAnimationFrame(() => {
      const cur = textareaRef.current;
      if (!cur) return;
      cur.focus();
      cur.selectionStart = cur.selectionEnd = newCaret;
    });
  }

  function handleKeyDown(e) {
    if (isComposing(e)) return;
    if (isMentionOpen) {
      if (e.key === "ArrowDown") {
        e.preventDefault();
        setMentionState((s) =>
          s
            ? { ...s, selected: (s.selected + 1) % s.items.length }
            : s,
        );
        return;
      }
      if (e.key === "ArrowUp") {
        e.preventDefault();
        setMentionState((s) =>
          s
            ? {
                ...s,
                selected:
                  (s.selected - 1 + s.items.length) % s.items.length,
              }
            : s,
        );
        return;
      }
      if (e.key === "Enter" || e.key === "Tab") {
        e.preventDefault();
        selectMention(mentionState.items[mentionState.selected]);
        return;
      }
      if (e.key === "Escape") {
        e.preventDefault();
        setMentionState(null);
        return;
      }
    }
    if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
      e.preventDefault();
      onSubmit?.();
    }
  }

  function focusOnBlankClick(e) {
    if (
      e.target.closest(
        'button, input, textarea, select, a, [role="button"], [data-no-focus]',
      )
    ) {
      return;
    }
    e.preventDefault();
    textareaRef.current?.focus();
  }

  return (
    <div className={styles.wrap}>
      <div
        className={styles.body}
        data-composer=""
        data-disabled={disabled || undefined}
        data-busy={busy || undefined}
        onMouseDown={focusOnBlankClick}
        onKeyDown={recording ? (e) => { if (e.key === "Escape") { e.preventDefault(); dictation.cancel(); } } : undefined}
      >
        <ComposerLight light={light} accent={accent} />
        {topBar && <div className={styles.topBar}>{topBar}</div>}
        <div className={styles.line}>
        {recording ? (
          <div className={styles.leading}>
            <DictationRing label={CANCEL_LABEL[dictation.state] ?? "Discard recording"} icon="x" onClick={dictation.cancel} />
          </div>
        ) : leading && <div className={styles.leading}>{leading}</div>}
        {isPopoverShown && (
          <div ref={popoverRef} id={popoverId} className={`anim-menu ${styles.mentionPopover}`} role="listbox">
            {mentionState.items.length === 0 && (
              <div className={styles.mentionEmpty} role="presentation">
                {mentions?.length === 0 ? "No peers yet. Add one in Connections." : `No peer matches @${mentionState.query}`}
              </div>
            )}
            {mentionState.items.map((item, i) => {
              const unverified =
                item.status && item.status !== "on" && item.status !== "?";
              return (
                <button
                  type="button"
                  key={item.id}
                  id={`${popoverId}-${i}`}
                  role="option"
                  aria-selected={i === mentionState.selected}
                  disabled={unverified}
                  title={
                    unverified
                      ? `@${item.id} hasn't accepted your invite yet`
                      : undefined
                  }
                  className={`${styles.mentionItem} ${
                    i === mentionState.selected
                      ? styles.mentionItemActive
                      : ""
                  } ${unverified ? styles.mentionItemDisabled : ""}`}
                  onMouseDown={(e) => {
                    e.preventDefault();
                    if (unverified) return;
                    selectMention(item);
                  }}
                >
                  <Fold
                    shape={item.shape}
                    color={item.accent && !unverified ? item.accent : undefined}
                  />
                  <span className={styles.mentionId}>{item.id}</span>
                  {item.hint && item.hint !== item.id && (
                    <span className={styles.mentionHint}>{item.hint}</span>
                  )}
                  {unverified && (
                    <span className={styles.mentionUnverified}>
                      pending
                    </span>
                  )}
                </button>
              );
            })}
          </div>
        )}
        {recording ? (
          <>
            {spoken ? <DictationText draft={value} live={dictation.live} /> : null}
            <DictationWave level={dictation.level} seconds={dictation.seconds} state={dictation.state} progress={dictation.progress} compact={spoken} />
          </>
        ) : null}
        <div className={styles.field} hidden={recording}>
        {showLanded ? (
          <div key={showLanded.n} ref={mirrorRef} className={`${styles.input} ${styles.mirror}`} aria-hidden="true" data-landed="">
            {value.slice(0, showLanded.start)}
            <mark className={styles.landed}>{value.slice(showLanded.start, showLanded.end)}</mark>
            {value.slice(showLanded.end)}
            {"\u200b"}
          </div>
        ) : null}
        <textarea
          ref={textareaRef}
          hidden={recording}
          className={styles.input}
          placeholder={placeholder}
          value={value}
          onChange={(e) => onChange?.(e.target.value)}
          onKeyDown={handleKeyDown}
          onSelect={recomputeMentionContext}
          onScroll={showLanded ? alignMirror : undefined}
          onCompositionStart={() => {
            composingRef.current = true;
            setMentionState(null);
          }}
          onCompositionEnd={() => {
            composingRef.current = false;
            setSettled((n) => n + 1);
          }}
          onBlur={() => {
            composingRef.current = false;
            setMentionState(null);
            setSettled((n) => n + 1);
          }}
          rows={1}
          disabled={disabled}
          aria-controls={isPopoverShown ? popoverId : undefined}
          aria-activedescendant={activeOptionId}
        />
        </div>
        <div className={styles.row}>
          {recording ? (
            <DictationRing
              ref={stopRingRef}
              label={STOP_LABEL[dictation.state]}
              icon={dictation.state === "listening" ? "square" : "spinner"}
              onClick={dictation.state === "listening" ? dictation.toggle : undefined}
              busy={dictation.state !== "listening"}
            />
          ) : (
            <>
              {leftActions}
              {dictation?.available ? <MicButton onClick={dictation.toggle} disabled={disabled} /> : null}
            </>
          )}
          {onCancel ? (
            <SendButton
              variant="stop"
              canSend
              stopping={stopping}
              onClick={onCancel}
              title={stopping ? "Stopping…" : "Stop generating"}
            />
          ) : dictState === "transcribing" ? null : (
            <SendButton
              canSend={canSend && !disabled && !recording}
              accent={accent}
              onClick={() => onSubmit?.()}
              title={canSend ? sendTitle : disabledTitle}
            />
          )}
        </div>
        </div>
        {reason && (
          <div className={styles.reason} role="status">
            <span className={styles.reasonText}>{reason}</span>
            {reasonAction && onReasonAction && (
              <Button variant="secondary" size="sm" onClick={onReasonAction}>
                {reasonAction}
              </Button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

export const LANDED_MS = 1300;
const CANCEL_LABEL = { transcribing: "Cancel transcription", preparing: "Cancel download" };
const STOP_LABEL = { listening: "Finish dictation", starting: "Starting…", preparing: "Downloading…", transcribing: "Transcribing…" };

export function landedRange(before, after) {
  const base = before.replace(/\s+$/, "");
  if (after === before || !after.startsWith(base) || after.length <= base.length) return null;
  const start = base.length + (after.slice(base.length).match(/^\s*/)?.[0].length ?? 0);
  return start < after.length ? { start, end: after.length } : null;
}

function getMentionContext(text, caret) {
  if (caret === 0) return null;
  for (let i = caret - 1; i >= 0; i--) {
    const ch = text[i];
    if (ch === "@") {
      if (i > 0 && !/\s/.test(text[i - 1])) return null;
      const query = text.slice(i + 1, caret);
      if (/\s/.test(query)) return null;
      return { startIndex: i, query };
    }
    if (/\s/.test(ch)) return null;
  }
  return null;
}


function MicButton({ onClick, disabled }) {
  return (
    <Tip text="Dictate" side="up">
      <button type="button" className={styles.mic} aria-label="Dictate" disabled={disabled} onClick={onClick}>
        <MorphIcon name="mic" size="md" />
      </button>
    </Tip>
  );
}

const DictationRing = forwardRef(function DictationRing({ label, icon, onClick, busy = false }, ref) {
  return (
    <Tip text={label} side="up">
      <button ref={ref} type="button" className={styles.ring} aria-label={label} aria-busy={busy || undefined} aria-disabled={busy || undefined} onClick={busy ? undefined : onClick}>
        <MorphIcon name={icon} size="md" />
      </button>
    </Tip>
  );
});
