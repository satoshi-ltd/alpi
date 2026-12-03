import { readFileSync } from "node:fs";
import { join } from "node:path";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { motionTokens } from "../../../common/tokens.mjs";
import { SPRING_MS } from "../../../common/springs.mjs";
import { PRESSABLE, RELEASE_MS, installPress, pressMotion, restingRect } from "./press.js";

const css = (f) => readFileSync(join(import.meta.dirname, "..", f), "utf8");

let uninstall;
beforeEach(() => {
  vi.useFakeTimers();
  document.body.innerHTML = `
    <button id="b"><span id="inner">Save</span></button>
    <button id="off" disabled>Off</button>
    <div data-no-press><button id="quiet">Quiet</button></div>
    <div role="menuitem" id="item"><button id="nested">x</button></div>
    <a href="#" id="link">Link</a>
    <div id="plain">text</div>`;
  uninstall = installPress(document, window);
});
afterEach(() => {
  uninstall();
  vi.useRealTimers();
});

const down = (el, button = 0) => el.dispatchEvent(new PointerEvent("pointerdown", { bubbles: true, button }));
const up = (el) => el.dispatchEvent(new PointerEvent("pointerup", { bubbles: true }));
const $ = (id) => document.getElementById(id);

describe("one press for every pressable", () => {
  it("sinks the pressable under the pointer and lets it spring back on release", () => {
    down($("inner"));
    expect($("b").dataset.press).toBe("down");
    up($("inner"));
    expect($("b").dataset.press).toBe("up");
    vi.advanceTimersByTime(RELEASE_MS);
    expect($("b").dataset.press).toBeUndefined();
  });

  it("keeps the release attribute for the whole pop spring", () => {
    expect(RELEASE_MS).toBeGreaterThanOrEqual(SPRING_MS.pop);
  });

  it("ignores disabled controls, opted-out regions, non-pressables and secondary buttons", () => {
    down($("off"));
    down($("quiet"));
    down($("plain"));
    down($("b"), 2);
    for (const id of ["off", "quiet", "plain", "b"]) expect($(id).dataset.press).toBeUndefined();
  });

  it("presses only the innermost pressable", () => {
    down($("nested"));
    expect($("nested").dataset.press).toBe("down");
    expect($("item").dataset.press).toBeUndefined();
  });

  it("covers links, menu items and roles, not only buttons", () => {
    for (const sel of ["button", "a[href]", '[role="menuitem"]', '[role="option"]', '[role="tab"]']) expect(PRESSABLE).toContain(sel);
    down($("link"));
    expect($("link").dataset.press).toBe("down");
  });

  it("presses from the keyboard too, Space and Enter on the focused control", () => {
    $("b").focus();
    $("b").dispatchEvent(new KeyboardEvent("keydown", { bubbles: true, key: " " }));
    expect($("b").dataset.press).toBe("down");
    $("b").dispatchEvent(new KeyboardEvent("keyup", { bubbles: true, key: " " }));
    expect($("b").dataset.press).toBe("up");
  });

  it("sinks the whole label of a drawn checkbox, from the pointer and from Space on its hidden input", () => {
    document.body.insertAdjacentHTML("beforeend", `
      <label id="lbl"><input id="hidden" type="checkbox" style="opacity:0"><span role="checkbox" id="drawn" aria-checked="false"></span> may add devices</label>
      <label id="offlbl"><input type="checkbox" disabled><span role="checkbox" id="offdrawn"></span> off</label>
      <label id="search"><input id="field" type="search"></label>`);
    down($("drawn"));
    expect($("lbl").dataset.press).toBe("down");
    expect($("drawn").dataset.press).toBeUndefined();
    up($("drawn"));
    vi.advanceTimersByTime(RELEASE_MS);
    $("hidden").focus();
    $("hidden").dispatchEvent(new KeyboardEvent("keydown", { bubbles: true, key: " " }));
    expect($("lbl").dataset.press).toBe("down");
    down($("offdrawn"));
    down($("field"));
    expect($("offlbl").dataset.press).toBeUndefined();
    expect($("search").dataset.press).toBeUndefined();
  });

  it("sinks the row, not the radio drawn inside it, and a lone drawn control still sinks itself", () => {
    document.body.insertAdjacentHTML("beforeend", `
      <button role="menuitemradio" id="row"><span role="radio" id="dot"></span> All profiles</button>
      <span role="checkbox" id="lone" tabindex="0"></span>
      <span role="switch" id="bare"></span>`);
    down($("dot"));
    expect($("row").dataset.press).toBe("down");
    expect($("dot").dataset.press).toBeUndefined();
    down($("bare"));
    expect($("bare").dataset.press).toBe("down");
  });

  it("leaves a row still while its text field takes a click or a selection", () => {
    document.body.insertAdjacentHTML("beforeend", `
      <div role="button" id="conn"><input id="rename" value="casa"><textarea id="note"></textarea><span contenteditable="true" id="edit">x</span><span id="name">casa</span></div>`);
    for (const id of ["rename", "note", "edit"]) down($(id));
    expect($("conn").dataset.press).toBeUndefined();
    down($("name"));
    expect($("conn").dataset.press).toBe("down");
  });

  it("lets a mouse-only click area opt in", () => {
    document.body.insertAdjacentHTML("beforeend", `<span data-pressable id="area"><b id="txt">Review</b></span>`);
    down($("txt"));
    expect($("area").dataset.press).toBe("down");
  });

  it("releases a held press when the window loses focus", () => {
    down($("b"));
    window.dispatchEvent(new Event("blur"));
    expect($("b").dataset.press).toBe("up");
  });
});

describe("the sink itself", () => {
  let calls;
  let anims;
  beforeEach(() => {
    calls = [];
    anims = [];
    document.documentElement.style.setProperty("--press-scale", "0.96");
    document.documentElement.style.setProperty("--dur-press", "100ms");
    document.documentElement.style.setProperty("--ease-enter", "cubic-bezier(.2, .7, .2, 1)");
    document.documentElement.style.setProperty("--dur-pop", "339ms");
    document.documentElement.style.setProperty("--spring-pop", "linear(0, 1.04, 1)");
    Element.prototype.animate = function animate(frames, timing) {
      const anim = { el: this, frames, timing, cancel: vi.fn(), onfinish: null };
      calls.push(anim);
      anims.push(anim);
      return anim;
    };
  });
  afterEach(() => {
    delete Element.prototype.animate;
    document.documentElement.removeAttribute("style");
  });

  it("reads its numbers from the press tokens on the element", () => {
    expect(pressMotion($("b"), window)).toEqual({
      scale: 0.96,
      down: { duration: 100, easing: "cubic-bezier(.2, .7, .2, 1)" },
      up: { duration: 339, easing: "linear(0, 1.04, 1)" },
    });
  });

  it("sinks over the press curve, then comes back on the pop spring and lets go of the element", () => {
    down($("b"));
    expect(calls).toHaveLength(1);
    expect(calls[0].frames).toEqual([{ scale: "1" }, { scale: "0.96" }]);
    expect(calls[0].timing).toEqual({ duration: 100, easing: "cubic-bezier(.2, .7, .2, 1)", fill: "forwards" });
    up($("b"));
    expect(calls).toHaveLength(2);
    expect(calls[0].cancel).toHaveBeenCalled();
    expect(calls[1].frames.at(-1)).toEqual({ scale: "1" });
    expect(calls[1].timing).toEqual({ duration: 339, easing: "linear(0, 1.04, 1)", fill: "forwards" });
    calls[1].onfinish();
    expect(calls[1].cancel).toHaveBeenCalled();
  });

  it("falls back to a plain curve when the engine refuses the spring easing", () => {
    const real = Element.prototype.animate;
    Element.prototype.animate = function animate(frames, timing) {
      if (timing.easing.startsWith("linear(")) throw new TypeError("bad easing");
      return real.call(this, frames, timing);
    };
    down($("b"));
    up($("b"));
    expect(calls.at(-1).timing.easing).toBe("ease-out");
  });

  it("does not animate at all when reduced motion flattens the press scale", () => {
    document.documentElement.style.setProperty("--press-scale", "1");
    down($("b"));
    up($("b"));
    expect(calls).toHaveLength(0);
    expect($("b").dataset.press).toBe("up");
  });

  it("drops the sink of a control that left the page while held", () => {
    down($("b"));
    $("b").remove();
    up(document.body);
    expect(calls).toHaveLength(1);
    expect(calls[0].cancel).toHaveBeenCalled();
  });
});

describe("measuring a pressed control", () => {
  const box = { left: 104, top: 10.8, right: 296, bottom: 49.2, width: 192, height: 38.4 };
  const el = { getBoundingClientRect: () => box };

  it("undoes the control's own sink around its centre", () => {
    const rect = restingRect(el, { getComputedStyle: () => ({ scale: "0.96" }) });
    expect(rect.width).toBeCloseTo(200, 5);
    expect(rect.height).toBeCloseTo(40, 5);
    expect(rect.left).toBeCloseTo(100, 5);
    expect(rect.top).toBeCloseTo(10, 5);
    expect(rect.right).toBeCloseTo(300, 5);
    expect(rect.bottom).toBeCloseTo(50, 5);
  });

  it("returns the drawn box untouched for a control at rest", () => {
    expect(restingRect(el, { getComputedStyle: () => ({ scale: "none" }) })).toBe(box);
    expect(restingRect(el, { getComputedStyle: () => ({}) })).toBe(box);
  });
});

describe("the press styles", () => {
  const tokens = css("styles/tokens.css");
  const ds = css("styles/design-system.css");
  const decl = (text, name) => text.match(new RegExp(`${name}:\\s*([^;]+);`))?.[1]?.trim();

  it("takes its numbers from the shared press tokens", () => {
    expect(decl(tokens, "--dur-press")).toBe(`${motionTokens.press.ms}ms`);
    expect(Number(decl(tokens, "--press-scale"))).toBe(motionTokens.press.scale);
    expect(Number(decl(tokens, "--squash-x"))).toBe(motionTokens.press.squash.x);
    expect(Number(decl(tokens, "--squash-y"))).toBe(motionTokens.press.squash.y);
  });

  it("leaves every control's own transitions alone: no global press rule in the stylesheet", () => {
    expect(ds).not.toMatch(/\[data-press/);
    expect(ds).not.toMatch(/transition:[^;]*scale[^;]*!important/);
  });

  it("stays still under reduced motion", () => {
    const reduced = tokens.match(/@media \(prefers-reduced-motion: reduce\)\s*\{\s*:root\s*\{([\s\S]*?)\}/)?.[1] ?? "";
    for (const name of ["--press-scale", "--squash-x", "--squash-y"]) expect(decl(reduced, name)).toBe("1");
  });

  it("squashes a pinned tile's mark onto its base while held", () => {
    const sidebar = css("features/Sidebar.module.css");
    expect(sidebar).toMatch(/\.tile\[data-press\] \.tileMark\s*\{\s*transform-origin: 50% 100%;/);
    expect(sidebar).toMatch(/\.tile\[data-press="down"\] \.tileMark\s*\{\s*scale: var\(--squash-x\) var\(--squash-y\);/);
  });

  it("is installed in the main window and the tray", () => {
    expect(css("bootstrap.jsx")).toMatch(/installPress\(\);/);
    expect(css("tray/main.jsx")).toMatch(/installPress\(\);/);
  });
});
