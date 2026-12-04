import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const h = vi.hoisted(() => ({ calls: [], status: { available: true, reason: "" }, text: "book the lab", fail: null, hang: false, land: null }));
vi.mock("@tauri-apps/api/core", () => ({
  invoke: vi.fn(async (cmd, args) => {
    h.calls.push([cmd, args]);
    if (cmd === "transcribe_status") return h.status;
    if (cmd === "transcribe_audio") {
      if (h.hang) return new Promise((r) => { h.land = r; });
      if (h.fail) throw h.fail;
      return { text: h.text, language: "en" };
    }
    return null;
  }),
}));

import React from "react";
import Composer, { landedRange } from "../../primitives/Composer.jsx";
import DictationWave, { barCount, barHeight, SLOW_MS, timeLeft } from "../../primitives/DictationWave.jsx";
import { blobToBase64, recorderType, useDictation } from "./useDictation.js";

class FakeRecorder {
  static isTypeSupported = (t) => t === "audio/mp4";
  static last = null;
  constructor(stream, opts) {
    this.stream = stream;
    this.mimeType = opts?.mimeType ?? "";
    this.state = "inactive";
    FakeRecorder.last = this;
  }
  start() { this.state = "recording"; }
  stop() {
    this.state = "inactive";
    this.ondataavailable?.({ data: new Blob(["hello"], { type: "audio/mp4" }) });
    this.onstop?.();
  }
}

const track = { stop: vi.fn() };

beforeEach(() => {
  h.calls = [];
  h.status = { available: true, reason: "" };
  h.text = "book the lab";
  h.fail = null;
  h.hang = false;
  globalThis.MediaRecorder = FakeRecorder;
  globalThis.navigator.mediaDevices = { getUserMedia: vi.fn(async () => ({ getTracks: () => [track] })) };
});
afterEach(() => {
  delete globalThis.MediaRecorder;
  delete globalThis.navigator.mediaDevices;
  vi.clearAllMocks();
});

function Harness({ onText = vi.fn(), onError = vi.fn(), profile = "doc", disabled = false }) {
  const d = useDictation({ profile, connectionId: "casa", onText, onError });
  return <Composer value="" onChange={() => {}} dictation={d} accent="#3899e2" disabled={disabled} />;
}

const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });

describe("dictation in the composer", () => {
  it("shows the mic only when the daemon says it can transcribe", async () => {
    render(<Harness />);
    await flush();
    expect(h.calls[0]).toEqual(["transcribe_status", { profile: "doc", connectionId: "casa" }]);
    expect(screen.getByRole("button", { name: "Dictate" })).toBeTruthy();
  });

  it("hides the mic for an older daemon or one without a speech model", async () => {
    h.status = { available: false, reason: "faster-whisper not installed" };
    render(<Harness />);
    await flush();
    expect(screen.queryByRole("button", { name: "Dictate" })).toBeNull();
  });

  it("turns the pill into cancel, a full-width wave and stop, then drops the transcript in without sending", async () => {
    const onText = vi.fn();
    render(<Harness onText={onText} />);
    await flush();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
    expect(screen.getByRole("button", { name: "Discard recording" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Dictate" })).toBeNull();
    expect(screen.getByRole("status").textContent).toBe("Recording");
    expect(document.activeElement.getAttribute("aria-label")).toBe("Stop and transcribe");
    expect(document.querySelector("textarea").hidden).toBe(true);
    expect(screen.getByRole("button", { name: "Send" }).disabled).toBe(true);
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Stop and transcribe" })); });
    await flush();
    const sent = h.calls.find(([c]) => c === "transcribe_audio")[1];
    expect(sent).toMatchObject({ profile: "doc", mime: "audio/mp4", connectionId: "casa" });
    expect(atob(sent.dataBase64)).toBe("hello");
    expect(onText).toHaveBeenCalledWith("book the lab");
    expect(track.stop).toHaveBeenCalled();
    expect(document.querySelector("textarea").hidden).toBe(false);
    expect(document.activeElement).toBe(document.querySelector("textarea"));
    expect(screen.getByRole("button", { name: "Dictate" })).toBeTruthy();
  });

  it("discards a recording from the cancel button without transcribing it", async () => {
    const onText = vi.fn();
    render(<Harness onText={onText} />);
    await flush();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Discard recording" })); });
    await flush();
    expect(h.calls.some(([c]) => c === "transcribe_audio")).toBe(false);
    expect(track.stop).toHaveBeenCalled();
    expect(onText).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Dictate" })).toBeTruthy();
  });

  it("drops a transcript that arrives after the user cancelled it", async () => {
    const onText = vi.fn();
    h.hang = true;
    render(<Harness onText={onText} />);
    await flush();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Stop and transcribe" })); });
    await flush();
    expect(screen.getByRole("status").textContent).toBe("Transcribing…");
    const spinning = screen.getByRole("button", { name: "Transcribing…" });
    expect(spinning.disabled).toBe(false);
    expect(spinning.getAttribute("aria-disabled")).toBe("true");
    await act(async () => { fireEvent.keyDown(spinning, { key: "Escape" }); });
    expect(screen.getByRole("button", { name: "Dictate" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Dictate" })).toBeTruthy();
    await act(async () => { h.land({ text: "too late" }); });
    await flush();
    expect(onText).not.toHaveBeenCalled();
  });

  it("hides the field's placeholder while listening, whatever the field's own display", () => {
    const css = readFileSync(join(import.meta.dirname, "../../primitives/Composer.module.css"), "utf8");
    expect(css).toMatch(/\.input\[hidden\],\s*\.field\[hidden\] \{\s*display: none;/);
  });

  it("says so when nothing was heard or the daemon failed, and lands nothing", async () => {
    const onText = vi.fn();
    const onError = vi.fn();
    h.text = "";
    render(<Harness onText={onText} onError={onError} />);
    await flush();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Stop and transcribe" })); });
    await flush();
    expect(onError).toHaveBeenCalledWith("No speech heard");
    h.fail = new Error("transcription-failed");
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Stop and transcribe" })); });
    await flush();
    expect(onError).toHaveBeenLastCalledWith(h.fail);
    expect(onText).not.toHaveBeenCalled();
  });

  it("reports a refused microphone and keeps the field", async () => {
    const onError = vi.fn();
    navigator.mediaDevices.getUserMedia = vi.fn(async () => { throw new Error("NotAllowedError"); });
    render(<Harness onError={onError} />);
    await flush();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
    expect(onError).toHaveBeenCalled();
    expect(document.querySelector("textarea").hidden).toBe(false);
  });

  it("opens one microphone for a double click while the permission prompt is up", async () => {
    let grant;
    navigator.mediaDevices.getUserMedia = vi.fn(() => new Promise((r) => { grant = r; }));
    render(<Harness />);
    await flush();
    const mic = screen.getByRole("button", { name: "Dictate" });
    await act(async () => { fireEvent.click(mic); });
    expect(screen.getByRole("status").textContent).toBe("Starting the microphone");
    expect(screen.queryByRole("button", { name: "Dictate" })).toBeNull();
    await act(async () => { grant({ getTracks: () => [track] }); });
    expect(navigator.mediaDevices.getUserMedia).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("status").textContent).toBe("Recording");
  });

  it("drops a recording when the chat switches profile, so its words never land in the other draft", async () => {
    const onText = vi.fn();
    const { rerender } = render(<Harness onText={onText} />);
    await flush();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
    const rec = FakeRecorder.last;
    rerender(<Harness onText={onText} profile="sam" />);
    await flush();
    expect(rec.state).toBe("inactive");
    expect(track.stop).toHaveBeenCalled();
    expect(h.calls.some(([c]) => c === "transcribe_audio")).toBe(false);
    expect(onText).not.toHaveBeenCalled();
    expect(document.querySelector("textarea").hidden).toBe(false);
  });

  it("sends nothing when the composer goes away mid-recording", async () => {
    const onText = vi.fn();
    const { unmount } = render(<Harness onText={onText} />);
    await flush();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
    unmount();
    await flush();
    expect(h.calls.some(([c]) => c === "transcribe_audio")).toBe(false);
    expect(track.stop).toHaveBeenCalled();
  });

  it("cancels with Escape and when the composer is disabled mid-recording", async () => {
    const { rerender } = render(<Harness />);
    await flush();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
    await act(async () => { fireEvent.keyDown(screen.getByRole("button", { name: "Stop and transcribe" }), { key: "Escape" }); });
    expect(screen.getByRole("button", { name: "Dictate" })).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
    rerender(<Harness disabled />);
    await flush();
    expect(h.calls.some(([c]) => c === "transcribe_audio")).toBe(false);
    expect(document.querySelector("textarea").hidden).toBe(false);
  });

  it("stops the tracks when the recorder cannot be built", async () => {
    const onError = vi.fn();
    globalThis.MediaRecorder = class { static isTypeSupported = () => false; constructor() { throw new Error("NotSupportedError"); } };
    render(<Harness onError={onError} />);
    await flush();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
    expect(track.stop).toHaveBeenCalled();
    expect(onError).toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Dictate" })).toBeTruthy();
  });

  it("keeps the recorded bars while transcribing, sweeps them, hides Send and says so after five seconds", async () => {
    h.hang = true;
    render(<Harness />);
    await flush();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
    const bars = document.querySelectorAll("[data-sweep], [class*=bars]")[0];
    const count = bars.children.length;
    vi.useFakeTimers();
    try {
      await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Stop and transcribe" })); });
      await act(async () => { await Promise.resolve(); });
      const wave = document.querySelector("[data-state=transcribing]");
      expect(wave).not.toBeNull();
      const swept = wave.querySelector("[data-sweep]");
      expect(swept.children.length).toBe(count);
      expect(swept.children[3].style.getPropertyValue("--i")).toBe("3");
      expect(screen.queryByRole("button", { name: "Send" })).toBeNull();
      expect(wave.querySelector("[data-note]")).toBeNull();
      act(() => { vi.advanceTimersByTime(SLOW_MS); });
      expect(wave.querySelector("[data-note]").textContent).toMatch(/^Still transcribing · \d:\d\d of audio$/);
    } finally {
      vi.useRealTimers();
    }
  });

  it("marks only the words that landed, after what was typed, and lets the mark go", () => {
    expect(landedRange("", "book the lab")).toEqual({ start: 0, end: 12 });
    expect(landedRange("Hi  ", "Hi book the lab")).toEqual({ start: 3, end: 15 });
    expect(landedRange("Hi", "Hi")).toBeNull();
    expect(landedRange("Hi", "Bye")).toBeNull();
  });

  it("draws the landed words under a fading mark that sits exactly under the field's text", async () => {
    function Live() {
      const [text, setText] = React.useState("Check");
      const d = useDictation({ profile: "doc", connectionId: "casa", onText: (heard) => setText((t) => t + " " + heard), onError: vi.fn() });
      return <Composer value={text} onChange={setText} dictation={d} />;
    }
    render(<Live />);
    await flush();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Stop and transcribe" })); });
    await flush();
    const mirror = document.querySelector("[data-landed]");
    expect(mirror.getAttribute("aria-hidden")).toBe("true");
    expect(mirror.querySelector("mark").textContent).toBe("book the lab");
    expect(mirror.textContent.replace("\u200b", "")).toBe(document.querySelector("textarea").value);
    const css = readFileSync(join(import.meta.dirname, "../../primitives/Composer.module.css"), "utf8");
    expect(css).toMatch(/\.mirror \{[^}]*color: transparent;/);
    expect(css).toMatch(/@keyframes landed \{[^}]*0% \{ background: transparent; \}/);
    fireEvent.change(document.querySelector("textarea"), { target: { value: "Check book the lab!" } });
    expect(document.querySelector("[data-landed]")).toBeNull();
  });

  it("keeps the newest recorded bar at the right end when the wave changes width", () => {
    let frameCb = null;
    let roCb = null;
    const realRaf = globalThis.requestAnimationFrame;
    const realRo = globalThis.ResizeObserver;
    const realMm = window.matchMedia;
    window.matchMedia = () => ({ matches: false });
    globalThis.requestAnimationFrame = (cb) => { frameCb = cb; return 1; };
    globalThis.ResizeObserver = class { constructor(cb) { roCb = cb; } observe() {} disconnect() {} };
    try {
      const level = { current: 0 };
      const { container, rerender } = render(<DictationWave level={level} state="listening" />);
      act(() => { roCb([{ contentRect: { width: 100 } }]); });
      let t = 0;
      const tick = (v) => { level.current = v; t += 100; act(() => { frameCb(t); }); };
      tick(0.1); tick(0.1); tick(1);
      const bars = () => [...container.querySelector("[class*=bars]").children];
      expect(bars().at(-1).style.height).toBe("24px");
      rerender(<DictationWave level={level} state="transcribing" />);
      act(() => { roCb([{ contentRect: { width: 160 } }]); });
      expect(bars().length).toBe(barCount(160));
      expect(bars().at(-1).style.height).toBe("24px");
      act(() => { roCb([{ contentRect: { width: 60 } }]); });
      expect(bars().at(-1).style.height).toBe("24px");
    } finally {
      globalThis.requestAnimationFrame = realRaf;
      globalThis.ResizeObserver = realRo;
      window.matchMedia = realMm;
    }
  });

  it("marks nothing when a profile switch swaps the draft under an unfinished dictation", async () => {
    function Switching({ profile, draft }) {
      const d = useDictation({ profile, connectionId: "casa", onText: vi.fn(), onError: vi.fn() });
      return <Composer value={draft} onChange={() => {}} dictation={d} />;
    }
    const { rerender } = render(<Switching profile="doc" draft="" />);
    await flush();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
    rerender(<Switching profile="sam" draft="sam's saved draft" />);
    await flush();
    expect(document.querySelector("[data-landed]")).toBeNull();
  });

  it("lays the mirror over the field without sizing it, so a long draft keeps its cap", () => {
    const css = readFileSync(join(import.meta.dirname, "../../primitives/Composer.module.css"), "utf8");
    expect(css).toMatch(/\.field \{[^}]*position: relative;/);
    expect(css).toMatch(/\.mirror \{[^}]*position: absolute;\s*inset: 0;/);
  });

  it("counts down the last thirty seconds before the cap", () => {
    expect(timeLeft(200)).toBeNull();
    expect(timeLeft(271)).toBe("29s left");
    expect(timeLeft(400)).toBe("0s left");
  });

  it("fits the wave's bars to its width and draws silence as dots", () => {
    expect(barCount(0)).toBe(64);
    expect(barCount(500)).toBe(100);
    expect(barHeight(0)).toBe(2);
    expect(barHeight(0.5)).toBe(12);
    expect(barHeight(3)).toBe(24);
  });

  it("picks a type the recorder supports and encodes the audio as base64", async () => {
    expect(recorderType(FakeRecorder)).toBe("audio/mp4");
    expect(recorderType(null)).toBe("");
    expect(await blobToBase64(new Blob(["hi"]))).toBe(btoa("hi"));
  });
});
