import Button from "./Button.jsx";
import { useEffect, useRef, useState } from "react";

import { useDismissOnOutside } from "../hooks/useDismissOnOutside.js";
import { navigateMenu } from "../lib/menuNavigation.js";
import { I } from "./icons.jsx";
import Tip from "./Tip.jsx";
import { fmtTok } from "../lib/format.js";
import { CHATGPT_USAGE_URL, modelLabel, modelProvider, runsOnPlan } from "../lib/modelLabel.js";
import { openExternal } from "../lib/openExternal.js";
import ActionLink from "./ActionLink.jsx";
import useExit from "../hooks/useExit.js";
import styles from "./ModelPicker.module.css";
import { LEGACY_EFFORTS, effortOptions } from "../../../common/reasoningEfforts.mjs";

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
}) {
  const [open, setOpen] = useState(false);
  const { mounted, closing } = useExit(open);
  const [picked, setPicked] = useState(currentModel);
  const ref = useRef(null);
  const popRef = useRef(null);
  const triggerRef = useRef(null);

  useDismissOnOutside({ open, onClose: () => setOpen(false), wrapRef: ref });

  useEffect(() => {
    if (open) popRef.current?.querySelector("button:not(:disabled)")?.focus();
    else if (ref.current?.contains(document.activeElement) || document.activeElement === document.body) triggerRef.current?.focus();
  }, [open]);

  useEffect(() => {
    setPicked(currentModel);
  }, [currentModel]);

  const inherited = inherit != null && !picked;
  const label = modelLabel(picked) || (inherited ? inherit.label : placeholder) || "";
  const supported = typeof effortSupported === "function" ? !!effortSupported(picked) : !!effortSupported;
  const effortTag = supported && effort ? effort : null;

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
          <I.Sparkle
            size="sm"
            className={override ? styles.modelPickerIconOverride : styles.modelPickerIcon}
            style={override && accent ? { "--c": accent } : undefined}
          />
          <span className={styles.modelPickerLabel}>
            <span className={`${styles.modelPickerLabelModel} ${inherited ? styles.modelPickerLabelInherited : ""}`}>{label}</span>
            {effortTag && <span className={styles.modelPickerLabelEffort}>{` · ${effortTag}`}</span>}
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
          <div role="listbox" aria-label="Model" className={`col ${styles.modelPickerList}`}>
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
            {Object.entries(models).map(([provider, list]) => (
              <div key={provider} role="group" aria-label={provider}>
                <div role="presentation" className={`eyebrow ${styles.modelPickerEyebrow}`}>
                  {modelProvider(`${provider}/x`) || provider}
                </div>
                {list.map((m) => {
                  const sel = picked === m.id;
                  return (
                    <button
                      key={m.id}
                      type="button"
                      role="option"
                      aria-selected={sel}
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
            ))}
          </div>
          {runsOnPlan(picked) && (
            <div className={`row ${styles.modelPickerPlan}`}>
              <span>Using ChatGPT plan</span>
              <ActionLink onClick={() => openExternal(CHATGPT_USAGE_URL).catch(() => {})}>Manage usage</ActionLink>
            </div>
          )}
          {supported && (
            <div className={styles.modelPickerEffort}>
              <div role="presentation" className={`eyebrow ${styles.modelPickerEyebrow}`}>Reasoning effort · saved for this profile</div>
              <div role="radiogroup" aria-label="Reasoning effort" className={styles.modelPickerSegments}>
                {effortOptions(effortLevels).map((opt) => {
                  const on = opt.value === (effort ?? "");
                  return (
                    <button
                      key={opt.value || "default"}
                      type="button"
                      role="radio"
                      aria-checked={on}
                      aria-label={opt.label}
                      title={opt.caption}
                      onClick={() => onEffortChange?.(opt.value)}
                      className={`${styles.modelPickerSegment} ${on ? styles.modelPickerSegmentOn : ""}`}
                    >
                      {opt.short}
                    </button>
                  );
                })}
              </div>
            </div>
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
    </span>
  );
}
