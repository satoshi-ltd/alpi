import { SPRING_MS } from "../../../common/springs.mjs";

export const PRESSABLE = [
  "button",
  "a[href]",
  "summary",
  "select",
  '[role="button"]',
  '[role="link"]',
  '[role="menuitem"]',
  '[role="menuitemradio"]',
  '[role="menuitemcheckbox"]',
  '[role="option"]',
  '[role="tab"]',
  '[role="switch"]',
  '[role="checkbox"]',
  '[role="radio"]',
  "label",
  "[data-pressable]",
].join(", ");

const DRAWN_CONTROL = ['[role="checkbox"]', '[role="radio"]', '[role="switch"]']
  .map((role) => `${role}:not(button):not(input):not([tabindex])`)
  .join(", ");
const TOGGLES = new Set(["checkbox", "radio"]);

export const RELEASE_MS = SPRING_MS.pop + 40;

const KEYS = new Set(["Enter", " "]);
const FALLBACK_EASE = "ease-out";

function ms(value) {
  const n = parseFloat(value);
  if (!Number.isFinite(n)) return 0;
  return /\ds$/.test(value) && !value.endsWith("ms") ? n * 1000 : n;
}

export function pressMotion(el, win) {
  const style = win.getComputedStyle(el);
  const read = (name) => style.getPropertyValue(name).trim();
  const scale = Number(read("--press-scale"));
  return {
    scale: Number.isFinite(scale) && scale > 0 ? scale : 1,
    down: { duration: ms(read("--dur-press")), easing: read("--ease-enter") || FALLBACK_EASE },
    up: { duration: ms(read("--dur-pop")), easing: read("--spring-pop") || FALLBACK_EASE },
  };
}

function currentScale(el, win) {
  const value = win.getComputedStyle(el).scale;
  const n = parseFloat(value);
  return value && value !== "none" && Number.isFinite(n) ? n : 1;
}

export function restingRect(el, win = window) {
  const rect = el.getBoundingClientRect();
  const scale = currentScale(el, win);
  if (scale === 1 || scale <= 0) return rect;
  const width = rect.width / scale;
  const height = rect.height / scale;
  const left = rect.left + rect.width / 2 - width / 2;
  const top = rect.top + rect.height / 2 - height / 2;
  return { left, top, right: left + width, bottom: top + height, width, height, x: left, y: top };
}

function play(el, from, to, timing) {
  const frames = [{ scale: String(from) }, { scale: String(to) }];
  try {
    return el.animate(frames, { ...timing, fill: "forwards" });
  } catch {
    return el.animate(frames, { ...timing, easing: FALLBACK_EASE, fill: "forwards" });
  }
}

const outerOf = (el) => el.parentElement?.closest(PRESSABLE) ?? null;

const TEXT_ENTRY = 'input:not([type="checkbox"]):not([type="radio"]):not([type="button"]):not([type="submit"]):not([type="reset"]), textarea, [contenteditable=""], [contenteditable="true"]';

function pressableFrom(target) {
  if (target?.closest?.(TEXT_ENTRY)) return null;
  let el = target?.closest?.(PRESSABLE) ?? null;
  while (el) {
    if (el.tagName === "LABEL" && !TOGGLES.has(el.control?.type)) el = outerOf(el);
    else if (el.matches(DRAWN_CONTROL) && outerOf(el)) el = outerOf(el);
    else break;
  }
  if (!el) return null;
  if (el.matches(':disabled, [aria-disabled="true"]') || el.closest("[data-no-press]")) return null;
  if (el.tagName === "LABEL" && el.control.disabled) return null;
  return el;
}

const focusedOn = (el, active) => el === active || (el.tagName === "LABEL" && el.control === active);

export function installPress(doc = document, win = window) {
  let current = null;
  const timers = new Map();
  const sinks = new Map();

  const animate = (el, phase) => {
    if (typeof el.animate !== "function") return;
    const motion = pressMotion(el, win);
    const running = sinks.get(el);
    if (phase === "down" && motion.scale === 1) return;
    if (phase === "up" && !running) return;
    if (phase === "up" && !el.isConnected) {
      running.cancel();
      sinks.delete(el);
      return;
    }
    const from = running ? currentScale(el, win) : 1;
    running?.cancel();
    const to = phase === "down" ? motion.scale : 1;
    const anim = play(el, from, to, motion[phase]);
    sinks.set(el, anim);
    if (phase === "up") {
      anim.onfinish = () => {
        if (sinks.get(el) !== anim) return;
        sinks.delete(el);
        anim.cancel();
      };
    }
  };

  const release = () => {
    const el = current;
    if (!el) return;
    current = null;
    el.dataset.press = "up";
    animate(el, "up");
    clearTimeout(timers.get(el));
    timers.set(el, win.setTimeout(() => {
      timers.delete(el);
      if (el.dataset.press === "up") delete el.dataset.press;
    }, RELEASE_MS));
  };

  const press = (el) => {
    release();
    clearTimeout(timers.get(el));
    timers.delete(el);
    current = el;
    el.dataset.press = "down";
    animate(el, "down");
  };

  const onPointerDown = (e) => {
    if (e.button !== 0) return;
    const el = pressableFrom(e.target);
    if (el) press(el);
  };

  const onKeyDown = (e) => {
    if (e.repeat || !KEYS.has(e.key)) return;
    const el = pressableFrom(e.target);
    if (el && focusedOn(el, doc.activeElement)) press(el);
  };

  doc.addEventListener("pointerdown", onPointerDown, true);
  doc.addEventListener("pointerup", release, true);
  doc.addEventListener("pointercancel", release, true);
  doc.addEventListener("keydown", onKeyDown, true);
  doc.addEventListener("keyup", release, true);
  win.addEventListener("blur", release);

  return () => {
    release();
    doc.removeEventListener("pointerdown", onPointerDown, true);
    doc.removeEventListener("pointerup", release, true);
    doc.removeEventListener("pointercancel", release, true);
    doc.removeEventListener("keydown", onKeyDown, true);
    doc.removeEventListener("keyup", release, true);
    win.removeEventListener("blur", release);
  };
}
