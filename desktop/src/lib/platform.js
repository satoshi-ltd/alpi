const APPLE = /mac|iphone|ipad|ipod/i;
const WORDS = { "⌘": "Ctrl", "⇧": "Shift", "⌥": "Alt", "⌃": "Ctrl" };
const ORDER = ["Ctrl", "Alt", "Shift"];

export function isMac() {
  if (typeof navigator === "undefined") return true;
  const platform = navigator.userAgentData?.platform || navigator.platform || "";
  return platform === "" || APPLE.test(platform);
}

export function modKey(e) {
  return isMac() ? !!e.metaKey : !!e.ctrlKey;
}

export function modLabel() {
  return isMac() ? "⌘" : "Ctrl";
}

export function modifierWords(glyphs) {
  const words = new Set(Array.from(glyphs).map((g) => WORDS[g]).filter(Boolean));
  return ORDER.filter((w) => words.has(w));
}

export function platformKeys(hint) {
  if (typeof hint !== "string" || isMac()) return hint;
  return hint.replace(/[⌘⇧⌥⌃]+/g, (run) => `${modifierWords(run).join("+")}+`);
}
