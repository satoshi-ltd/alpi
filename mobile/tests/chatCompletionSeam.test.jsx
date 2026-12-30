import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { RpcError } from '../src/lib/rpc';

afterEach(cleanup);

const h = vi.hoisted(() => ({
  call: vi.fn(),
  callStream: vi.fn(),
  clipboard: vi.fn(),
  readAloud: vi.fn(),
  handlers: null,
  reads: [],
  refreshSummaries: vi.fn(async () => {}),
  refreshSessions: vi.fn(async () => {}),
  profile: null,
  text: 'hola',
  toast: vi.fn(),
}));

vi.mock('expo-clipboard', () => ({ setStringAsync: h.clipboard }));
vi.mock('../src/features/sheets/ConnectionSheet', () => ({ ConnectionSheet: () => null }));
vi.mock('../src/hooks/useAttention', () => ({ useAttention: () => ({ att: null, refresh: () => {} }) }));
vi.mock('react-native', () => {
  const View = ({ children, style, accessibilityLabel, ...p }) =>
    React.createElement(
      'div',
      { ...p, ...(accessibilityLabel ? { 'aria-label': accessibilityLabel } : {}) },
      children,
    );
  const Text = ({ children, style, numberOfLines, accessibilityRole, ...p }) =>
    React.createElement('span', { ...p, role: accessibilityRole }, children);
  const Pressable = ({ children, onPress, onLongPress, style, hitSlop, accessibilityLabel, android_ripple, ...p }) =>
    React.createElement(
      'button',
      { type: 'button', onClick: onPress, onContextMenu: onLongPress, 'aria-label': accessibilityLabel, 'data-style': JSON.stringify(style), ...p },
      children instanceof Function ? children({ pressed: false }) : children,
    );
  return {
    View,
    Text,
    Pressable,
    FlatList: ({ data = [], renderItem, keyExtractor }) =>
      React.createElement(
        'div',
        { 'data-list': 'turns' },
        data.map((item, index) =>
          React.createElement(
            'div',
            { key: keyExtractor ? keyExtractor(item, index) : index },
            renderItem({ item, index }),
          )),
      ),
    Dimensions: { get: () => ({ height: 800, width: 400 }), addEventListener: () => ({ remove: () => {} }) },
    KeyboardAvoidingView: ({ children }) => React.createElement('div', {}, children),
    ScrollView: ({ children, horizontal, directionalLockEnabled, showsHorizontalScrollIndicator, style, contentContainerStyle, ...p }) =>
      React.createElement('div', { ...p, 'data-scroll': horizontal ? 'horizontal' : 'vertical' }, children),
    Platform: { OS: 'ios', select: (s) => s?.ios ?? s?.default },
    AppState: { addEventListener: () => ({ remove: () => {} }), currentState: 'active' },
    Keyboard: { addListener: () => ({ remove: () => {} }), dismiss: () => {} },
    StyleSheet: { create: (s) => s },
  };
});

vi.mock('expo-router', () => ({
  useNavigation: () => ({ addListener: () => () => {} }),
  usePathname: () => '/chat/doc',
  useRouter: () => ({ push: vi.fn(), back: vi.fn(), canGoBack: () => true }),
  useLocalSearchParams: () => ({ id: 'doc' }),
}));

vi.mock('react-native-safe-area-context', () => ({
  SafeAreaView: ({ children }) => React.createElement('div', {}, children),
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

vi.mock('../src/theme/ThemeContext', () => ({
  useTheme: () => ({
    colors: {
      bg: '#fff', bgPane: '#fff', bgInput: '#f1f3f5', line: '#eee', line2: '#ddd',
      selected: '#eaeaea', hover: '#f4f4f4',
      ink: '#000', ink2: '#333', ink3: '#666', ink4: '#999',
      accent: '#c90', danger: '#c00', warning: '#dd0', success: '#0a0',
    },
    fonts: {
      sans: { regular: 'r', medium: 'm', semibold: 's', bold: 'b' },
      mono: 'mono', monoMedium: 'monoMedium', monoSemibold: 'monoSemibold',
    },
    fontSizes: { xxs: 9, xs: 11, sm: 12, base: 13, md: 14, lg: 15, xl: 18, '2xl': 22, display: 28 },
    lineHeights: { tight: 1, cozy: 1.3, normal: 1.5, relaxed: 1.65 },
    mobile: { tap: 44, inputH: 44 },
    alpha: { muted: 0.55 },
  }),
}));

vi.mock('../src/components/ActionSheet', () => ({ ActionSheet: () => null }));
vi.mock('../src/components/Banner', () => ({
  Banner: ({ kind, children }) => React.createElement('div', { 'data-banner': kind }, children),
}));
vi.mock('../src/components/Button', () => ({ Button: ({ title }) => React.createElement('button', { type: 'button' }, title) }));
vi.mock('../src/components/Diamond', () => ({ Diamond: () => React.createElement('span', { 'data-diamond': 'true' }) }));
vi.mock('../src/components/Fold', () => ({ Fold: ({ shape, color, size, outlined }) => React.createElement('span', { 'data-shape': shape ?? 'diamond', 'data-color': color, 'data-size': size, 'data-outlined': String(!!outlined) }) }));
vi.mock('../src/components/Icon', () => ({ Icon: ({ name }) => React.createElement('span', { 'data-icon': name }) }));
vi.mock('../src/components/Meter', () => ({ Meter: () => null }));
vi.mock('../src/components/Toast', () => ({ useToast: () => h.toast }));

vi.mock('../src/features/chat/Bubble', () => ({
  ProfileAssistantMessage: ({ text }) => React.createElement('span', { 'data-assistant': 'true' }, text),
  ProfileUserMessage: ({ text }) => React.createElement('span', { 'data-user': 'true' }, text),
}));
vi.mock('../src/features/chat/ChatSkeleton', () => ({ ChatSkeleton: () => React.createElement('div', { 'data-skeleton': 'chat' }) }));
vi.mock('../src/features/chat/Composer', () => ({
  Composer: ({ onSend, disabled, busy, onStop }) =>
    React.createElement('div', { 'data-composer': 'true' }, [
      React.createElement(
        'button',
        {
          key: 'send',
          type: 'button',
          'data-send': 'true',
          'data-busy': busy ? 'true' : 'false',
          disabled: !!disabled,
          onClick: () => onSend(h.text, []),
        },
        'send',
      ),
      onStop
        ? React.createElement(
          'button',
          { key: 'stop', type: 'button', 'data-stop': 'true', onClick: () => onStop() },
          'stop',
        )
        : null,
    ]),
}));
vi.mock('../src/features/chat/MessageActionsSheet', () => ({ MessageActionsSheet: () => null }));
vi.mock('../src/features/chat/ModelEffortSheets', () => ({ ModelEffortSheets: () => null }));
vi.mock('../src/features/chat/Reasoning', () => ({ Reasoning: () => null }));
vi.mock('../src/features/chat/SoundWave', () => ({ SoundWave: () => null }));
vi.mock('../src/features/chat/ToolCallRow', () => ({ ToolModule: () => null }));
vi.mock('../src/features/sheets/SessionsSheet', () => ({ SessionsSheet: (props) => { h.sessions = props; return null; } }));
vi.mock('../src/features/aln/deeplink', () => ({ isForeignConnection: () => false }));

vi.mock('../src/hooks/useActiveRole', () => ({ useCanAdminEarly: () => true }));
vi.mock('../src/hooks/useDaemonData', () => ({
  useProfileSummaries: () => ({
    data: { profiles: h.profile ? [h.profile] : [] },
    loading: false,
    refresh: h.refreshSummaries,
  }),
  useSessionsList: () => ({ data: { sessions: [] }, loading: false, refresh: h.refreshSessions }),
}));
vi.mock('../src/hooks/useEvents', () => ({ useEventEffect: () => {} }));
vi.mock('../src/lib/EndpointContext', () => ({
  useEndpoint: () => ({
    endpoint: { id: 'c1', name: 'casa', url: 'http://casa' },
    activeId: 'c1',
    call: h.call,
    callStream: h.callStream,
    probeState: new Map([['c1', 'online']]),
  }),
}));
vi.mock('../src/lib/readAloud', () => ({ enqueueReadAloud: h.readAloud }));
vi.mock('../src/lib/readState', () => ({ markProfileRead: vi.fn() }));

import ProfileChat from '../app/chat/[id].jsx';
import { _resetSessionTranscriptStore } from '../src/hooks/useSessionTranscript';

const READY = {
  name: 'doc',
  accent: '#abc123',
  model: 'anthropic/claude-opus-5',
  provider_keys: ['anthropic'],
  paused: false,
};

const PREV = { at: 10, ended_at: 11, user: 'previous', assistant: 'earlier reply', tools: [] };
const LANDED = { at: 20, ended_at: 21, user: 'hola', assistant: 'the answer', tools: [] };

function assistantTexts() {
  return [...document.querySelectorAll('[data-assistant]')].map((el) => el.textContent);
}

function userTexts() {
  return [...document.querySelectorAll('[data-user]')].map((el) => el.textContent);
}

function sliceFor(params, all) {
  if (params.after_turn != null) {
    return { session: { id: params.id, turns: all.slice(params.after_turn) }, total_turns: all.length, turns_offset: params.after_turn };
  }
  const offset = Math.max(0, all.length - (params.tail_turns ?? all.length));
  return { session: { id: params.id, turns: all.slice(offset) }, total_turns: all.length, turns_offset: offset };
}

function answerPending(all) {
  const pending = h.reads.splice(0, h.reads.length);
  for (const read of pending) read.resolve(sliceFor(read.params, all));
  return pending.length;
}

async function drainReads(all, rounds = 6) {
  for (let i = 0; i < rounds; i += 1) {
    answerPending(all);
    await Promise.resolve();
    await Promise.resolve();
  }
}

function send() {
  fireEvent.click(document.querySelector('[data-send]'));
}

function stop() {
  fireEvent.click(document.querySelector('[data-stop]'));
}

function readParams() {
  return h.call.mock.calls.filter(([m]) => m === 'host.session.read').map(([, p]) => p);
}

function scriptReads(script) {
  let n = 0;
  h.call.mockImplementation((method, params) => {
    if (method !== 'host.session.read') return Promise.resolve({});
    n += 1;
    const step = script(n);
    return step === null ? Promise.reject(new Error('offline')) : Promise.resolve(sliceFor(params, step));
  });
}

beforeEach(() => {
  _resetSessionTranscriptStore();
  h.reads = [];
  h.handlers = null;
  h.text = 'hola';
  h.profile = { ...READY };
  h.toast.mockClear();
  h.clipboard.mockReset().mockResolvedValue(true);
  h.readAloud.mockClear();
  h.refreshSummaries.mockClear();
  h.refreshSessions.mockClear();
  h.call.mockReset().mockImplementation((method, params) => {
    if (method === 'host.session.read') {
      return new Promise((resolve) => {
        h.reads.push({ params, resolve });
      });
    }
    return Promise.resolve({});
  });
  h.callStream.mockReset().mockImplementation((_method, _params, handlers) => {
    h.handlers = handlers;
    return { cancel: vi.fn(), detach: vi.fn() };
  });
});

describe('a completed turn never leaves the transcript', () => {
  it('survives the stream minting a brand-new session id', async () => {
    render(<ProfileChat />);
    expect(h.reads).toHaveLength(0);

    await act(async () => { send(); });
    act(() => h.handlers.onFrame({ event: 'session_start', session_id: 'sess-9' }));
    act(() => h.handlers.onFrame({ event: 'reply', text: 'the answer', session_id: 'sess-9' }));
    expect(assistantTexts()).toEqual(['the answer']);

    let done;
    await act(async () => { done = h.handlers.onDone(); });
    expect(assistantTexts()).toEqual(['the answer']);
    expect(document.querySelector('[data-skeleton]')).toBeNull();

    await act(async () => {
      await drainReads([LANDED]);
      await done;
    });
    expect(assistantTexts()).toEqual(['the answer']);
    expect(userTexts()).toEqual(['hola']);
    expect(h.call.mock.calls.filter(([m]) => m === 'host.session.read')).toHaveLength(2);
  });

  it('survives a completion refresh that joins a read started before the daemon saved', async () => {
    h.profile = { ...READY, latest_session: { kind: 'chat', id: 'sess-1' } };
    render(<ProfileChat />);
    await waitFor(() => expect(h.reads).toHaveLength(1));

    await act(async () => { send(); });
    act(() => h.handlers.onFrame({ event: 'session_start', session_id: 'sess-1' }));
    act(() => h.handlers.onFrame({ event: 'reply', text: 'the answer', session_id: 'sess-1' }));

    let done;
    await act(async () => { done = h.handlers.onDone(); });

    await act(async () => { answerPending([PREV]); });
    expect(assistantTexts()).toContain('the answer');

    await act(async () => {
      await drainReads([PREV, LANDED]);
      await done;
    });
    expect(assistantTexts()).toEqual(['the answer', 'earlier reply']);
    expect(userTexts()).toEqual(['hola', 'previous']);
  });

  it('recovering a finished turn from the sidecar also waits for the persisted turn', async () => {
    h.call.mockImplementation((method, params) => {
      if (method === 'host.chat.events_since') {
        return Promise.resolve({
          events: [
            { frame: { event: 'session_start', session_id: 'sess-9' } },
            { frame: { event: 'reply', text: 'the answer', session_id: 'sess-9' } },
            { frame: { event: 'done', session_id: 'sess-9' } },
          ],
        });
      }
      if (method === 'host.session.read') {
        return new Promise((resolve) => {
          h.reads.push({ params, resolve });
        });
      }
      return Promise.resolve({});
    });
    render(<ProfileChat />);

    await act(async () => { send(); });
    act(() => h.handlers.onFrame({ event: 'session_start', session_id: 'sess-9' }));

    let errored;
    await act(async () => { errored = h.handlers.onError(new Error('ws died')); });
    expect(assistantTexts()).toEqual(['the answer']);

    await act(async () => {
      await drainReads([LANDED]);
      await errored;
    });
    expect(assistantTexts()).toEqual(['the answer']);
    expect(userTexts()).toEqual(['hola']);
  });
});

describe('a turn is identified by the transcript frontier, not by its text', () => {
  const CONTINUE = { at: 10, ended_at: 10, user: 'continue', assistant: 'first answer', tools: [] };
  const MENTION = { at: 20, ended_at: 21, user: '@alice hey can you check?', assistant: 'she says yes', tools: [] };

  it('never swallows a repeated question: the streamed answer holds its place until the read carries it', async () => {
    const AGAIN = { at: 20, ended_at: 21, user: 'continue', assistant: 'second answer', tools: [] };
    h.text = 'continue';
    h.profile = { ...READY, latest_session: { kind: 'chat', id: 'sess-1' } };
    render(<ProfileChat />);
    await act(async () => { await drainReads([CONTINUE]); });
    expect(assistantTexts()).toEqual(['first answer']);

    await act(async () => { send(); });
    act(() => h.handlers.onFrame({ event: 'session_start', session_id: 'sess-1' }));
    act(() => h.handlers.onFrame({ event: 'reply', text: 'second answer' }));
    let done;
    await act(async () => { done = h.handlers.onDone(); });
    expect(assistantTexts()).toEqual(['second answer', 'first answer']);

    await act(async () => {
      await drainReads([CONTINUE, AGAIN]);
      await done;
    });
    expect(assistantTexts()).toEqual(['second answer', 'first answer']);
    expect(userTexts()).toEqual(['continue', 'continue']);
  });

  it('shows exactly one copy of an @-mention turn, which the daemon persists under a rewritten user string', async () => {
    h.text = 'hey @alice can you check?';
    render(<ProfileChat />);

    await act(async () => { send(); });
    act(() => h.handlers.onFrame({ event: 'session_start', session_id: 'sess-9' }));
    act(() => h.handlers.onFrame({ event: 'reply', text: 'she says yes' }));
    let done;
    await act(async () => { done = h.handlers.onDone(); });
    await act(async () => {
      await drainReads([MENTION]);
      await done;
    });

    expect(userTexts()).toEqual(['@alice hey can you check?']);
    expect(assistantTexts()).toEqual(['she says yes']);
  });

  it('refuses a second send while the turn is still streaming', async () => {
    render(<ProfileChat />);
    await act(async () => { send(); });
    expect(document.querySelector('[data-send]').getAttribute('data-busy')).toBe('true');
    expect(document.querySelector('[data-stop]')).not.toBeNull();

    h.text = 'otra';
    await act(async () => { send(); });
    expect(h.callStream).toHaveBeenCalledTimes(1);
    expect(userTexts()).toEqual(['hola']);
  });

  it('refuses a double tap that lands in one batch, before any re-render', async () => {
    render(<ProfileChat />);
    await act(async () => {
      send();
      send();
    });
    expect(h.callStream).toHaveBeenCalledTimes(1);
    expect(userTexts()).toEqual(['hola']);
    expect(h.callStream.mock.calls[0][1].text).toBe('hola');
  });

  it('stopping a turn keeps the partial on screen while the read it triggers is still in flight', async () => {
    render(<ProfileChat />);

    await act(async () => { send(); });
    act(() => h.handlers.onFrame({ event: 'session_start', session_id: 'sess-9' }));
    act(() => h.handlers.onFrame({ event: 'reply', text: 'partial answer' }));

    await act(async () => { stop(); });
    expect(assistantTexts()).toEqual(['partial answer']);
    expect(userTexts()).toEqual(['hola']);

    const INTERRUPTED = { at: 20, ended_at: 21, user: 'hola', assistant: 'partial answer', tools: [], unfinished: true };
    await act(async () => { await drainReads([INTERRUPTED]); });
    expect(assistantTexts()).toEqual(['partial answer']);
    expect(userTexts()).toEqual(['hola']);
  });

  it('stopping a turn pulls the interrupted turn the daemon kept', async () => {
    const INTERRUPTED = { at: 20, ended_at: 21, user: 'hola', assistant: 'partial', tools: [], unfinished: true };
    scriptReads(() => [INTERRUPTED]);
    render(<ProfileChat />);

    await act(async () => { send(); });
    act(() => h.handlers.onFrame({ event: 'session_start', session_id: 'sess-9' }));
    act(() => h.handlers.onFrame({ event: 'assistant_delta', text: 'part' }));
    const before = readParams().length;

    await act(async () => { stop(); });
    expect(readParams().length).toBeGreaterThan(before);
    await waitFor(() => expect(assistantTexts()).toEqual(['partial']));
    expect(userTexts()).toEqual(['hola']);
  });
});

describe('answer with a save warning', () => {
  const warning = 'The final turn was not saved. Check completed actions before retrying.';
  const answer = 'I **paused** the job.\n\nThe other schedules are active.';
  const action = () => screen.queryByRole('button', { name: 'Copy answer' });

  async function failSave(text, { replay = false, echo = false, chunks = [] } = {}) {
    const start = { event: 'session_start', session_id: 'sess-9' };
    const reply = { event: 'reply', text, session_id: 'sess-9' };
    if (replay) {
      const frames = [start, ...chunks.map((text) => ({ event: 'assistant_delta', text })), reply,
        { event: 'error', text: warning, code: 'save_failed' }, { event: 'done' }];
      h.call.mockImplementation(async (m) => m === 'host.chat.events_since' ? { events: frames.map((frame) => ({ frame })) } : {});
    }
    render(<ProfileChat />);
    await act(async () => { send(); });
    act(() => {
      h.handlers.onFrame(start);
      if (echo) {
        h.handlers.onFrame({ event: 'tool_start', name: 'ask_user', tool_id: 'ask', args: { question: 'Which day?' } });
        h.handlers.onFrame({ event: 'tool_end', tool_id: 'ask', output: text });
      }
      h.handlers.onFrame(replay ? { event: 'assistant_delta', text: 'partial' } : reply);
    });
    expect(action()).toBeNull();
    const error = replay ? new Error('socket closed') : new RpcError(-32003, warning, { code: 'save_failed' });
    await act(async () => { await h.handlers.onError(error); });
    expect(screen.getByText(warning)).toBeTruthy();
  }

  it.each([false, true])('copies just the visible reply on tap, including after recovery (%s)', async (replay) => {
    scriptReads(() => []);
    await failSave(answer, { replay });
    expect(assistantTexts()).toEqual([answer]);
    expect(JSON.parse(action().dataset.style)).toMatchObject({ minHeight: 44, alignSelf: 'stretch' });
    expect(h.clipboard).not.toHaveBeenCalled();
    await act(async () => { fireEvent.click(action()); });
    expect(h.clipboard).toHaveBeenCalledExactlyOnceWith(answer);
    expect(h.toast).toHaveBeenCalledWith({ title: 'Copied', kind: 'success' });
    expect(screen.getByRole('alert').textContent).toBe(warning);
    expect(h.callStream).toHaveBeenCalledTimes(1);
    expect(h.toast).not.toHaveBeenCalledWith(expect.objectContaining({ title: 'Answer saved, not shown' }));
  });

  it('keeps the complete recovered text when the replay shortened the final frame', async () => {
    const first = 'a'.repeat(8189);
    const chunks = [first, 'b'.repeat(25000), ' last words'];
    await failSave(first + '…', { replay: true, chunks });
    await act(async () => { fireEvent.click(action()); });
    expect(h.clipboard.mock.calls[0][0]).toHaveLength(chunks.join('').length);
    expect(h.clipboard).toHaveBeenCalledExactlyOnceWith(chunks.join(''));
  });

  it('keeps the followed reply when the refresh only finds an unfinished stub', async () => {
    h.profile.latest_session = { kind: 'chat', id: 'sess-9' };
    const stub = { at: 7, user: 'Pause the job', assistant: '', tools: [] };
    let active = true;
    h.call.mockImplementation(async (m, params) => m === 'host.session.read'
      ? { ...sliceFor(params, [{ ...stub, unfinished: !active }]), in_flight: active }
      : {});
    render(<ProfileChat />);
    await waitFor(() => expect(h.callStream).toHaveBeenCalledWith('host.chat.follow', expect.anything(), expect.anything()));
    active = false;
    await act(async () => {
      h.handlers.onFrame({ event: 'reply', text: answer });
      h.handlers.onError(new RpcError(-32003, warning, { code: 'save_failed' }));
    });
    await waitFor(() => expect(readParams().length).toBeGreaterThan(1));
    expect(assistantTexts()).toEqual([answer]);
    expect(screen.getByRole('alert').textContent).toBe(warning);
    expect(document.querySelector('[data-send]').dataset.busy).toBe('false');
    await act(async () => { fireEvent.click(action()); });
    expect(h.clipboard).toHaveBeenCalledExactlyOnceWith(answer);
    act(() => { h.sessions.onNew(); });
    expect(action()).toBeNull();
  });

  it.each([null, 'another'])('keeps a failed preview out of a different chat (%s)', async (next) => {
    h.call.mockImplementation(async (m) => m === 'host.profile.detail' ? { voice_auto_read: true } : {});
    await failSave(answer);
    expect(action()).toBeTruthy();
    act(() => { if (next) h.sessions.onPick(next); else h.sessions.onNew(); });
    expect(assistantTexts()).not.toContain(answer);
    expect(screen.queryByText(warning)).toBeNull();
    expect(action()).toBeNull();
    expect(h.readAloud).not.toHaveBeenCalled();
  });

  it.each([true, false])('keeps the stream when picking its new session (session_start: %s)', async (started) => {
    scriptReads(() => []);
    render(<ProfileChat />);
    await act(async () => { send(); });
    const stream = h.handlers;
    act(() => {
      if (started) stream.onFrame({ event: 'session_start', session_id: 'sess-9' });
      stream.onFrame({ event: 'reply', text: answer, session_id: 'sess-9' });
    });
    await act(async () => { h.sessions.onPick('sess-9'); });
    expect(h.callStream.mock.results[0].value.detach).not.toHaveBeenCalled();
    await act(async () => { await stream.onError(new RpcError(-32003, warning, { code: 'save_failed' })); });
    expect(assistantTexts()).toEqual([answer]);
    await act(async () => { fireEvent.click(action()); });
    expect(h.clipboard).toHaveBeenCalledExactlyOnceWith(answer);
  });

  it.each([null, 'another'])('ignores a late save warning after switching chats (%s)', async (next) => {
    h.profile.latest_session = { kind: 'chat', id: 'sess-9' };
    h.call.mockImplementation(async (m, p) => {
      if (m === 'host.session.read') return sliceFor(p, p.id === 'another' ? [PREV] : []);
      return m === 'host.profile.detail' ? { voice_auto_read: true } : {};
    });
    render(<ProfileChat />);
    await act(async () => { send(); });
    const stream = h.handlers;
    const handle = h.callStream.mock.results[0].value;
    act(() => { stream.onFrame({ event: 'reply', text: answer, session_id: 'sess-9' }); });
    expect(assistantTexts()).toEqual([answer]);
    act(() => { h.sessions.onPick('sess-9'); });
    expect(handle.detach).not.toHaveBeenCalled();
    await act(async () => { if (next) h.sessions.onPick(next); else h.sessions.onNew(); });
    expect(assistantTexts()).not.toContain(answer);
    expect(handle.detach).toHaveBeenCalledTimes(1);
    expect(handle.cancel).not.toHaveBeenCalled();
    await act(async () => { await stream.onError(new RpcError(-32003, warning, { code: 'save_failed' })); });
    expect(h.sessions.activeSessionId).toBe(next);
    expect(action()).toBeNull();
    expect(screen.queryByText(warning)).toBeNull();
    expect(h.readAloud).not.toHaveBeenCalled();
    expect(document.querySelector('[data-send]').dataset.busy).toBe('false');
  });

  it('clears a failed first answer on New session even when no session id arrived', async () => {
    render(<ProfileChat />);
    await act(async () => { send(); });
    act(() => { h.handlers.onFrame({ event: 'reply', text: answer }); });
    await act(async () => { await h.handlers.onError(new RpcError(-32003, warning, { code: 'save_failed' })); });
    expect(action()).toBeTruthy();
    act(() => { h.sessions.onNew(); });
    expect(action()).toBeNull();
  });

  it('keeps the warning and allows another attempt when the clipboard refuses', async () => {
    h.clipboard.mockResolvedValueOnce(false);
    await failSave(answer);
    await act(async () => { fireEvent.click(action()); });
    expect(h.toast).toHaveBeenCalledWith({ title: 'Couldn’t copy', kind: 'danger' });
    expect(screen.getByText(warning)).toBeTruthy();
    expect(action()).toBeTruthy();
  });

  it.each(['', '  \n  ', 'Tuesday'])('offers no copy for blank text or a hidden question echo (%j)', async (text) => {
    await failSave(text, { echo: text === 'Tuesday' });
    expect(action()).toBeNull();
    expect(h.clipboard).not.toHaveBeenCalled();
  });
});

describe('a read that never carries the turn is surfaced, not silent', () => {
  it('tells the reader the transcript did not load instead of blanking the turn quietly', async () => {
    scriptReads(() => null);
    render(<ProfileChat />);

    await act(async () => { send(); });
    act(() => h.handlers.onFrame({ event: 'session_start', session_id: 'sess-9' }));
    act(() => h.handlers.onFrame({ event: 'assistant_delta', text: 'the answer' }));
    await act(async () => { h.handlers.onDone({ session_id: 'sess-9' }); });

    await waitFor(() => expect(h.toast).toHaveBeenCalled());
    expect(h.toast.mock.calls[0][0].title).toMatch(/not shown/i);
  });

  it('does not hold the turn on screen waiting for the sessions list, so nothing renders twice', async () => {
    h.refreshSessions.mockImplementation(() => new Promise(() => {}));
    scriptReads(() => [LANDED]);
    render(<ProfileChat />);

    await act(async () => { send(); });
    act(() => h.handlers.onFrame({ event: 'session_start', session_id: 'sess-9' }));
    act(() => h.handlers.onFrame({ event: 'assistant_delta', text: 'the answer' }));
    await act(async () => { h.handlers.onDone({ session_id: 'sess-9' }); });

    await waitFor(() => expect(assistantTexts()).toEqual(['the answer']));
    expect(userTexts()).toEqual(['hola']);
  });

  it('survives two stop taps landing in one batch', async () => {
    const INTERRUPTED = { at: 20, ended_at: 21, user: 'hola', assistant: 'partial', tools: [], unfinished: true };
    scriptReads(() => [INTERRUPTED]);
    render(<ProfileChat />);

    await act(async () => { send(); });
    act(() => h.handlers.onFrame({ event: 'session_start', session_id: 'sess-9' }));
    act(() => h.handlers.onFrame({ event: 'reply', text: 'partial' }));

    await act(async () => { stop(); stop(); });
    expect(userTexts()).toEqual(['hola']);
    expect(assistantTexts()).toEqual(['partial']);
  });
});
