import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render } from '@testing-library/react';

const h = vi.hoisted(() => ({}));
const appState = vi.hoisted(() => ({ listener: null, current: 'active' }));
vi.mock('react-native', () => ({ AppState: { get currentState() { return appState.current; }, addEventListener: (_e, fn) => { appState.listener = fn; return { remove: () => { appState.listener = null; } }; } } }));
vi.mock('../../lib/haptics', () => ({ selection: vi.fn() }));
vi.mock('expo-audio', () => ({
  AudioModule: { requestRecordingPermissionsAsync: vi.fn(async () => ({ granted: h.granted })) },
  setAudioModeAsync: vi.fn(async (mode) => { h.modes.push(mode.allowsRecording); }),
}));
vi.mock('../../../modules/alpi-speech', () => ({
  default: {
    supported: true,
    addListener: (name, fn) => { h.listeners[name] = fn; return { remove: () => { delete h.listeners[name]; } }; },
    start: vi.fn(async () => { h.beforeStart?.(); return h.id; }),
    finish: vi.fn(async () => {}),
    cancel: vi.fn(async () => {}),
  },
}));

const { default: engine } = await import('../../../modules/alpi-speech');
const { useDictation } = await import('./useDictation');

beforeEach(() => {
  appState.current = 'active';
  Object.assign(h, { granted: true, listeners: {}, modes: [], id: 7, beforeStart: null });
});
afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const say = (event, id = 7) => act(async () => { h.listeners.speech({ id, event: JSON.stringify(event) }); });

function Probe({ onReady, onError = vi.fn(), profile = 'doc' }) {
  onReady(useDictation({ profile, onError }));
  return null;
}

const mount = async (onError) => {
  let d;
  const view = render(<Probe onReady={(x) => { d = x; }} onError={onError} />);
  await act(async () => {});
  const now = () => d;
  now.switchTo = (profile) => view.rerender(<Probe onReady={(x) => { d = x; }} onError={onError} profile={profile} />);
  return now;
};

describe('useDictation (phone)', () => {
  it('shows the words as they come and lands the final text', async () => {
    const d = await mount();
    const onText = vi.fn();
    expect(d().available).toBe(true);
    await act(async () => { await d().toggle(onText); });
    expect(engine.start).toHaveBeenCalledWith(Intl.DateTimeFormat().resolvedOptions().locale);
    expect(d().state).toBe('listening');
    await say({ type: 'text', final: 'Book the lab.', open: 'for tues' });
    expect(d().live).toEqual({ final: 'Book the lab.', open: 'for tues' });
    await say({ type: 'text', final: 'not mine', open: '' }, 6);
    expect(d().live.final).toBe('Book the lab.');
    act(() => { h.listeners.level({ id: 7, peak: 0.1 }); });
    expect(d().recorder.getStatus().metering).toBeCloseTo(-20);
    await act(async () => { await d().toggle(); });
    expect(d().state).toBe('transcribing');
    await say({ type: 'done', text: ' Book the lab for Tuesday. ', language: 'en' });
    expect(onText).toHaveBeenCalledWith('Book the lab for Tuesday.');
    expect(d().state).toBe('idle');
    expect(h.modes).toEqual([true, false]);
  });

  it('keeps the events that arrive before the engine has answered with its id', async () => {
    h.beforeStart = () => h.listeners.speech({ id: 7, event: JSON.stringify({ type: 'text', final: '', open: 'hey' }) });
    const d = await mount();
    await act(async () => { await d().toggle(vi.fn()); });
    expect(d().live.open).toBe('hey');
  });

  it('finishes at once when the app left while the microphone was opening', async () => {
    h.beforeStart = () => { appState.current = 'background'; };
    const d = await mount();
    await act(async () => { await d().toggle(vi.fn()); });
    expect(engine.finish).toHaveBeenCalledTimes(1);
    expect(d().state).toBe('transcribing');
  });

  it('never opens the microphone when the user left the app at the permission prompt', async () => {
    const d = await mount();
    appState.current = 'background';
    await act(async () => { await d().toggle(vi.fn()); });
    expect(engine.start).not.toHaveBeenCalled();
    expect(d().state).toBe('idle');
  });

  it('says why when the microphone is refused, and never listens', async () => {
    h.granted = false;
    const onError = vi.fn();
    const d = await mount(onError);
    await act(async () => { await d().toggle(vi.fn()); });
    expect(onError).toHaveBeenCalledWith('Microphone access is off for Alpi');
    expect(engine.start).not.toHaveBeenCalled();
    expect(d().state).toBe('idle');
  });

  it('says so when nothing was heard or the engine failed', async () => {
    const onError = vi.fn();
    const onText = vi.fn();
    const d = await mount(onError);
    await act(async () => { await d().toggle(onText); });
    await say({ type: 'done', text: '', language: '' });
    expect(onError).toHaveBeenLastCalledWith('No speech heard');
    await act(async () => { await d().toggle(onText); });
    await say({ type: 'error', detail: 'the model is damaged' });
    expect(onError.mock.lastCall[0].message).toBe('the model is damaged');
    expect(onText).not.toHaveBeenCalled();
    expect(d().state).toBe('idle');
  });

  it('discards a recording on cancel, whatever the engine says after', async () => {
    const d = await mount();
    const onText = vi.fn();
    await act(async () => { await d().toggle(onText); });
    await act(async () => { d().cancel(); });
    expect(engine.cancel).toHaveBeenCalled();
    await say({ type: 'done', text: 'too late', language: 'en' });
    expect(onText).not.toHaveBeenCalled();
    expect(d().state).toBe('idle');
  });

  it('finishes on its own at the five-minute cap, like desktop', async () => {
    vi.useFakeTimers();
    try {
      const d = await mount();
      await act(async () => { await d().toggle(vi.fn()); });
      await act(async () => { await vi.advanceTimersByTimeAsync(5 * 60 * 1000); });
      expect(engine.finish).toHaveBeenCalledTimes(1);
    } finally {
      vi.useRealTimers();
    }
  });

  it('starts once for a double tap', async () => {
    const d = await mount();
    await act(async () => { await Promise.all([d().toggle(vi.fn()), d().toggle(vi.fn())]); });
    expect(engine.start).toHaveBeenCalledTimes(1);
    expect(d().state).toBe('listening');
  });

  it('drops the recording when the chat switches profile', async () => {
    const d = await mount();
    const onText = vi.fn();
    await act(async () => { await d().toggle(onText); });
    await act(async () => { d.switchTo('sam'); });
    expect(engine.cancel).toHaveBeenCalled();
    expect(d().state).toBe('idle');
    expect(engine.finish).not.toHaveBeenCalled();
  });

  it('finishes what it has when the app leaves the foreground or a call takes the microphone', async () => {
    const d = await mount();
    await act(async () => { await d().toggle(vi.fn()); });
    await act(async () => { appState.listener('inactive'); });
    expect(engine.finish).not.toHaveBeenCalled();
    await act(async () => { appState.listener('background'); });
    expect(engine.finish).toHaveBeenCalledTimes(1);
    await say({ type: 'done', text: 'one', language: 'en' });
    await act(async () => { await d().toggle(vi.fn()); });
    await act(async () => { h.listeners.interrupted({ id: 7 }); });
    expect(engine.finish).toHaveBeenCalledTimes(2);
  });

  it('hides the mic where the engine is not built for this phone', async () => {
    engine.supported = false;
    try {
      const d = await mount();
      expect(d().available).toBe(false);
    } finally {
      engine.supported = true;
    }
  });
});
