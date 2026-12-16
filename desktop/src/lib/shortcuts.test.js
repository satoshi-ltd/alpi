import { afterEach, describe, expect, it } from "vitest";
import { isMac, modKey, modLabel, platformKeys } from "./platform.js";
import { SHORTCUTS, keyTokens, shortcutKeys } from "./shortcuts.js";

describe("keyTokens", () => {
  it("splits modifiers from the key and keeps ranges whole", () => {
    expect(keyTokens("⌘1–9")).toEqual(["⌘", "1–9"]);
    expect(keyTokens("⇧⌘H")).toEqual(["⇧", "⌘", "H"]);
    expect(keyTokens("⌘,")).toEqual(["⌘", ","]);
    expect(keyTokens("⌘↵")).toEqual(["⌘", "↵"]);
    expect(keyTokens("Esc")).toEqual(["Esc"]);
  });

  it("treats prose hints as text, not keys", () => {
    expect(keyTokens("light · dark · system")).toBeNull();
    expect(keyTokens("")).toBeNull();
    expect(keyTokens(undefined)).toBeNull();
  });
});

describe("shortcut registry", () => {
  it("binds each key combination once", () => {
    const seen = SHORTCUTS.map((s) => s.keys);
    expect(new Set(seen).size).toBe(seen.length);
  });

  it("keeps ⌘N and ⇧⌘N distinct and exposes the new entries", () => {
    expect(shortcutKeys("new-session")).toBe("⌘N");
    expect(shortcutKeys("new-profile")).toBe("⇧⌘N");
    expect(shortcutKeys("shortcuts")).toBe("⌘/");
    expect(shortcutKeys("activity")).toBe("⌘J");
    expect(shortcutKeys("missing")).toBeNull();
  });

  it("renders every entry as key chips", () => {
    expect(SHORTCUTS.filter((s) => !keyTokens(s.keys)).map((s) => s.id)).toEqual([]);
  });
});

describe("shortcuts off macOS", () => {
  const setPlatform = (value) => Object.defineProperty(window.navigator, "platform", { value, configurable: true });
  afterEach(() => setPlatform(""));

  it("knows the platform, and treats an unknown one as macOS", () => {
    for (const [value, mac] of [["MacIntel", true], ["iPad", true], ["", true], ["Win32", false], ["Windows", false], ["Linux x86_64", false], ["Linux aarch64", false], ["FreeBSD amd64", false], ["Darwin", false]]) {
      setPlatform(value);
      expect(isMac(), value).toBe(mac);
    }
  });

  it("matches ⌘ on macOS and Ctrl elsewhere, never both", () => {
    setPlatform("MacIntel");
    expect([modKey({ metaKey: true }), modKey({ ctrlKey: true }), modLabel()]).toEqual([true, false, "⌘"]);
    setPlatform("Win32");
    expect([modKey({ metaKey: true }), modKey({ ctrlKey: true }), modLabel()]).toEqual([false, true, "Ctrl"]);
  });

  it("writes labels with Ctrl, Alt and Shift in words", () => {
    setPlatform("Win32");
    expect(platformKeys("⌘K")).toBe("Ctrl+K");
    expect(platformKeys("⇧⌘L")).toBe("Ctrl+Shift+L");
    expect(platformKeys("⌘1–9")).toBe("Ctrl+1–9");
    expect(platformKeys("Send (⌘↵)")).toBe("Send (Ctrl+↵)");
    expect(platformKeys("Esc")).toBe("Esc");
    expect(platformKeys("Previous · ⇧↵")).toBe("Previous · Shift+↵");
    expect(shortcutKeys("new-profile")).toBe("Ctrl+Shift+N");
    expect(shortcutKeys("missing")).toBeNull();
    expect(keyTokens("⇧⌘H")).toEqual(["Ctrl", "Shift", "H"]);
    expect(keyTokens("Ctrl+Shift+H")).toEqual(["Ctrl", "Shift", "H"]);
    expect(keyTokens("Ctrl++")).toEqual(["Ctrl", "+"]);
    expect(keyTokens("⌘/")).toEqual(["Ctrl", "/"]);
    expect(SHORTCUTS.filter((s) => !keyTokens(shortcutKeys(s.id))).map((s) => s.id)).toEqual([]);
    expect(SHORTCUTS.some((s) => /[⌘⇧⌥]/.test(shortcutKeys(s.id)))).toBe(false);
    setPlatform("MacIntel");
    expect(platformKeys("⇧⌘L")).toBe("⇧⌘L");
    expect(keyTokens("⇧⌘H")).toEqual(["⇧", "⌘", "H"]);
  });
});
