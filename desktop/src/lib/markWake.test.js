import { describe, expect, it } from "vitest";

import { EXPRESSIONS, MOTION_MIN, SHAPE_ORDER, SHAPES, STILL } from "../../../common/agentMarks.mjs";
import { eyePair } from "../../../common/markEyes.mjs";
import { WAKE_FILL_MS, WAKE_INK_FROM, WAKE_KEYS, WAKE_MIN_PX, WAKE_MS, canWake, wakeEyesWhite, wakeFill, wakeRing, wakeStart } from "../../../common/markWake.mjs";

function outline(d) {
  const nums = d.match(/-?\d+\.?\d*/g).map(Number);
  const pts = [[nums[0], nums[1]]];
  for (let i = 2; i + 6 <= nums.length; i += 6) {
    const [x0, y0] = pts.at(-1);
    const [x1, y1, x2, y2, x3, y3] = nums.slice(i, i + 6);
    for (let k = 1; k <= 8; k++) {
      const t = k / 8;
      const u = 1 - t;
      pts.push([u ** 3 * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t ** 3 * x3, u ** 3 * y0 + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t ** 3 * y3]);
    }
  }
  return pts;
}

function inside([x, y], poly) {
  let hit = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i];
    const [xj, yj] = poly[j];
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) hit = !hit;
  }
  return hit;
}

describe("wake keys", () => {
  it("has a containment check that can say no", () => {
    const poly = outline(SHAPES.round.d);
    expect(inside([-10, -10], poly)).toBe(false);
    expect(inside([50, 50], poly)).toBe(true);
  });

  it("run from the paused sleepy eyes to exactly the idle still, over the wake time", () => {
    expect(WAKE_KEYS[0].slice(1)).toEqual(STILL.paused.slice(1));
    expect(WAKE_KEYS.at(-1).slice(1)).toEqual(STILL.idle.slice(1));
    expect(WAKE_KEYS[0][0]).toBe(0);
    expect(WAKE_KEYS.at(-1)[0]).toBe(1);
    for (let i = 1; i < WAKE_KEYS.length; i++) expect(WAKE_KEYS[i][0]).toBeGreaterThan(WAKE_KEYS[i - 1][0]);
    expect(WAKE_MS).toBe(480);
  });

  it("open through a blink to rest with a 10 % pop, in the expressions the marks already have", () => {
    const names = WAKE_KEYS.map((key) => key[3][0]);
    expect(names).toEqual(["sleepy", "sleepy", "blink", "rest", "rest", "rest"]);
    expect(names.every((name) => EXPRESSIONS[name])).toBe(true);
    expect(Math.max(...WAKE_KEYS.map((key) => key[3][1]))).toBe(1.1);
    expect(WAKE_KEYS.every((key) => key[3][0] === key[4][0] && key[3][1] === key[4][1])).toBe(true);
  });

  it("peaks the eyes at the times of the board: filled by 120 ms, open by 280 ms, settled by 480 ms", () => {
    const at = (name, scale) => WAKE_KEYS.find((key) => key[3][0] === name && key[3][1] === scale)[0] * WAKE_MS;
    expect(at("sleepy", 1)).toBe(0);
    expect(WAKE_KEYS[1][0] * WAKE_MS).toBeCloseTo(WAKE_FILL_MS, 6);
    expect(at("blink", 1)).toBeCloseTo(200, 6);
    expect(at("rest", 1.1)).toBeCloseTo(280, 6);
  });

  it.each([...SHAPE_ORDER, "alpi-twin", "alpi-twin-small"])("keeps both eyes inside the body of %s in every key, from 20 px up", (name) => {
    const spec = SHAPES[name];
    const poly = outline(spec.d);
    const sizes = name === "alpi-twin-small" ? [20] : name === "alpi-twin" ? [24, 40, 72] : [20, 28, 40, 72];
    for (const size of sizes) {
      for (let i = 0; i < WAKE_KEYS.length; i++) {
        const pair = eyePair(spec, size, WAKE_KEYS[i]);
        for (const eye of pair) for (const point of eye) expect(inside(point, poly), `${name} ${size}px key ${i}`).toBe(true);
        if (i > 0) {
          const before = eyePair(spec, size, WAKE_KEYS[i - 1]);
          pair.forEach((eye, side) => eye.forEach((point, p) => {
            const mid = [(point[0] + before[side][p][0]) / 2, (point[1] + before[side][p][1]) / 2];
            expect(inside(mid, poly), `${name} ${size}px between ${i - 1} and ${i}`).toBe(true);
          }));
        }
      }
    }
  });
});

describe("wake timing", () => {
  it("fills the body over the fill time, fades the outline the same way, and shows the paper eyes only near the end", () => {
    expect(wakeFill(0)).toBe(0);
    expect(wakeFill(WAKE_FILL_MS / 2)).toBe(0.5);
    expect(wakeFill(WAKE_FILL_MS)).toBe(1);
    expect(wakeFill(WAKE_MS)).toBe(1);
    expect(wakeRing(WAKE_FILL_MS / 2, "paused")).toBe(0.5);
    expect(wakeRing(0, "born")).toBe(0);
    expect(wakeEyesWhite(WAKE_FILL_MS * WAKE_INK_FROM)).toBe(0);
    expect(wakeEyesWhite(WAKE_FILL_MS)).toBe(1);
  });

  it("starts a wake only when a paused mark becomes idle, or when it is asked to be born", () => {
    expect(wakeStart({ before: "paused", state: "idle" })).toBe("paused");
    expect(wakeStart({ before: "working", state: "idle" })).toBeNull();
    expect(wakeStart({ before: "paused", state: "working" })).toBeNull();
    expect(wakeStart({ before: null, state: "idle", born: true })).toBe("born");
    expect(wakeStart({ before: "idle", state: "idle" })).toBeNull();
  });

  it("plays only for an idle mark of at least the motion size, with motion allowed and the window in front", () => {
    const ok = { state: "idle", px: MOTION_MIN };
    expect(WAKE_MIN_PX).toBe(MOTION_MIN);
    expect(canWake(ok)).toBe(true);
    expect(canWake({ ...ok, px: MOTION_MIN - 1 })).toBe(false);
    expect(canWake({ ...ok, state: "working" })).toBe(false);
    expect(canWake({ ...ok, still: true })).toBe(false);
    expect(canWake({ ...ok, reduced: true })).toBe(false);
    expect(canWake({ ...ok, awake: false })).toBe(false);
  });
});
