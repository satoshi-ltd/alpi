import { useCallback, useEffect, useRef, useState } from 'react';
import { AppState } from 'react-native';
import { AudioModule, RecordingPresets, setAudioModeAsync, useAudioRecorder } from 'expo-audio';

import { useEndpoint } from '../../lib/EndpointContext';
import { selection } from '../../lib/haptics';
import { MAX_RECORDING_MS, TRANSCRIBE_TIMEOUT_MS } from '../../lib/dictation';

const PRESET = { ...RecordingPresets.HIGH_QUALITY, isMeteringEnabled: true };
const PLAYBACK = { allowsRecording: false, playsInSilentMode: true };

async function readBase64(uri) {
  const { readAsStringAsync } = await import('expo-file-system/legacy').catch(() => import('expo-file-system'));
  return readAsStringAsync(uri, { encoding: 'base64' });
}

const backToPlayback = () => setAudioModeAsync(PLAYBACK).catch(() => {});

// The recorder's status is polled by DictationWave while it is mounted, never here: this hook lives on the whole chat screen.
export function useDictation({ profile, onError }) {
  const { call } = useEndpoint();
  const recorder = useAudioRecorder(PRESET);
  const [available, setAvailable] = useState(false);
  const [state, setState] = useState('idle');
  const stateRef = useRef('idle');
  const epoch = useRef(0);
  const landing = useRef(null);
  const limit = useRef(null);
  const errors = useRef(onError);
  errors.current = onError;

  const move = useCallback((next) => {
    stateRef.current = next;
    setState(next);
  }, []);

  useEffect(() => {
    let cancelled = false;
    setAvailable(false);
    if (!profile || !call) return undefined;
    Promise.resolve(call('host.transcribe.status', { profile }))
      .then((r) => { if (!cancelled) setAvailable(!!r?.available); })
      .catch(() => { if (!cancelled) setAvailable(false); });
    return () => { cancelled = true; };
  }, [profile, call]);

  // Bumping the epoch orphans whatever is in flight: a pending start, a recording or a transcript on its way.
  const abandon = useCallback(() => {
    epoch.current += 1;
    clearTimeout(limit.current);
    landing.current = null;
    const was = stateRef.current;
    move('idle');
    if (was === 'listening') {
      Promise.resolve(recorder.stop()).catch(() => {}).finally(backToPlayback);
    } else if (was === 'starting') {
      backToPlayback();
    }
  }, [move, recorder]);

  useEffect(() => abandon, [abandon, profile]);

  const stop = useCallback(async () => {
    if (stateRef.current !== 'listening') return;
    clearTimeout(limit.current);
    const born = epoch.current;
    const land = landing.current;
    landing.current = null;
    selection();
    move('transcribing');
    const live = () => epoch.current === born;
    try {
      try {
        await recorder.stop();
      } finally {
        await backToPlayback();
      }
      const data = await readBase64(recorder.uri);
      if (!live()) return;
      const out = await call('host.transcribe', { profile, mime: 'audio/mp4', data_base64: data }, { timeoutMs: TRANSCRIBE_TIMEOUT_MS, alone: true });
      if (!live()) return;
      const text = String(out?.text ?? '').trim();
      if (text) land?.(text);
      else errors.current?.('No speech heard');
    } catch (e) {
      if (live()) errors.current?.(e);
    } finally {
      if (live()) move('idle');
    }
  }, [call, profile, recorder, move]);

  const stopRef = useRef(stop);
  stopRef.current = stop;

  const start = useCallback(async (onText) => {
    if (stateRef.current !== 'idle') return;
    const born = epoch.current;
    move('starting');
    try {
      const perm = await AudioModule.requestRecordingPermissionsAsync();
      if (epoch.current !== born) return;
      if (!perm?.granted) {
        move('idle');
        errors.current?.('Microphone access is off for Alpi');
        return;
      }
      await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
      await recorder.prepareToRecordAsync();
      if (epoch.current !== born) {
        backToPlayback();
        return;
      }
      recorder.record();
      landing.current = onText;
      selection();
      move('listening');
      clearTimeout(limit.current);
      limit.current = setTimeout(() => stopRef.current?.(), MAX_RECORDING_MS);
    } catch (e) {
      if (epoch.current !== born) return;
      move('idle');
      backToPlayback();
      errors.current?.(e);
    }
  }, [recorder, move]);

  useEffect(() => {
    const sub = AppState?.addEventListener?.('change', (next) => {
      if (next === 'background' && stateRef.current === 'listening') stopRef.current?.();
    });
    return () => sub?.remove?.();
  }, []);

  const toggle = useCallback((onText) => (stateRef.current === 'listening' ? stop() : start(onText)), [start, stop]);

  return { available, state, recorder, toggle, cancel: abandon };
}
