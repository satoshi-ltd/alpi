import { plainError } from "./plainError.mjs";

export const TOAST = {
  width: 380,
  phoneMax: 560,
  pile: 3,
  peek: 10,
  narrow: 0.05,
  gap: 8,
  repeatMs: 2000,
  lineH: 48,
  hintH: 64,
  lead: 24,
};

export const TOAST_MS = { line: 2800, hint: 4000, action: 6000 };

const KINDS = new Set(["info", "success", "warning", "danger"]);
const LEAD_STATE = { success: "done", danger: "failed", warning: "needs", info: "idle" };

const words = (value) => (value == null ? "" : String(value).replace(/\s+/g, " ").trim());
const reasonOf = (value) => words(plainError(words(value).replace(/^(?:[A-Z]\w*)?Error:\s*/, "")));

function subjectOf(value) {
  if (!value) return null;
  if (typeof value === "string") return { kind: "profile", name: value };
  const name = words(value.name ?? value.id);
  if (!name) return null;
  return {
    kind: value.kind === "workgroup" ? "workgroup" : "profile",
    name,
    shape: value.shape ?? null,
    accent: value.accent ?? null,
    hub: value.hub ?? value.profile ?? null,
  };
}

export function toastSpec(input) {
  const o = typeof input === "string" ? { title: input } : input || {};
  const kind = KINDS.has(o.kind) ? o.kind : "info";
  const title = words(o.title);
  const raw = words(o.hint);
  const hint = kind === "danger" && raw ? reasonOf(raw) : raw;
  const action = o.action && typeof o.onAction === "function" ? words(o.action) : "";
  const persistent = o.persistent ?? (kind === "danger" && !!action);
  const base = kind === "danger" || action ? TOAST_MS.action : hint ? TOAST_MS.hint : TOAST_MS.line;
  return {
    id: o.id ?? null,
    title,
    hint: hint === title ? "" : hint,
    kind,
    subject: subjectOf(o.subject),
    action,
    onAction: action ? o.onAction : null,
    persistent: !!persistent,
    duration: Math.max(base, Number(o.duration) || 0),
    onPause: typeof o.onPause === "function" ? o.onPause : null,
    onResume: typeof o.onResume === "function" ? o.onResume : null,
  };
}

export function toastFailed(title, error, extra = {}) {
  const reason = reasonOf(error instanceof Error ? error.message : error);
  return { ...extra, title, hint: reason && reason !== title ? reason : extra.hint, kind: "danger" };
}

export function textToast(text, extra = {}) {
  const whole = words(text);
  const cut = whole.search(/[.!?](\s|$)/);
  if (cut < 0 || cut === whole.length - 1) return { ...extra, title: whole.replace(/[.]$/, "") };
  return { ...extra, title: whole.slice(0, cut), hint: whole.slice(cut + 1).trim() };
}

export const leadState = (kind) => LEAD_STATE[kind] ?? "idle";

export const repeatKey = (spec) => `${spec.kind}|${spec.title}|${spec.hint}`;

export function toastLabel(spec) {
  const count = spec.count > 1 ? ` ×${spec.count}` : "";
  return `${spec.title}${count}${spec.hint ? `. ${spec.hint}` : ""}`;
}

const urgent = (item) => item.kind === "danger" || item.persistent;

export function pileOrder(items) {
  return [...items].sort((a, b) => Number(urgent(b)) - Number(urgent(a)) || b.seq - a.seq);
}

export function capPile(items, max = TOAST.pile) {
  let over = items.length - max;
  if (over <= 0) return items;
  const byAge = [...items].sort((a, b) => a.seq - b.seq);
  const order = [...byAge.filter((x) => !x.persistent), ...byAge.filter((x) => x.persistent)];
  const evict = new Set();
  for (const item of order) {
    if (over <= 0) break;
    if (item.pinned) continue;
    evict.add(item);
    over -= 1;
  }
  return items.filter((x) => !evict.has(x));
}

export function addToast(items, spec, { now, seq }) {
  if (spec.id) {
    const at = items.findIndex((x) => x.id === spec.id);
    if (at >= 0) {
      const next = items.slice();
      const reworded = next[at].title !== spec.title || next[at].hint !== spec.hint;
      next[at] = { ...next[at], ...spec, key: next[at].key, pinned: true, leaving: false, rev: next[at].rev + 1, at: now };
      return { items: next, key: next[at].key, fresh: false, announce: reworded };
    }
    const item = { ...spec, key: spec.id, pinned: true, rev: 0, count: 1, seq, at: now };
    return { items: capPile([...items, item]), key: item.key, fresh: true, announce: true };
  }
  const repeat = repeatKey(spec);
  const twin = items.find((x) => !x.pinned && !x.leaving && repeatKey(x) === repeat && now - x.at < TOAST.repeatMs);
  if (twin) {
    const next = items.map((x) => (x === twin ? { ...x, count: x.count + 1, rev: x.rev + 1, at: now } : x));
    return { items: next, key: twin.key, fresh: false, announce: false };
  }
  const item = { ...spec, key: `t${seq}`, pinned: false, rev: 0, count: 1, seq, at: now };
  return { items: capPile([...items, item]), key: item.key, fresh: true, announce: true };
}

export function pileLayout(heights, fanned) {
  const front = heights[0] ?? 0;
  let above = 0;
  return heights.map((h, depth) => {
    if (fanned) {
      const y = above ? -above : 0;
      above += h + TOAST.gap;
      return { y, scale: 1, clip: null };
    }
    return { y: depth ? -TOAST.peek * depth : 0, scale: 1 - TOAST.narrow * depth, clip: depth > 0 ? front : null };
  });
}

export function pileHeight(heights, fanned) {
  if (heights.length === 0) return 0;
  if (fanned) return heights.reduce((sum, h) => sum + h, 0) + TOAST.gap * (heights.length - 1);
  return heights[0] + TOAST.peek * (heights.length - 1);
}
