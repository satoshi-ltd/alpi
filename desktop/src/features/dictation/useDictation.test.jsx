import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";

const h = vi.hoisted(() => ({}));
const RESET = { calls: [], plan: { language: "es", bytes: 0 }, text: "book the lab", fail: null, hang: false, land: null, warning: null, pushed: null, prepare: null, progress: { done: 0, total: 0 } };
vi.mock("@tauri-apps/api/core", () => ({
  invoke: vi.fn(async (cmd, args) => {
    h.calls.push([cmd, args]);
    if (cmd === "speech_plan") return h.plan;
    if (cmd === "speech_prepare") return h.prepare ? h.prepare() : null;
    if (cmd === "speech_progress") return h.progress;
    if (cmd === "dictation_start") return 7;
    if (cmd === "dictation_push") return h.pushed ? h.pushed(args) : null;
    if (cmd === "dictation_finish") {
      if (h.hang) return new Promise((r) => { h.land = r; });
      if (h.fail) throw h.fail;
      return { text: h.text, language: "en", ...(h.warning ? { warning: h.warning } : {}) };
    }
    return null;
  }),
}));

import React from "react";
import Composer, { landedRange } from "../../primitives/Composer.jsx";
import DictationWave, { barCount, barHeight, SLOW_MS, timeLeft } from "../../primitives/DictationWave.jsx";
import { peakOf, toBase64Pcm } from "./pcm.js";
import { PROGRESS_MS, useDictation } from "./useDictation.js";

class FakeContext {
  constructor() {
    this.sampleRate = 48000;
    this.audioWorklet = { addModule: vi.fn(async () => {}) };
    this.close = vi.fn(async () => {});
    this.resume = vi.fn(async () => {});
    FakeContext.last = this;
  }
  createMediaStreamSource() { return { connect: vi.fn() }; }
}

class FakeTap {
  constructor() {
    this.port = { onmessage: null };
    FakeTap.last = this;
  }
}
const say = (...values) => act(async () => { FakeTap.last.port.onmessage?.({ data: Float32Array.from(values) }); });
const called = (cmd) => h.calls.filter(([c]) => c === cmd).map(([, args]) => args);
const track = { stop: vi.fn() };

beforeEach(() => {
  Object.assign(h, RESET, { calls: [] });
  globalThis.AudioContext = FakeContext;
  globalThis.AudioWorkletNode = FakeTap;
  globalThis.navigator.mediaDevices = { getUserMedia: vi.fn(async () => ({ getTracks: () => [track] })) };
});
afterEach(() => {
  delete globalThis.AudioContext;
  delete globalThis.AudioWorkletNode;
  delete globalThis.navigator.mediaDevices;
  vi.clearAllMocks();
});

function Harness({ onText = vi.fn(), onError = vi.fn(), onWarning = vi.fn(), profile = "doc", disabled = false }) {
  const d = useDictation({ profile, connectionId: "casa", onText, onError, onWarning });
  return <Composer value="" onChange={() => {}} dictation={d} accent="#3899e2" disabled={disabled} />;
}

const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });

describe("dictation in the composer", () => {
  it("shows the mic without asking the daemon anything", async () => {
    render(<Harness />);
    await flush();
    expect(h.calls).toEqual([]);
    expect(screen.getByRole("button", { name: "Dictate" })).toBeTruthy();
  });

  it("hides the mic where the webview cannot capture audio", async () => {
    delete globalThis.AudioWorkletNode;
    render(<Harness />);
    await flush();
    expect(screen.queryByRole("button", { name: "Dictate" })).toBeNull();
  });

  it("shows the words while they are spoken, the unsettled ones apart, beside the draft", async () => {
    h.pushed = () => ({ type: "text", final: "Book the lab.", open: "for tues" });
    function Drafting() {
      const d = useDictation({ profile: "doc", onText: vi.fn(), onError: vi.fn() });
      return <Composer value="Hi " onChange={() => {}} dictation={d} />;
    }
    render(<Drafting />);
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
    expect(document.querySelector("[data-dictation-text]")).toBeNull();
    await say(0.5, -0.5);
    const text = document.querySelector("[data-dictation-text]");
    expect(text.textContent).toBe("Hi Book the lab. for tues");
    expect(text.querySelector("span").textContent).toBe("for tues");
    expect(document.querySelector("[data-compact]")).not.toBeNull();
    expect(called("dictation_start")).toEqual([{ language: "es", rate: 48000 }]);
    expect(called("dictation_push")[0]).toEqual({ id: 7, data: toBase64Pcm([Float32Array.of(0.5, -0.5)]) });
  });

  it("keeps the audio in order: one push at a time, everything heard before finishing", async () => {
    const waiting = [];
    h.pushed = () => new Promise((r) => { waiting.push(r); });
    const onText = vi.fn();
    render(<Harness onText={onText} />);
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
    await say(0.1);
    await say(0.2);
    await say(0.3);
    expect(called("dictation_push").length).toBe(1);
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Finish dictation" })); });
    expect(called("dictation_finish")).toEqual([]);
    await act(async () => { waiting.shift()(null); });
    await flush();
    expect(called("dictation_push")[1].data).toBe(toBase64Pcm([Float32Array.of(0.2, 0.3)]));
    await act(async () => { waiting.shift()(null); });
    await flush();
    expect(called("dictation_finish")).toEqual([{ id: 7 }]);
    expect(onText).toHaveBeenCalledWith("book the lab");
  });

  it("downloads the speech model first, shows how far it is, and opens the microphone only then", async () => {
    let ready;
    h.plan = { language: "es", bytes: 38_000_000 };
    h.prepare = () => new Promise((r) => { ready = r; });
    h.progress = { done: 19_000_000, total: 38_000_000 };
    vi.useFakeTimers();
    try {
      render(<Harness />);
      await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
      expect(document.querySelector("[data-note]").textContent).toBe("Downloading speech model · 0%");
      await act(async () => { await vi.advanceTimersByTimeAsync(PROGRESS_MS); });
      expect(document.querySelector("[data-note]").textContent).toBe("Downloading speech model · 50%");
      expect(navigator.mediaDevices.getUserMedia).not.toHaveBeenCalled();
      await act(async () => { ready(); await vi.advanceTimersByTimeAsync(0); });
      expect(screen.getByRole("status").textContent).toBe("Recording");
    } finally {
      vi.useRealTimers();
    }
  });

  it("stops the download when it is cancelled and never opens the microphone", async () => {
    let ready;
    h.plan = { language: "es", bytes: 38_000_000 };
    h.prepare = () => new Promise((r) => { ready = r; });
    render(<Harness />);
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Cancel download" })); });
    expect(called("speech_prepare_cancel").length).toBe(1);
    await act(async () => { ready(); });
    await flush();
    expect(navigator.mediaDevices.getUserMedia).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Dictate" })).toBeTruthy();
  });

  it("turns the pill into cancel, a full-width wave and stop, then drops the transcript in without sending", async () => {
    const onText = vi.fn();
    render(<Harness onText={onText} />);
    await flush();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
    expect(screen.getByRole("button", { name: "Discard recording" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Dictate" })).toBeNull();
    expect(screen.getByRole("status").textContent).toBe("Recording");
    expect(document.activeElement.getAttribute("aria-label")).toBe("Finish dictation");
    expect(document.querySelector("textarea").hidden).toBe(true);
    expect(screen.getByRole("button", { name: "Send" }).disabled).toBe(true);
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Finish dictation" })); });
    await flush();
    expect(called("dictation_finish")).toEqual([{ id: 7 }]);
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
    expect(called("dictation_finish").length > 0).toBe(false);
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
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Finish dictation" })); });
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

  it("says so when nothing was heard or the engine failed, and lands nothing", async () => {
    const onText = vi.fn();
    const onError = vi.fn();
    h.text = "";
    render(<Harness onText={onText} onError={onError} />);
    await flush();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Finish dictation" })); });
    await flush();
    expect(onError).toHaveBeenCalledWith("No speech heard");
    h.fail = new Error("the speech engine failed");
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Finish dictation" })); });
    await flush();
    expect(onError).toHaveBeenLastCalledWith(h.fail);
    expect(onText).not.toHaveBeenCalled();
  });

  it("lands the words even when the heard language's model could not be downloaded, and says so", async () => {
    const onText = vi.fn();
    const onWarning = vi.fn();
    h.warning = "cannot download the speech model: status 503";
    render(<Harness onText={onText} onWarning={onWarning} />);
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Finish dictation" })); });
    await flush();
    expect(onText).toHaveBeenCalledWith("book the lab");
    expect(onWarning).toHaveBeenCalledWith(h.warning);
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
    rerender(<Harness onText={onText} profile="sam" />);
    await flush();
    expect(called("dictation_cancel")).toEqual([{ id: 7 }]);
    expect(track.stop).toHaveBeenCalled();
    expect(called("dictation_finish").length > 0).toBe(false);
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
    expect(called("dictation_finish").length > 0).toBe(false);
    expect(track.stop).toHaveBeenCalled();
  });

  it("cancels with Escape and when the composer is disabled mid-recording", async () => {
    const { rerender } = render(<Harness />);
    await flush();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
    await act(async () => { fireEvent.keyDown(screen.getByRole("button", { name: "Finish dictation" }), { key: "Escape" }); });
    expect(screen.getByRole("button", { name: "Dictate" })).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Dictate" })); });
    rerender(<Harness disabled />);
    await flush();
    expect(called("dictation_finish").length > 0).toBe(false);
    expect(document.querySelector("textarea").hidden).toBe(false);
  });

  it("stops the tracks when the audio tap cannot be built", async () => {
    const onError = vi.fn();
    globalThis.AudioWorkletNode = class { constructor() { throw new Error("NotSupportedError"); } };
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
      await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Finish dictation" })); });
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
    await act(async () => { fireEvent.click(screen.getByRole("button", { name: "Finish dictation" })); });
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

  it("encodes the audio as sixteen-bit samples and clips what is too loud", () => {
    const bytes = Uint8Array.from(atob(toBase64Pcm([Float32Array.of(0, 0.5), Float32Array.of(-1, 2)])), (c) => c.charCodeAt(0));
    expect([...new Int16Array(bytes.buffer)]).toEqual([0, 16384, -32768, 32767]);
    expect(peakOf(Float32Array.of(0, -0.25))).toBe(0.5);
  });
});
