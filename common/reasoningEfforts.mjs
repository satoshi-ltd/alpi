const META = {
  "": { label: "Default", caption: "use provider default" },
  low: { label: "Low", caption: "fastest, cheapest" },
  medium: { label: "Medium", caption: "balanced" },
  high: { label: "High", caption: "slower, more thorough" },
  xhigh: { label: "Extra high", short: "X-high", caption: "deeper, where the model offers it" },
  max: { label: "Max", caption: "deepest; slow and costly" },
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
