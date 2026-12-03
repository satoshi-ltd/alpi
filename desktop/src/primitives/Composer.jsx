import { useEffect, useId, useRef, useState } from "react";
import { Button, Fold, SendButton } from "./index.js";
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
  sendTitle = "Send (⌘↵)",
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
}) {
  const textareaRef = useRef(null);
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
        data-disabled={disabled || undefined}
        data-busy={busy || undefined}
        onMouseDown={focusOnBlankClick}
      >
        {topBar && <div className={styles.topBar}>{topBar}</div>}
        <div className={styles.line}>
        {leading && <div className={styles.leading}>{leading}</div>}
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
        <textarea
          ref={textareaRef}
          className={styles.input}
          placeholder={placeholder}
          value={value}
          onChange={(e) => onChange?.(e.target.value)}
          onKeyDown={handleKeyDown}
          onSelect={recomputeMentionContext}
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
        <div className={styles.row}>
          {leftActions}
          {onCancel ? (
            <SendButton
              variant="stop"
              canSend
              stopping={stopping}
              onClick={onCancel}
              title={stopping ? "Stopping…" : "Stop generating"}
            />
          ) : (
            <SendButton
              canSend={canSend && !disabled}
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
