import { describe, expect, it } from 'vitest';

import { SHAPES, STILL } from '../../../common/agentMarks.mjs';
import { WAKE_FILL_MS, WAKE_KEYS, WAKE_MS } from '../../../common/markWake.mjs';
import { eyePair, eyesPath, parallax, stillEyes, stillPose } from './agentMark';
import { wakeEyes, wakeFrame, wakeLevels, wakeTrack } from './wakeMark';

const spec = SHAPES.bell;
const SIZE = 72;
const shift = parallax(stillPose('idle', SIZE));
const track = wakeTrack(spec, SIZE);
const frame = (ms, start = 'paused') => wakeFrame(track, spec, ms, start, shift);

describe('wake frame', () => {
  it('starts as the paused drawing: outline in, body out, sleepy eyes in neutral ink', () => {
    const f = frame(0);
    expect(f.ring).toBe(1);
    expect(f.fill).toBe(0);
    expect(f.white).toBe(0);
    expect(f.d).toBe(eyesPath(eyePair(spec, SIZE, WAKE_KEYS[0]), spec, shift));
  });

  it('fills the body and fades the outline over the fill time, and shows the paper eyes only near its end', () => {
    expect(frame(WAKE_FILL_MS / 2)).toMatchObject({ ring: 0.5, fill: 0.5, white: 0 });
    expect(frame(WAKE_FILL_MS)).toMatchObject({ ring: 0, fill: 1, white: 1 });
    expect(frame(WAKE_FILL_MS * 0.95).white).toBeCloseTo(0.667, 2);
  });

  it('draws no outline at all for a profile that is born', () => {
    for (const ms of [0, 30, WAKE_FILL_MS, WAKE_MS]) expect(frame(ms, 'born').ring).toBe(0);
    expect(frame(0, 'born').fill).toBe(0);
  });

  it('ends exactly on the idle still eyes, with the held turn, and stays there past the end', () => {
    const rest = eyesPath(stillEyes(spec, SIZE, 'idle'), spec, shift);
    expect(frame(WAKE_MS).d).toBe(rest);
    expect(frame(WAKE_MS + 500).d).toBe(rest);
    expect(frame(WAKE_MS)).toMatchObject({ ring: 0, fill: 1, white: 1 });
  });

  it('passes through every key at its time, and moves between them', () => {
    for (const key of WAKE_KEYS.slice(0, -1)) {
      expect(frame(key[0] * WAKE_MS).d).toBe(eyesPath(eyePair(spec, SIZE, key), spec, shift));
    }
    expect(frame(0).d).toBe(frame(WAKE_FILL_MS * 0.5).d);
    expect(frame(WAKE_FILL_MS).d).not.toBe(frame(160).d);
    expect(frame(240).d).not.toBe(frame(280).d);
  });

  it('clamps a time before the start', () => {
    expect(frame(-50)).toEqual(frame(0));
  });

  it('shares its last key with the idle still, so the hand-over is not a change', () => {
    expect(WAKE_KEYS.at(-1).slice(1)).toEqual(STILL.idle.slice(1));
  });
});

describe('wake pieces', () => {
  it('give the same values as the whole frame, so the opacity channels need no eye path', () => {
    for (const ms of [0, 60, 120, 200, 280, 400, 480, 600]) {
      const whole = frame(ms);
      expect(wakeLevels(ms, 'paused')).toEqual({ fill: whole.fill, ring: whole.ring, white: whole.white });
      expect(wakeEyes(track, spec, ms, shift)).toBe(whole.d);
    }
  });
});
