import { useEffect, useRef, useState } from 'react';

import { WAKE_ASK_MS, WAKE_FILL_MS, WAKE_INK_FROM, WAKE_KEYS, WAKE_MS, wakeStart } from '../../../common/markWake.mjs';
import { eyePair, eyesPath, sampleTrack } from './agentMark';

export function wakeTrack(spec, size) {
  return { dur: WAKE_MS / 1000, times: WAKE_KEYS.map((key) => key[0]), values: WAKE_KEYS.map((key) => eyePair(spec, size, key)) };
}

export function wakeLevels(ms, start) {
  'worklet';
  const fill = Math.min(1, Math.max(0, ms) / WAKE_FILL_MS);
  const white = Math.max(0, Math.min(1, (fill - WAKE_INK_FROM) / (1 - WAKE_INK_FROM)));
  return { fill, ring: start === 'paused' ? 1 - fill : 0, white };
}

export function wakeEyes(track, spec, ms, shift) {
  'worklet';
  const at = Math.max(0, Math.min(ms, WAKE_MS));
  const flat = at >= WAKE_MS ? track.values[track.values.length - 1] : sampleTrack(track, at / 1000);
  return eyesPath(flat, spec, shift);
}

export function wakeFrame(track, spec, ms, start, shift) {
  'worklet';
  return { ...wakeLevels(ms, start), d: wakeEyes(track, spec, ms, shift) };
}

export function useWake({ state, wake, allowed }) {
  const before = useRef(state);
  const [run, setRun] = useState(null);
  const [spent, setSpent] = useState(false);
  const [woke, setWoke] = useState(false);
  const started = run ? null : wakeStart({ before: before.current, state, born: wake && !spent });
  if (run && state !== 'idle') {
    setRun(null);
  } else if (started && allowed) {
    setRun(started);
    setSpent(true);
    setWoke(true);
  }
  useEffect(() => {
    before.current = state;
  }, [state]);
  useEffect(() => {
    if (!run) return undefined;
    const timer = setTimeout(() => setRun(null), WAKE_MS + 60);
    return () => clearTimeout(timer);
  }, [run]);
  useEffect(() => {
    if (!wake || spent) return undefined;
    const timer = setTimeout(() => setSpent(true), WAKE_ASK_MS);
    return () => clearTimeout(timer);
  }, [wake, spent]);
  return { waking: run && allowed ? run : null, woke };
}
