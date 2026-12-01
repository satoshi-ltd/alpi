const NAVIGATION_KEYS = new Set(["Tab", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight", "Enter", " ", "Escape", "Home", "End", "PageUp", "PageDown"]);

export function installInputModality(doc = document) {
  const root = doc.documentElement;
  const pointer = () => {
    root.dataset.modality = "pointer";
  };
  const keyboard = (event) => {
    if (NAVIGATION_KEYS.has(event.key) || event.metaKey || event.ctrlKey || event.altKey) root.dataset.modality = "keyboard";
  };
  doc.addEventListener("pointerdown", pointer, true);
  doc.addEventListener("keydown", keyboard, true);
  return () => {
    doc.removeEventListener("pointerdown", pointer, true);
    doc.removeEventListener("keydown", keyboard, true);
    delete root.dataset.modality;
  };
}
