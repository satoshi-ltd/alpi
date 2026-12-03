import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render } from '@testing-library/react';

const h = vi.hoisted(() => ({ calls: [], granted: true, text: 'book the lab', status: { available: true }, rec: null }));
const appState = vi.hoisted(() => ({ listener: null }));
vi.mock('react-native', () => ({ AppState: { addEventListener: (_e, fn) => { appState.listener = fn; return { remove: () => { appState.listener = null; } }; } } }));
vi.mock('../../lib/haptics', () => ({ selection: vi.fn() }));
vi.mock('expo-file-system/legacy', () => ({ readAsStringAsync: vi.fn(async () => 'QUJD') }));
vi.mock('expo-audio', () => {
  h.rec = { prepareToRecordAsync: vi.fn(async () => {}), record: vi.fn(), stop: vi.fn(async () => {}), uri: 'file:///rec.m4a', getStatus: () => ({ durationMillis: 3400, metering: -25 }) };
  return {
    AudioModule: { requestRecordingPermissionsAsync: vi.fn(async () => ({ granted: h.granted })) },
    RecordingPresets: { HIGH_QUALITY: {} },
    setAudioModeAsync: vi.fn(async () => {}),
    useAudioRecorder: () => h.rec,
  };
});
vi.mock('../../lib/EndpointContext', () => {
  const endpoint = {
    call: async (method, params, opts) => {
      h.calls.push([method, params, opts]);
      if (method === 'host.transcribe.status') return h.status;
      if (method === 'host.transcribe') return { text: h.text };
      return null;
    },
  };
  return { useEndpoint: () => endpoint };
});

const { useDictation } = await import('./useDictation');

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  h.calls = [];
  h.granted = true;
  h.text = 'book the lab';
  h.status = { available: true };
});

function Probe({ onReady, onError = vi.fn(), profile = 'doc' }) {
  onReady(useDictation({ profile, onError }));
  return null;
}

let view;
const mount = async (onError) => {
  let d;
  view = render(<Probe onReady={(x) => { d = x; }} onError={onError} />);
  await act(async () => {});
  return () => d;
};

describe('useDictation (phone)', () => {
  it('asks the daemon whether it can transcribe and records with metering', async () => {
    const d = await mount();
    expect(h.calls[0]).toEqual(['host.transcribe.status', { profile: 'doc' }, undefined]);
    expect(d().available).toBe(true);
    const onText = vi.fn();
    await act(async () => { await d().toggle(onText); });
    expect(h.rec.record).toHaveBeenCalled();
    expect(d().state).toBe('listening');
    expect(d().recorder).toBe(h.rec);
    await act(async () => { await d().toggle(); });
    const sent = h.calls.find(([m]) => m === 'host.transcribe');
    expect(sent[1]).toEqual({ profile: 'doc', mime: 'audio/mp4', data_base64: 'QUJD' });
    expect(sent[2].timeoutMs).toBeGreaterThanOrEqual(300_000);
    expect(sent[2].alone).toBe(true);
    expect(onText).toHaveBeenCalledWith('book the lab');
    expect(d().state).toBe('idle');
  });

  it('says why when the microphone is refused, and never records', async () => {
    h.granted = false;
    const onError = vi.fn();
    const d = await mount(onError);
    await act(async () => { await d().toggle(vi.fn()); });
    expect(onError).toHaveBeenCalledWith('Microphone access is off for Alpi');
    expect(d().state).toBe('idle');
  });

  it('discards a recording on cancel without sending it to the daemon', async () => {
    const d = await mount();
    const onText = vi.fn();
    await act(async () => { await d().toggle(onText); });
    await act(async () => { await d().cancel(); });
    expect(h.rec.stop).toHaveBeenCalled();
    expect(h.calls.some(([m]) => m === 'host.transcribe')).toBe(false);
    expect(onText).not.toHaveBeenCalled();
    expect(d().state).toBe('idle');
  });

  it('stops and transcribes on its own at the five-minute cap, like desktop', async () => {
    vi.useFakeTimers();
    try {
      const d = await mount();
      const onText = vi.fn();
      await act(async () => { await d().toggle(onText); });
      await act(async () => { await vi.advanceTimersByTimeAsync(5 * 60 * 1000); });
      expect(h.calls.some(([m]) => m === 'host.transcribe')).toBe(true);
      expect(onText).toHaveBeenCalledWith('book the lab');
    } finally {
      vi.useRealTimers();
    }
  });

  it('prepares the recorder once for a double tap', async () => {
    const d = await mount();
    await act(async () => { await Promise.all([d().toggle(vi.fn()), d().toggle(vi.fn())]); });
    expect(h.rec.prepareToRecordAsync).toHaveBeenCalledTimes(1);
    expect(d().state).toBe('listening');
  });

  it('drops the recording when the chat switches profile', async () => {
    const onText = vi.fn();
    let d;
    const { rerender } = render(<Probe onReady={(x) => { d = x; }} />);
    await act(async () => {});
    await act(async () => { await d.toggle(onText); });
    rerender(<Probe onReady={(x) => { d = x; }} profile="sam" />);
    await act(async () => {});
    expect(h.rec.stop).toHaveBeenCalled();
    expect(d.state).toBe('idle');
    expect(h.calls.some(([m]) => m === 'host.transcribe')).toBe(false);
    expect(onText).not.toHaveBeenCalled();
  });

  it('stops and transcribes what it has when the app leaves the foreground', async () => {
    const d = await mount();
    const onText = vi.fn();
    await act(async () => { await d().toggle(onText); });
    await act(async () => { appState.listener('inactive'); });
    expect(h.calls.some(([m]) => m === 'host.transcribe')).toBe(false);
    await act(async () => { appState.listener('background'); });
    await act(async () => {});
    expect(onText).toHaveBeenCalledWith('book the lab');
  });

  it('hides the mic when the daemon cannot transcribe', async () => {
    h.status = { available: false };
    const d = await mount();
    expect(d().available).toBe(false);
  });
});
