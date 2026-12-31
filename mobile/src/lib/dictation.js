export const MAX_RECORDING_MS = 5 * 60 * 1000;
export const WAVE_BARS = 48;
export const WAVE_BAR = 2;
export const WAVE_GAP = 3;
export const WAVE_MAX = 24;
export const WAVE_SAMPLE_MS = 60;
export const SWEEP_MS = 1400;
export const SWEEP_BAND = 48;
export const SLOW_MS = 5000;
export const WARN_S = 30;

export function timeLeft(seconds, limitMs = MAX_RECORDING_MS) {
  const left = Math.round(limitMs / 1000) - (seconds || 0);
  return left <= WARN_S ? `${Math.max(0, left)}s left` : null;
}
const FLOOR_DB = -50;

export function meteringToLevel(db) {
  if (typeof db !== 'number' || !Number.isFinite(db)) return 0;
  return Math.max(0, Math.min(1, (db - FLOOR_DB) / -FLOOR_DB));
}

export function peakToDb(peak) {
  return peak > 0 ? 20 * Math.log10(Math.min(1, peak)) : -160;
}

export function dictationClock(seconds) {
  const s = Math.max(0, Math.floor(seconds || 0));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

export function appendDictated(current, heard) {
  const base = String(current ?? '').replace(/\s+$/, '');
  return base ? `${base} ${heard}` : heard;
}

export function barCount(width) {
  return width > 0 ? Math.max(1, Math.floor((width + WAVE_GAP) / (WAVE_BAR + WAVE_GAP))) : WAVE_BARS;
}

export function barHeight(level) {
  return Math.max(WAVE_BAR, Math.round(Math.min(1, Math.max(0, level || 0)) * WAVE_MAX));
}

export function pushLevel(history, level, size = WAVE_BARS) {
  const next = [...history, Math.max(0, level || 0)];
  return next.length > size ? next.slice(next.length - size) : next;
}
