import { describe, expect, it } from 'vitest';

import { springConfig } from '../../../common/springs.mjs';
import { EXIT_SPRING, POP_SPRING, SHEET_EXIT_MS, SPRING_MS, SURFACE_SPRING, UNMOUNT_BUFFER } from './springs';

const FRAME = 1 / 60;

function reanimatedEndsAt({ stiffness: k, damping: c, mass: m, energyThreshold }, from, velocity = 0) {
  const zeta = c / (2 * Math.sqrt(k * m));
  const w0 = Math.sqrt(k / m);
  const w1 = w0 * Math.sqrt(Math.max(0, 1 - zeta * zeta));
  let x = from;
  let v = velocity;
  const e0 = 0.5 * k * from * from + 0.5 * m * velocity * velocity;
  for (let frame = 1; frame < 600; frame += 1) {
    if (zeta < 1) {
      const env = Math.exp(-zeta * w0 * FRAME);
      const s = Math.sin(w1 * FRAME);
      const co = Math.cos(w1 * FRAME);
      const nx = env * (s * ((v + zeta * w0 * x) / w1) + x * co);
      v = -zeta * w0 * nx + env * (co * (v + zeta * w0 * x) - w1 * x * s);
      x = nx;
    } else {
      const env = Math.exp(-w0 * FRAME);
      const nx = env * (x + (v + w0 * x) * FRAME);
      v = env * -w0 * (x + (v + w0 * x) * FRAME) + env * (v + w0 * x);
      x = nx;
    }
    if ((0.5 * k * x * x + 0.5 * m * v * v) / e0 <= energyThreshold) return frame * FRAME * 1000;
  }
  return Infinity;
}

describe('Reanimated presets end where the shared springs settle', () => {
  it('finishes a closing sheet before the modal handoff fires', () => {
    expect(reanimatedEndsAt(EXIT_SPRING, 900)).toBeLessThanOrEqual(SHEET_EXIT_MS + UNMOUNT_BUFFER);
    expect(reanimatedEndsAt(EXIT_SPRING, 870, 1600)).toBeLessThanOrEqual(SHEET_EXIT_MS + UNMOUNT_BUFFER);
  });

  it('finishes the exit within two frames of its settle time, and leaves entrances their full smooth tail', () => {
    expect(reanimatedEndsAt(EXIT_SPRING, 900)).toBeLessThanOrEqual(SPRING_MS.exit + FRAME * 1000 * 2);
    expect(SURFACE_SPRING.energyThreshold).toBeUndefined();
    expect(POP_SPRING.energyThreshold).toBeUndefined();
  });

  it('would run long past the handoff with Reanimated’s default threshold', () => {
    expect(reanimatedEndsAt({ ...EXIT_SPRING, energyThreshold: 6e-9 }, 900)).toBeGreaterThan(SHEET_EXIT_MS + UNMOUNT_BUFFER);
  });
});

describe('the toast rests when it looks gone', () => {
  const restsAt = (from, displacement, speed) => {
    const { stiffness } = springConfig('exit');
    const w = Math.sqrt(stiffness);
    for (let t = 0; t < 2; t += 0.001) {
      const x = from * (1 + w * t) * Math.exp(-w * t);
      const v = from * w * w * t * Math.exp(-w * t);
      if (Math.abs(x) <= displacement && Math.abs(v) <= speed) return t * 1000;
    }
    return Infinity;
  };

  it('lets the slide and the fade rest near the exit settle time with travel-scaled thresholds', () => {
    expect(restsAt(140, 0.5, 5)).toBeLessThanOrEqual(SPRING_MS.exit + 80);
    expect(restsAt(1, 0.005, 0.05)).toBeLessThanOrEqual(SPRING_MS.exit + 80);
    expect(restsAt(140, 0.001, 0.001)).toBeGreaterThan(SPRING_MS.exit + 200);
  });
});
