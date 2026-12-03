import { readFileSync } from "node:fs";
import { join } from "node:path";
import { act, fireEvent, render, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { TOAST } from "../../../common/toastSpec.mjs";
import { EXIT_FALLBACK_MS } from "../hooks/useExit.js";
import { NotificationProvider, useNotify, useToastSubjects } from "./Notification.jsx";

let notifyRef;

function Probe({ subjects = null }) {
  notifyRef = useNotify();
  useToastSubjects(subjects);
  return null;
}

function mount(subjects) {
  return render(
    <NotificationProvider>
      <Probe subjects={subjects} />
    </NotificationProvider>,
  );
}

const toastOf = (text) => inPile().getByText(text).closest("[data-kind]");
const pile = () => document.querySelector("[aria-label='Notifications']");
const inPile = () => within(pile());
const said = (level) => document.querySelector(`[aria-live='${level}']`).textContent;
const css = readFileSync(join(import.meta.dirname, "Notification.module.css"), "utf8");
const tokens = readFileSync(join(import.meta.dirname, "..", "styles/tokens.css"), "utf8");

afterEach(() => vi.useRealTimers());

describe("the anatomy of a toast", () => {
  it("leads a one-line toast with a status dot and keeps its title on one line", () => {
    mount();
    act(() => notifyRef({ title: "Workspace saved", kind: "success" }));
    const toast = toastOf("Workspace saved");
    expect(toast.querySelector("[data-lead='dot'] [data-kind='success']")).not.toBeNull();
    expect(toast.getAttribute("data-hint")).toBeNull();
    expect(css).toMatch(/\.title,\n\.hint \{[^}]*white-space: nowrap;[^}]*text-overflow: ellipsis;/);
  });

  it("stacks a title over a one-line hint in a 64 px card, a lone title in a 48 px one", () => {
    mount();
    act(() => notifyRef({ title: "Reconnected", hint: "The running turn was recovered" }));
    const toast = toastOf("Reconnected");
    expect(toast.getAttribute("data-hint")).toBe("true");
    expect(inPile().getByText("The running turn was recovered")).toBeTruthy();
    expect(css).toMatch(/\.toast \{[^}]*min-height: var\(--ctl-48\);/);
    expect(css).toMatch(/\.toast\[data-hint\] \{\s*min-height: var\(--toast-hint-h\);/);
    expect(tokens).toMatch(/--toast-hint-h: 64px;/);
    expect(tokens).toMatch(new RegExp(`--toast-w: ${TOAST.width}px;`));
  });

  it("leads a toast about a profile with its own mark in the toast's state", () => {
    const subjects = vi.fn(() => ({ shape: "crane", accent: "#3899e2" }));
    mount(subjects);
    act(() => notifyRef({ title: "doc paused", subject: "doc" }));
    act(() => notifyRef({ title: "weekly labs failed", subject: "clonara", kind: "danger" }));
    expect(toastOf("doc paused").querySelector("[data-lead='mark']")).not.toBeNull();
    expect(subjects).toHaveBeenCalledWith(expect.objectContaining({ kind: "profile", name: "doc" }));
    expect(toastOf("weekly labs failed").querySelector("[data-lead='mark']")).not.toBeNull();
  });

  it("reads its whole text to a screen reader and shows it as a tooltip, and takes keyboard focus", () => {
    mount();
    act(() => notifyRef({ title: "Couldn’t save settings", hint: "The daemon took too long to answer.", kind: "danger" }));
    const toast = toastOf("Couldn’t save settings");
    expect(toast.getAttribute("aria-label")).toBe("Couldn’t save settings. The daemon took too long to answer.");
    expect(toast.getAttribute("title")).toBe("Couldn’t save settings. The daemon took too long to answer.");
    expect(toast.getAttribute("tabindex")).toBe("0");
    expect(said("assertive")).toBe("Couldn’t save settings. The daemon took too long to answer.");
  });

  it("shows the full text of the toast under the pointer or the keyboard, and re-lays the fan around it", () => {
    vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockImplementation(function height() {
      return this.getAttribute("data-open") ? 120 : 48;
    });
    mount();
    act(() => {
      notifyRef({ title: "Freed 1.2 GB from caches, logs and old transcripts on casa", kind: "success" });
      notifyRef("Saved");
    });
    const long = toastOf("Freed 1.2 GB from caches, logs and old transcripts on casa");
    const short = toastOf("Saved");
    act(() => fireEvent.mouseEnter(pile()));
    act(() => fireEvent.mouseEnter(long));
    expect(long.getAttribute("data-open")).toBe("true");
    expect(pile().children[1].style.transform).toBe(`translateY(-${48 + TOAST.gap}px) scale(1)`);
    act(() => {
      fireEvent.mouseLeave(long);
      fireEvent.mouseEnter(short);
    });
    expect(long.getAttribute("data-open")).toBeNull();
    expect(short.getAttribute("data-open")).toBe("true");
    expect(pile().children[1].style.transform).toBe(`translateY(-${120 + TOAST.gap}px) scale(1)`);
    expect(css).toMatch(/\.toast\[data-open\] \.title,\n\.toast\[data-open\] \.hint \{\s*white-space: normal;/);
    vi.restoreAllMocks();
  });

  it("turns an error into plain words in the hint", () => {
    mount();
    act(() => notifyRef({ title: "Couldn’t connect", hint: "alp -32029: too-many-connections", kind: "danger" }));
    expect(inPile().getByText("This device has too many open connections to the daemon. Wait a few seconds and try again.")).toBeTruthy();
  });

  it("announces the same words again when they come back after the repeat window", () => {
    vi.useFakeTimers();
    mount();
    act(() => { notifyRef("Copied"); });
    const first = document.querySelector("[aria-live='polite']").firstElementChild;
    act(() => { vi.advanceTimersByTime(4000); });
    act(() => { notifyRef("Copied"); });
    const second = document.querySelector("[aria-live='polite']").firstElementChild;
    expect(second.textContent).toBe("Copied");
    expect(second).not.toBe(first);
  });

  it("keeps its live regions mounted even with no toast", () => {
    render(<NotificationProvider />);
    expect(pile()).not.toBeNull();
    expect(document.querySelector("[aria-live='polite']")).not.toBeNull();
    expect(document.querySelector("[aria-live='assertive']")).not.toBeNull();
  });

  it("says each toast once, an error assertively, and a pinned toast again only when its words change", () => {
    mount();
    act(() => notifyRef("Copied"));
    expect(said("polite")).toBe("Copied");
    act(() => notifyRef({ title: "Couldn’t save", hint: "The daemon refused it.", kind: "danger" }));
    expect(said("assertive")).toBe("Couldn’t save. The daemon refused it.");
    act(() => notifyRef({ id: "undo", title: "Deleted 1 notification", action: "Undo", onAction: () => {} }));
    expect(said("polite")).toBe("Deleted 1 notification");
    act(() => notifyRef({ id: "undo", title: "Deleted 2 notifications", action: "Undo", onAction: () => {} }));
    expect(said("polite")).toBe("Deleted 2 notifications");
    expect(toastOf("Deleted 2 notifications").getAttribute("role")).toBe("group");
  });
});

describe("repeats", () => {
  it("counts a repeat within two seconds instead of stacking it", () => {
    vi.useFakeTimers();
    mount();
    act(() => {
      notifyRef("Copied");
      notifyRef("Copied");
      notifyRef("Copied");
    });
    expect(inPile().getAllByText("Copied")).toHaveLength(1);
    expect(inPile().getByText("×3")).toBeTruthy();
    act(() => vi.advanceTimersByTime(2100));
    act(() => notifyRef("Copied"));
    expect(inPile().getAllByText("Copied")).toHaveLength(2);
  });
});

describe("the pile", () => {
  it("keeps three toasts, retiring the oldest transient one for a fourth", () => {
    mount();
    act(() => {
      for (const n of [1, 2, 3, 4]) notifyRef({ title: `Toast ${n}`, action: "Undo", onAction: () => {} });
    });
    expect(inPile().queryByText("Toast 1")).toBeNull();
    expect(inPile().getByText("Toast 2")).toBeTruthy();
    expect(inPile().getByText("Toast 4")).toBeTruthy();
  });

  it("puts an error in front of newer toasts, the rest newest first", () => {
    mount();
    act(() => {
      notifyRef("Saved");
      notifyRef({ title: "Couldn’t save", kind: "danger" });
      notifyRef("Copied");
    });
    const order = [...document.querySelectorAll("[data-kind]")].filter((n) => n.getAttribute("role")).map((n) => n.querySelector("span + span span").textContent);
    expect(order).toEqual(["Couldn’t save", "Copied", "Saved"]);
  });

  it("peeks the cards behind 10 px above the front, each 5 % narrower, and fans them out on hover", () => {
    mount();
    act(() => {
      notifyRef("Saved");
      notifyRef("Copied");
    });
    const slots = [...pile().children];
    expect(slots[0].style.transform).toBe("translateY(0px) scale(1)");
    expect(slots[1].style.transform).toBe(`translateY(-${TOAST.peek}px) scale(0.95)`);
    expect(slots[1].firstChild.style.height).toBe(`${TOAST.lineH}px`);
    act(() => fireEvent.mouseEnter(pile()));
    expect(pile().getAttribute("data-fanned")).toBe("true");
    expect(slots[1].style.transform).toBe(`translateY(-${TOAST.lineH + TOAST.gap}px) scale(1)`);
    expect(slots[1].firstChild.style.height).toBe("");
    act(() => fireEvent.mouseLeave(pile()));
    expect(pile().getAttribute("data-fanned")).toBeNull();
  });

  it("fans while the keyboard is inside it and settles when focus leaves", () => {
    mount();
    act(() => notifyRef({ title: "Deleted", action: "Undo", onAction: () => {} }));
    const undo = inPile().getByRole("button", { name: "Undo" });
    act(() => undo.focus());
    expect(pile().getAttribute("data-fanned")).toBe("true");
    act(() => undo.blur());
    expect(pile().getAttribute("data-fanned")).toBeNull();
  });

  it("does not fan for a pointer click, so a clicked card never holds the timers after the pointer leaves", () => {
    vi.useFakeTimers();
    document.documentElement.dataset.modality = "pointer";
    try {
      mount();
      act(() => {
        notifyRef("Saved");
        notifyRef({ title: "Deleted", action: "Undo", onAction: () => {} });
      });
      act(() => toastOf("Deleted").focus());
      expect(pile().getAttribute("data-fanned")).toBeNull();
      act(() => vi.advanceTimersByTime(2800 + EXIT_FALLBACK_MS));
      expect(inPile().queryByText("Saved")).toBeNull();
    } finally {
      delete document.documentElement.dataset.modality;
    }
  });

  it("settles when the focused card leaves the pile without a blur", () => {
    vi.useFakeTimers();
    mount();
    act(() => {
      notifyRef("Saved");
      notifyRef({ title: "Deleted", action: "Undo", onAction: () => {} });
    });
    act(() => toastOf("Deleted").focus());
    expect(pile().getAttribute("data-fanned")).toBe("true");
    act(() => fireEvent.click(inPile().getByRole("button", { name: "Undo" })));
    act(() => vi.advanceTimersByTime(EXIT_FALLBACK_MS));
    expect(pile().getAttribute("data-fanned")).toBeNull();
    act(() => vi.advanceTimersByTime(2800 + EXIT_FALLBACK_MS));
    expect(inPile().queryByText("Saved")).toBeNull();
  });

  it("pauses every timer while fanned, and each runs its own window again after", () => {
    vi.useFakeTimers();
    mount();
    act(() => {
      notifyRef("Saved");
      notifyRef({ title: "Reconnected", hint: "The running turn was recovered" });
    });
    act(() => fireEvent.mouseEnter(pile()));
    act(() => vi.advanceTimersByTime(20000));
    expect(inPile().getByText("Saved")).toBeTruthy();
    expect(inPile().getByText("Reconnected")).toBeTruthy();
    act(() => fireEvent.mouseLeave(pile()));
    act(() => vi.advanceTimersByTime(2800 + EXIT_FALLBACK_MS));
    expect(inPile().queryByText("Saved")).toBeNull();
    expect(inPile().getByText("Reconnected")).toBeTruthy();
    act(() => vi.advanceTimersByTime(1200 + EXIT_FALLBACK_MS));
    expect(inPile().queryByText("Reconnected")).toBeNull();
  });

  it("lets a later toast leave an open toast's window alone", () => {
    vi.useFakeTimers();
    mount();
    act(() => notifyRef({ title: "Deleted 2 notifications", action: "Undo", onAction: () => {} }));
    act(() => {
      vi.advanceTimersByTime(5000);
      notifyRef("Copied");
    });
    act(() => vi.advanceTimersByTime(1000 + EXIT_FALLBACK_MS));
    expect(inPile().queryByText("Deleted 2 notifications")).toBeNull();
    expect(inPile().getByText("Copied")).toBeTruthy();
  });
});

describe("a pinned toast is never lost while its owner waits on it", () => {
  const undo = (extra = {}) => ({ id: "undo", title: "Deleted 2 notifications", action: "Undo", onAction: () => {}, ...extra });

  it("replaces its own text instead of stacking", () => {
    mount();
    act(() => {
      notifyRef(undo({ title: "Deleted “Backup failed”" }));
      notifyRef(undo());
      notifyRef(undo({ title: "Deleted 3 notifications" }));
    });
    expect(inPile().queryByText("Deleted “Backup failed”")).toBeNull();
    expect(inPile().getAllByText("Deleted 3 notifications")).toHaveLength(1);
    expect(inPile().getAllByRole("button", { name: "Undo" })).toHaveLength(1);
  });

  it("spends its full window again on every update", () => {
    vi.useFakeTimers();
    mount();
    act(() => notifyRef(undo({ title: "Deleted “Backup failed”" })));
    act(() => {
      vi.advanceTimersByTime(5000);
      notifyRef(undo());
    });
    act(() => vi.advanceTimersByTime(5000));
    expect(inPile().getByText("Deleted 2 notifications")).toBeTruthy();
    act(() => vi.advanceTimersByTime(1000 + EXIT_FALLBACK_MS));
    expect(inPile().queryByText("Deleted 2 notifications")).toBeNull();
  });

  it("is never retired by later toasts", () => {
    mount();
    act(() => {
      notifyRef(undo());
      for (const n of [1, 2, 3, 4]) notifyRef({ title: `Later ${n}`, action: "Open", onAction: () => {} });
    });
    expect(inPile().getByText("Deleted 2 notifications")).toBeTruthy();
    expect(inPile().queryByText("Later 1")).toBeNull();
    expect(inPile().queryByText("Later 2")).toBeNull();
    expect(inPile().getByText("Later 4")).toBeTruthy();
  });

  it("tells its owner to hold while the pile is fanned and to resume after", () => {
    const seen = [];
    mount();
    act(() => notifyRef(undo({ onPause: () => seen.push("pause"), onResume: () => seen.push("resume") })));
    act(() => fireEvent.mouseEnter(pile()));
    expect(seen).toEqual(["pause"]);
    act(() => fireEvent.mouseLeave(pile()));
    expect(seen).toEqual(["pause", "resume"]);
  });

  it("still tells its owner to resume when it is cleared while held", () => {
    vi.useFakeTimers();
    const seen = [];
    mount();
    act(() => notifyRef(undo({ onPause: () => seen.push("pause"), onResume: () => seen.push("resume") })));
    act(() => fireEvent.mouseEnter(pile()));
    act(() => window.notifyClear("undo"));
    act(() => vi.advanceTimersByTime(EXIT_FALLBACK_MS));
    expect(inPile().queryByText("Deleted 2 notifications")).toBeNull();
    expect(seen).toEqual(["pause", "resume"]);
  });

  it("comes back when an update lands during its exit", () => {
    vi.useFakeTimers();
    mount();
    act(() => notifyRef(undo({ title: "Deleted “Backup failed”" })));
    act(() => vi.advanceTimersByTime(6000));
    act(() => notifyRef(undo()));
    act(() => vi.advanceTimersByTime(EXIT_FALLBACK_MS + 50));
    expect(inPile().getByText("Deleted 2 notifications")).toBeTruthy();
  });

  it("keeps counting down only once the pile settles after an update while held", () => {
    vi.useFakeTimers();
    mount();
    act(() => notifyRef(undo({ title: "Deleted “Backup failed”" })));
    act(() => fireEvent.mouseEnter(pile()));
    act(() => {
      notifyRef(undo());
      vi.advanceTimersByTime(20000);
    });
    expect(inPile().getByText("Deleted 2 notifications")).toBeTruthy();
  });

  it("leaves no orphan timer behind an Undo clicked twice during the exit", () => {
    vi.useFakeTimers();
    mount();
    act(() => notifyRef(undo()));
    act(() => vi.advanceTimersByTime(6000));
    const button = inPile().getByRole("button", { name: "Undo" });
    act(() => {
      fireEvent.click(button);
      vi.advanceTimersByTime(50);
      fireEvent.click(button);
    });
    act(() => notifyRef(undo()));
    act(() => vi.advanceTimersByTime(400));
    expect(inPile().getByText("Deleted 2 notifications")).toBeTruthy();
  });

  it("asks its owner to hold again when a held toast is revived by a new delete", () => {
    const seen = [];
    mount();
    const hold = { onPause: () => seen.push("pause"), onResume: () => seen.push("resume") };
    act(() => notifyRef(undo(hold)));
    act(() => fireEvent.mouseEnter(pile()));
    act(() => notifyRef(undo({ ...hold, title: "Deleted 3 notifications" })));
    expect(seen).toEqual(["pause", "pause"]);
  });
});

describe("errors", () => {
  it("keeps an error with an action until dismissed, as an alert with a 32 px close", () => {
    vi.useFakeTimers();
    mount();
    act(() => {
      notifyRef({ title: "Couldn’t forget the connection", kind: "danger", action: "Retry", onAction: () => {} });
      notifyRef("Saved");
    });
    expect(said("assertive")).toBe("Couldn’t forget the connection");
    act(() => vi.advanceTimersByTime(60000));
    expect(inPile().queryByText("Saved")).toBeNull();
    expect(inPile().getByText("Couldn’t forget the connection")).toBeTruthy();
    fireEvent.click(inPile().getByRole("button", { name: "Dismiss" }));
    act(() => vi.advanceTimersByTime(EXIT_FALLBACK_MS));
    expect(inPile().queryByText("Couldn’t forget the connection")).toBeNull();
    expect(css).toMatch(/\.closeBtn \{[^}]*width: var\(--ctl-32\);[^}]*height: var\(--ctl-32\);/);
  });

  it("gives every error at least 6 s, and no close button without an action", () => {
    vi.useFakeTimers();
    mount();
    act(() => notifyRef({ title: "Quick failure", kind: "danger", duration: 1000 }));
    expect(inPile().queryByRole("button", { name: "Dismiss" })).toBeNull();
    act(() => vi.advanceTimersByTime(5900));
    expect(inPile().getByText("Quick failure")).toBeTruthy();
    act(() => vi.advanceTimersByTime(100 + EXIT_FALLBACK_MS));
    expect(inPile().queryByText("Quick failure")).toBeNull();
  });

  it("lets an explicit persistent toast stay", () => {
    vi.useFakeTimers();
    mount();
    act(() => notifyRef({ title: "Sticky info", persistent: true }));
    act(() => vi.advanceTimersByTime(60000));
    expect(inPile().getByText("Sticky info")).toBeTruthy();
  });

  it("evicts transient toasts before a persistent error", () => {
    mount();
    act(() => {
      notifyRef({ title: "Sticky error", kind: "danger", action: "Retry", onAction: () => {} });
      for (const n of [1, 2, 3]) notifyRef(`Info ${n}`);
    });
    expect(inPile().getByText("Sticky error")).toBeTruthy();
    expect(inPile().queryByText("Info 1")).toBeNull();
    expect(inPile().getByText("Info 3")).toBeTruthy();
  });

  it("runs its Retry and leaves", () => {
    vi.useFakeTimers();
    const retry = vi.fn();
    mount();
    act(() => notifyRef({ title: "Upload failed", kind: "danger", action: "Retry", onAction: retry }));
    fireEvent.click(inPile().getByRole("button", { name: "Retry" }));
    expect(retry).toHaveBeenCalledTimes(1);
    act(() => vi.advanceTimersByTime(EXIT_FALLBACK_MS));
    expect(inPile().queryByText("Upload failed")).toBeNull();
  });
});

describe("the info toast", () => {
  it("expires after 2.8 s without a close control", () => {
    vi.useFakeTimers();
    mount();
    act(() => notifyRef("Copied elsewhere"));
    expect(inPile().queryByRole("button", { name: "Dismiss" })).toBeNull();
    act(() => vi.advanceTimersByTime(2800 + EXIT_FALLBACK_MS));
    expect(inPile().queryByText("Copied elsewhere")).toBeNull();
  });

  it("is reachable from window.notify", () => {
    mount();
    act(() => window.notify("Save or discard your settings changes first"));
    expect(inPile().getByText("Save or discard your settings changes first")).toBeTruthy();
  });
});
