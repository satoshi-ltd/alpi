import { describe, expect, it } from 'vitest';

import { appendDictated, barCount, barHeight, dictationClock, meteringToLevel, pushLevel, timeLeft, WAVE_BARS } from './dictation';

describe('dictation helpers', () => {
  it('maps the recorder metering in dB to a 0..1 level', () => {
    expect(meteringToLevel(-160)).toBe(0);
    expect(meteringToLevel(-25)).toBe(0.5);
    expect(meteringToLevel(0)).toBe(1);
    expect(meteringToLevel(undefined)).toBe(0);
  });

  it('formats the clock and appends the transcript after what was typed', () => {
    expect(dictationClock(4)).toBe('0:04');
    expect(dictationClock(75)).toBe('1:15');
    expect(appendDictated('', 'book the lab')).toBe('book the lab');
    expect(appendDictated('Hi  ', 'book the lab')).toBe('Hi book the lab');
  });

  it('keeps a rolling window of levels sized to the wave, silence drawn as a dot', () => {
    const h = pushLevel(new Array(WAVE_BARS).fill(0), 0);
    expect(h).toHaveLength(WAVE_BARS);
    expect(pushLevel(h, 0.9, 10)).toHaveLength(10);
    expect(pushLevel(h, 0.9).at(-1)).toBe(0.9);
    expect(barCount(0)).toBe(WAVE_BARS);
    expect(barCount(300)).toBe(60);
    expect(barHeight(0)).toBe(2);
    expect(barHeight(0.5)).toBe(12);
    expect(barHeight(2)).toBe(24);
  });

  it('counts down the last thirty seconds before the five-minute cap', () => {
    expect(timeLeft(200)).toBeNull();
    expect(timeLeft(271)).toBe('29s left');
    expect(timeLeft(999)).toBe('0s left');
  });
});
