import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AppState } from 'react-native';
import { AudioModule, setAudioModeAsync } from 'expo-audio';

import { selection } from '../../lib/haptics';
import { MAX_RECORDING_MS, peakToDb } from '../../lib/dictation';
import AlpiSpeech from '../../../modules/alpi-speech';

const PLAYBACK = { allowsRecording: false, playsInSilentMode: true };
const SILENT = { final: '', open: '' };
const backToPlayback = () => setAudioModeAsync(PLAYBACK).catch(() => {});
const locale = () => Intl.DateTimeFormat().resolvedOptions().locale ?? '';

export function useDictation({ profile, onError }) {
  const [state, setState] = useState('idle');
  const [live, setLive] = useState(SILENT);
  const stateRef = useRef('idle');
  const epoch = useRef(0);
  const session = useRef(null);
  const limit = useRef(null);
  const meter = useRef({ began: 0, peak: 0 });
  const errors = useRef(onError);
  errors.current = onError;

  // Polled by DictationWave while it is mounted, so a level never renders the whole chat screen.
  const recorder = useMemo(() => ({
    getStatus: () => ({ durationMillis: meter.current.began ? Date.now() - meter.current.began : 0, metering: peakToDb(meter.current.peak) }),
  }), []);

  const move = useCallback((next) => {
    stateRef.current = next;
    setState(next);
  }, []);

  // Bumping the epoch orphans whatever is in flight: a pending start, a recording or its last words.
  const abandon = useCallback(() => {
    epoch.current += 1;
    clearTimeout(limit.current);
    const was = stateRef.current;
    session.current = null;
    meter.current = { began: 0, peak: 0 };
    setLive(SILENT);
    move('idle');
    if (was !== 'idle') Promise.resolve(AlpiSpeech?.cancel()).catch(() => {}).finally(backToPlayback);
  }, [move]);

  useEffect(() => abandon, [abandon, profile]);

  const fail = useCallback((born, e) => {
    if (epoch.current !== born) return;
    abandon();
    errors.current?.(e);
  }, [abandon]);

  const hear = useCallback((s, event) => {
    if (event.type === 'text') setLive({ final: event.final ?? '', open: event.open ?? '' });
    else if (event.type === 'done') {
      const text = String(event.text ?? '').trim();
      const { onText } = s;
      session.current = null;
      meter.current = { began: 0, peak: 0 };
      setLive(SILENT);
      move('idle');
      backToPlayback();
      if (text) onText?.(text);
      else errors.current?.('No speech heard');
    } else if (event.type === 'error' || event.type === 'end') {
      fail(s.born, new Error(event.detail || 'The speech engine stopped'));
    }
  }, [fail, move]);

  const stop = useCallback(async () => {
    if (stateRef.current !== 'listening') return;
    const born = epoch.current;
    clearTimeout(limit.current);
    selection();
    move('transcribing');
    try {
      await AlpiSpeech.finish();
    } catch (e) {
      fail(born, e);
    }
  }, [fail, move]);

  const stopRef = useRef(stop);
  stopRef.current = stop;

  useEffect(() => {
    if (!AlpiSpeech) return undefined;
    const mine = (id) => session.current && session.current.id === id;
    const subs = [
      AlpiSpeech.addListener('speech', ({ id, event }) => {
        const s = session.current;
        if (!s) return;
        // The first events can land before start() has answered with the id.
        if (s.id == null) s.early.push([id, event]);
        else if (s.id === id) hear(s, JSON.parse(event));
      }),
      AlpiSpeech.addListener('level', ({ id, peak }) => { if (mine(id)) meter.current.peak = peak; }),
      AlpiSpeech.addListener('interrupted', ({ id }) => { if (mine(id)) stopRef.current?.(); }),
    ];
    return () => subs.forEach((sub) => sub.remove());
  }, [hear]);

  const start = useCallback(async (onText) => {
    if (stateRef.current !== 'idle') return;
    const born = epoch.current;
    const alive = () => epoch.current === born;
    move('starting');
    try {
      const perm = await AudioModule.requestRecordingPermissionsAsync();
      if (!alive()) return;
      if (!perm?.granted) {
        fail(born, 'Microphone access is off for Alpi');
        return;
      }
      // The user left while answering the permission prompt: nothing may start recording behind their back.
      if (AppState?.currentState === 'background') {
        abandon();
        return;
      }
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
      if (!alive()) {
        backToPlayback();
        return;
      }
      const s = { id: null, born, onText, early: [] };
      session.current = s;
      const id = await AlpiSpeech.start(locale());
      if (!alive()) {
        // Only this one: a newer recording may already be running.
        if (!session.current) AlpiSpeech.cancel().catch(() => {});
        return;
      }
      s.id = id;
      meter.current = { began: Date.now(), peak: 0 };
      selection();
      move('listening');
      clearTimeout(limit.current);
      limit.current = setTimeout(() => stopRef.current?.(), MAX_RECORDING_MS);
      if (AppState?.currentState === 'background') stopRef.current?.();
      s.early.splice(0).forEach(([from, event]) => { if (from === id && session.current === s) hear(s, JSON.parse(event)); });
    } catch (e) {
      fail(born, e);
    }
  }, [abandon, fail, hear, move]);

  useEffect(() => {
    const sub = AppState?.addEventListener?.('change', (next) => {
      if (next === 'background' && stateRef.current === 'listening') stopRef.current?.();
    });
    return () => sub?.remove?.();
  }, []);

  const toggle = useCallback((onText) => (stateRef.current === 'listening' ? stop() : start(onText)), [start, stop]);

  return { available: !!profile && !!AlpiSpeech?.supported, state, recorder, live, toggle, cancel: abandon };
}
