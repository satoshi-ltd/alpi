import { afterEach, describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { installInputModality } from "./inputModality.js";

let uninstall = null;
afterEach(() => {
  uninstall?.();
  uninstall = null;
});

const modality = () => document.documentElement.dataset.modality;
const key = (init) => document.dispatchEvent(new KeyboardEvent("keydown", { bubbles: true, ...init }));

describe("input modality", () => {
  it("marks the root pointer on a press and keyboard on a navigation key", () => {
    uninstall = installInputModality(document);
    document.dispatchEvent(new Event("pointerdown", { bubbles: true }));
    expect(modality()).toBe("pointer");
    key({ key: "Tab" });
    expect(modality()).toBe("keyboard");
    document.dispatchEvent(new Event("pointerdown", { bubbles: true }));
    key({ key: "ArrowDown" });
    expect(modality()).toBe("keyboard");
  });

  it("keeps pointer while typing text and switches on a shortcut", () => {
    uninstall = installInputModality(document);
    document.dispatchEvent(new Event("pointerdown", { bubbles: true }));
    key({ key: "a" });
    expect(modality()).toBe("pointer");
    key({ key: "k", metaKey: true });
    expect(modality()).toBe("keyboard");
  });

  it("removes its listeners and mark when uninstalled", () => {
    uninstall = installInputModality(document);
    document.dispatchEvent(new Event("pointerdown", { bubbles: true }));
    uninstall();
    uninstall = null;
    expect(modality()).toBeUndefined();
    document.dispatchEvent(new Event("pointerdown", { bubbles: true }));
    expect(modality()).toBeUndefined();
  });

  it("hides the keyboard ring after a pointer press everywhere but text fields, and both apps install it", () => {
    const css = readFileSync(join(import.meta.dirname, "../styles/design-system.css"), "utf8");
    expect(css).toMatch(/:root:root\[data-modality="pointer"\] :focus-visible:not\(input, textarea, select, \[contenteditable="true"\]\) \{ outline: none; \}/);
    for (const entry of ["../bootstrap.jsx", "../tray/main.jsx"]) {
      expect(readFileSync(join(import.meta.dirname, entry), "utf8")).toMatch(/installInputModality\(\)/);
    }
  });
});
