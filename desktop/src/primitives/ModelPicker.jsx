import Button from "./Button.jsx";
import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";

import { useDismissOnOutside } from "../hooks/useDismissOnOutside.js";
import { navigateMenu } from "../lib/menuNavigation.js";
import { I } from "./icons.jsx";
import Tip from "./Tip.jsx";
import { fmtTok } from "../lib/format.js";
import { CHATGPT_USAGE_URL, modelLabel, modelProvider } from "../lib/modelLabel.js";
import { openExternal } from "../lib/openExternal.js";
import ActionLink from "./ActionLink.jsx";
import { layoutBox } from "../lib/layoutBox.js";
import useExit from "../hooks/useExit.js";
import styles from "./ModelPicker.module.css";
import { LEGACY_EFFORTS } from "../../../common/reasoningEfforts.mjs";
import EffortSlider from "./EffortSlider.jsx";

function keyboardFocus(el) {
  if (el.ownerDocument?.documentElement?.dataset.modality === "keyboard") return true;
  try {
    return el.matches(":focus-visible") && el.ownerDocument?.documentElement?.dataset.modality !== "pointer";
  } catch {
    return false;
  }
}

export const CARD_HOVER_MS = 120;
const CARD_ROOM = 356;

export default function ModelPicker({
  currentModel,
  accent,
  models = {},
  onPick,
  onSetDefault,
  override = false,
  mode = "override",
  variant = "ghost",
  effort = "",
  effortSupported = false,
  effortLevels = LEGACY_EFFORTS,
  onEffortChange,
  placeholder = null,
  inherit = null,
  renderCard = null,
}) {
  const [open, setOpen] = useState(false);
  const [focused, setFocused] = useState(null);
  const hoverTimer = useRef(0);
  const cardId = useId();
  const [planTop, setPlanTop] = useState(null);
  const listRef = useRef(null);
  const { mounted, closing } = useExit(open);
  const [picked, setPicked] = useState(currentModel);
  const ref = useRef(null);
  const popRef = useRef(null);
  const triggerRef = useRef(null);

  useDismissOnOutside({ open, onClose: () => setOpen(false), wrapRef: ref });

  useEffect(() => {
    if (open) (popRef.current?.querySelector('[role="option"][aria-selected="true"]') ?? popRef.current?.querySelector('[role="option"]:not(:disabled)') ?? popRef.current?.querySelector("button:not(:disabled)"))?.focus();
    else if (ref.current?.contains(document.activeElement) || document.activeElement === document.body) triggerRef.current?.focus();
  }, [open]);

  useEffect(() => {
    setPicked(currentModel);
  }, [currentModel]);

  const openRef = useRef(open);
  openRef.current = open;
  useEffect(() => {
    if (open) return;
    clearTimeout(hoverTimer.current);
    setFocused(null);
  }, [open]);

  useEffect(() => () => clearTimeout(hoverTimer.current), []);
  const dropCard = () => {
    clearTimeout(hoverTimer.current);
    setFocused(null);
  };

  // Layout boxes, not client rects: the menu is still scaling in from its corner when the first row is focused.
  const focusRow = (model, provider, row) => {
    clearTimeout(hoverTimer.current);
    const wrap = ref.current;
    const pop = popRef.current;
    if (!openRef.current || !wrap || !row || !pop) return;
    const r = layoutBox(row, wrap);
    r.top -= listRef.current?.scrollTop ?? 0;
    const p = layoutBox(pop, wrap);
    const wrapLeft = wrap.getBoundingClientRect().left;
    const viewport = document.documentElement.clientWidth || window.innerWidth;
    const roomLeft = wrapLeft + p.left;
    const roomRight = viewport - (wrapLeft + p.left + p.width);
    const side = roomLeft >= CARD_ROOM || roomLeft >= roomRight ? "left" : "right";
    setFocused({
      model,
      provider,
      top: r.top + r.height / 2,
      side,
      edge: side === "left" ? wrap.offsetWidth - p.left : p.left + p.width,
    });
  };

  const hoverRow = (model, provider, row) => {
    if (focused) return focusRow(model, provider, row);
    clearTimeout(hoverTimer.current);
    hoverTimer.current = setTimeout(() => focusRow(model, provider, row), CARD_HOVER_MS);
  };

  const hasPlan = Object.keys(models).includes("chatgpt-plan");
  useLayoutEffect(() => {
    if (!mounted || !hasPlan) return;
    const head = listRef.current?.querySelector("[data-plan-eyebrow]");
    setPlanTop(head ? head.offsetTop + head.offsetHeight / 2 : null);
  }, [mounted, hasPlan, models]);

  const inherited = inherit != null && !picked;
  const label = modelLabel(picked) || (inherited ? inherit.label : placeholder) || "";
  const supported = typeof effortSupported === "function" ? !!effortSupported(picked) : !!effortSupported;

  return (
    <span ref={ref} className={styles.modelPickerWrap}>
      <Tip
        text={picked || (inherited ? [inherit.label, inherit.model].filter(Boolean).join(" · ") : placeholder)}
        side="up"
      >
        <Button
          ref={triggerRef}
          type="button"
          variant="ghost"
          size={variant === "field" ? "md" : "sm"}
          className={variant === "field" ? styles.modelPickerTriggerField : undefined}
          data-filled={variant === "field" ? "" : undefined}
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
        >
          <span className={styles.modelPickerLabel} style={override && accent ? { "--c": accent } : undefined}>
            <span
              className={`${styles.modelPickerLabelModel} ${inherited ? styles.modelPickerLabelInherited : ""} ${override ? styles.modelPickerLabelOverride : ""}`}
              data-override={override || undefined}
            >
              {label}
            </span>
          </span>
          <I.ChevDown size="sm" />
        </Button>
      </Tip>
      {mounted && (
        <div
          ref={popRef}
          inert={closing || undefined}
          style={{ "--menu-dy": mode === "default" ? "-4px" : "4px", transformOrigin: mode === "default" ? "top right" : "bottom left" }}
          onKeyDown={(event) => navigateMenu(event, popRef.current)}
          className={`${closing ? "anim-menu-out" : "anim-menu"} ${styles.modelPickerPop} ${
            mode === "default" ? styles.modelPickerPopDown : styles.modelPickerPopUp
          }`}
        >
          <div ref={listRef} className={styles.modelPickerList} onScroll={dropCard}>
          {hasPlan ? (
            <span className={styles.modelPickerPlanLink} style={planTop != null ? { top: planTop } : undefined}>
              <ActionLink data-menu-skip="" onClick={() => openExternal(CHATGPT_USAGE_URL).catch(() => {})}>Manage usage</ActionLink>
            </span>
          ) : null}
          <div
            role="listbox"
            aria-label="Model"
            className="col"
            onMouseLeave={dropCard}
            onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) dropCard(); }}
          >
            {inherit != null && (
              <div role="group" className={styles.modelPickerInherit}>
                <button
                  type="button"
                  role="option"
                  aria-selected={inherited}
                  onClick={() => {
                    if (!inherited) {
                      if (placeholder == null) setPicked("");
                      onPick?.("");
                    }
                    setOpen(false);
                  }}
                  className={`row ${styles.modelPickerOption} ${inherited ? styles.modelPickerOptionSelected : ""}`}
                >
                  <span
                    className={`${styles.modelPickerCheckSlot} ${inherited ? styles.modelPickerCheckSlotSelected : ""}`}
                    style={inherited ? { "--c": accent } : undefined}
                  >
                    {inherited && <I.Check size="sm" />}
                  </span>
                  <span className={`${styles.modelPickerInheritLabel} ${inherited ? styles.modelPickerOptionLabelSelected : ""}`}>
                    {inherit.label}
                  </span>
                  {inherit.model && <span className={`mono ${styles.modelPickerInheritModel}`}>{modelLabel(inherit.model)}</span>}
                </button>
              </div>
            )}
            {Object.entries(models).map(([provider, list]) => {
              const providerName = modelProvider(`${provider}/x`) || provider;
              return (
              <div key={provider} role="group" aria-label={provider}>
                <div role="presentation" data-plan-eyebrow={provider === "chatgpt-plan" ? "" : undefined} className={`eyebrow ${styles.modelPickerEyebrow}`}>
                  {providerName}
                </div>
                {list.map((m) => {
                  const sel = picked === m.id;
                  return (
                    <button
                      key={m.id}
                      type="button"
                      role="option"
                      aria-selected={sel}
                      aria-describedby={focused?.model.id === m.id ? cardId : undefined}
                      onMouseEnter={renderCard ? (e) => hoverRow(m, providerName, e.currentTarget) : undefined}
                      onFocus={renderCard ? (e) => { if (keyboardFocus(e.currentTarget)) focusRow(m, providerName, e.currentTarget); } : undefined}
                      onClick={() => {
                        if (placeholder == null) setPicked(m.id);
                        onPick?.(m.id);
                        setOpen(false);
                      }}
                      className={`row ${styles.modelPickerOption} ${
                        sel ? styles.modelPickerOptionSelected : ""
                      }`}
                    >
                      <span
                        className={`${styles.modelPickerCheckSlot} ${
                          sel ? styles.modelPickerCheckSlotSelected : ""
                        }`}
                        style={sel ? { "--c": accent } : undefined}
                      >
                        {sel && (
                          <I.Check
                            size="sm"
                          />
                        )}
                      </span>
                      <span className={`col ${styles.modelPickerOptionBody}`}>
                        <span
                          className={`${styles.modelPickerOptionLabel} ${
                            sel ? styles.modelPickerOptionLabelSelected : ""
                          }`}
                        >
                          {m.label}
                        </span>
                        {m.ctx != null && (
                          <span
                            className={`mono ${styles.modelPickerOptionCtx}`}
                          >
                            {fmtTok(m.ctx)} ctx
                          </span>
                        )}
                      </span>
                      {m.badge && (
                        <span className={`tag ${styles.modelPickerBadge}`}>
                          {m.badge}
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>
              );
            })}
          </div>
          </div>
          {supported && (
            <EffortSlider value={effort ?? ""} levels={effortLevels} accent={accent} onChange={onEffortChange} />
          )}
          {mode === "override" && (
            <div className={`row between ${styles.modelPickerFooter}`}>
              <span>Override for this message only</span>
              {onSetDefault && (
                <button
                  type="button"
                  className={styles.modelPickerFooterLink}
                  onClick={() => {
                    setOpen(false);
                    onSetDefault();
                  }}
                >
                  Set default…
                </button>
              )}
            </div>
          )}
        </div>
      )}
      {mounted && !closing && focused && renderCard ? (
        <div
          id={cardId}
          className={styles.modelPickerCard}
          data-side={focused.side}
          style={focused.side === "left" ? { top: focused.top, right: `calc(${focused.edge}px + var(--sp-8))` } : { top: focused.top, left: `calc(${focused.edge}px + var(--sp-8))` }}
        >
          {renderCard(focused.model, focused.provider)}
        </div>
      ) : null}
    </span>
  );
}
