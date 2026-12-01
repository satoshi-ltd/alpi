const META = {
  "": { label: "Default", caption: "provider decides" },
  low: { label: "Low", caption: "fastest, cheapest" },
  medium: { label: "Medium", caption: "balanced" },
  high: { label: "High", caption: "more thorough" },
  xhigh: { label: "Extra high", short: "X-high", caption: "deeper" },
  max: { label: "Max", caption: "deepest, slowest" },
};

export const LEGACY_EFFORTS = ["low", "medium", "high"];

export function effortLevels(detail) {
  const raw = detail?.reasoning_efforts;
  if (!Array.isArray(raw)) return LEGACY_EFFORTS;
  const levels = [...new Set(raw.filter((level) => typeof level === "string" && level))];
  return levels.length ? levels : LEGACY_EFFORTS;
}

export function effortLabel(value) {
  const key = value ?? "";
  return META[key]?.label ?? String(key);
}

export function effortOptions(levels = LEGACY_EFFORTS) {
  return ["", ...levels].map((value) => ({
    value,
    label: effortLabel(value),
    short: META[value]?.short ?? effortLabel(value),
    caption: META[value]?.caption ?? "",
  }));
}

export function effortAt(fraction, levels = LEGACY_EFFORTS) {
  if (!levels.length || !Number.isFinite(fraction)) return null;
  const clamped = Math.min(Math.max(fraction, 0), 1);
  return levels[Math.round(clamped * (levels.length - 1))];
}
