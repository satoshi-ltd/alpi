import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AppState } from 'react-native';
import { AudioModule, setAudioModeAsync } from 'expo-audio';

import { selection } from '../../lib/haptics';
import { MAX_RECORDING_MS, peakToDb } from '../../lib/dictation';
import AlpiSpeech, { fetchSpeechModel, speechPlan } from '../../lib/speechModel';

const PLAYBACK = { allowsRecording: false, playsInSilentMode: true };
const SILENT = { final: '', open: '' };
const backToPlayback = () => setAudioModeAsync(PLAYBACK).catch(() => {});
const locale = () => Intl.DateTimeFormat().resolvedOptions().locale ?? '';

export function useDictation({ profile, onError, onWarning }) {
  const [state, setState] = useState('idle');
  const [live, setLive] = useState(SILENT);
  const [progress, setProgress] = useState(0);
  const stateRef = useRef('idle');
  const epoch = useRef(0);
  const session = useRef(null);
  const job = useRef(null);
  const limit = useRef(null);
  const meter = useRef({ began: 0, peak: 0 });
  const errors = useRef(onError);
  errors.current = onError;
  const warnings = useRef(onWarning);
  warnings.current = onWarning;

  // Polled by DictationWave while it is mounted, so a level never renders the whole chat screen.
  const recorder = useMemo(() => ({
    getStatus: () => ({ durationMillis: meter.current.began ? Date.now() - meter.current.began : 0, metering: peakToDb(meter.current.peak) }),
  }), []);

  const move = useCallback((next) => {
    stateRef.current = next;
    setState(next);
  }, []);

  // Bumping the epoch orphans whatever is in flight: a download, a pending start, a recording or its last words.
  const abandon = useCallback(() => {
    epoch.current += 1;
    clearTimeout(limit.current);
    job.current?.cancel();
    job.current = null;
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

  const download = useCallback(async (files, onProgress) => {
    const current = fetchSpeechModel(files, onProgress);
    job.current = current;
    try {
      await current.promise;
    } finally {
      if (job.current === current) job.current = null;
    }
  }, []);

  // The engine heard a language it has no model for: fetch it once, however often it asks.
  const supply = useCallback(async (s, language, blocking) => {
    s.supplying ??= (async () => {
      const plan = await speechPlan(language);
      if (epoch.current !== s.born) return;
      await download(plan.files);
      if (epoch.current === s.born) await AlpiSpeech.retry();
    })().finally(() => { s.supplying = null; });
    try {
      await s.supplying;
    } catch (e) {
      if (epoch.current !== s.born || !(blocking || s.blocked)) return;
      // A retry without the model tells the engine to finish in the language it has.
      s.missed = e;
      await AlpiSpeech.retry().catch((failed) => fail(s.born, failed));
    }
  }, [download, fail]);

  const hear = useCallback((s, event) => {
    if (event.type === 'text') setLive({ final: event.final ?? '', open: event.open ?? '' });
    else if (event.type === 'need') {
      if (event.blocking) s.blocked = true;
      supply(s, event.language, event.blocking);
    } else if (event.type === 'done') {
      const text = String(event.text ?? '').trim();
      const { onText, missed } = s;
      session.current = null;
      meter.current = { began: 0, peak: 0 };
      setLive(SILENT);
      move('idle');
      backToPlayback();
      if (text) onText?.(text);
      if (missed) (text ? warnings : errors).current?.(missed);
      else if (!text) errors.current?.('No speech heard');
    } else if (event.type === 'error' || event.type === 'end') {
      fail(s.born, new Error(event.detail || 'The speech engine stopped'));
    }
  }, [fail, move, supply]);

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
      const plan = await speechPlan('', locale());
      if (!alive()) return;
      if (plan.files.length) {
        setProgress(0);
        move('preparing');
        await download(plan.files, (p) => { if (alive()) setProgress(p); });
        if (!alive()) return;
        move('starting');
      }
      // The user left during the download: nothing may start recording behind their back.
      if (AppState?.currentState === 'background') {
        abandon();
        return;
      }
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
      if (!alive()) {
        backToPlayback();
        return;
      }
      const s = { id: null, born, onText, early: [], supplying: null, blocked: false, missed: null };
      session.current = s;
      const id = await AlpiSpeech.start(plan.language);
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
  }, [abandon, download, fail, hear, move]);

  useEffect(() => {
    const sub = AppState?.addEventListener?.('change', (next) => {
      if (next === 'background' && stateRef.current === 'listening') stopRef.current?.();
    });
    return () => sub?.remove?.();
  }, []);

  const toggle = useCallback((onText) => (stateRef.current === 'listening' ? stop() : start(onText)), [start, stop]);

  return { available: !!profile && !!AlpiSpeech?.supported, state, recorder, live, progress, toggle, cancel: abandon };
}
