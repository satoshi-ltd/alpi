import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render } from '@testing-library/react';

afterEach(cleanup);

const h = vi.hoisted(() => ({
  call: vi.fn(async () => ({})),
  refreshTranscript: vi.fn(),
  refreshTasks: vi.fn(async () => {}),
  eventHandler: null,
  posts: [],
  wg: null,
  transcript: null,
  invalidateTranscript: undefined,
  reloadTranscript: undefined,
  summaries: { profiles: [] },
  painted: [],
}));

vi.mock('../src/features/sheets/ConnectionSheet', () => ({ ConnectionSheet: () => null }));
vi.mock('react-native', () => {
  const View = ({ children, style, accessibilityLabel, ...p }) =>
    React.createElement(
      'div',
      { ...p, ...(accessibilityLabel ? { 'aria-label': accessibilityLabel } : {}) },
      children,
    );
  const Text = ({ children, style, numberOfLines, accessibilityRole, ...p }) =>
    React.createElement('span', p, children);
  const Pressable = ({ children, onPress, onLongPress, style, hitSlop, accessibilityLabel, android_ripple, ...p }) =>
    React.createElement(
      'button',
      { type: 'button', onClick: onPress, onContextMenu: onLongPress, 'aria-label': accessibilityLabel, ...p },
      children instanceof Function ? children({ pressed: false }) : children,
    );
  return {
    View,
    Text,
    Pressable,
    FlatList: ({ data = [], renderItem, keyExtractor }) =>
      React.createElement(
        'div',
        { 'data-list': 'posts' },
        data.map((item, index) =>
          React.createElement(
            'div',
            { key: keyExtractor ? keyExtractor(item, index) : index },
            renderItem({ item, index }),
          )),
      ),
    Dimensions: { get: () => ({ height: 800, width: 400 }), addEventListener: () => ({ remove: () => {} }) },
    KeyboardAvoidingView: ({ children }) => React.createElement('div', {}, children),
    ScrollView: ({ children, horizontal, style, contentContainerStyle, ...p }) =>
      React.createElement('div', { ...p }, children),
    Platform: { OS: 'ios', select: (s) => s?.ios ?? s?.default },
    AppState: { addEventListener: () => ({ remove: () => {} }), currentState: 'active' },
    Keyboard: { addListener: () => ({ remove: () => {} }), dismiss: () => {} },
    StyleSheet: { create: (s) => s },
  };
});

vi.mock('expo-router', () => ({
  usePathname: () => '/wg/alpha',
  useRouter: () => ({ push: vi.fn(), back: vi.fn(), canGoBack: () => true }),
  useLocalSearchParams: () => ({ id: 'alpha' }),
}));

vi.mock('react-native-safe-area-context', () => ({
  SafeAreaView: ({ children }) => React.createElement('div', {}, children),
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

vi.mock('../src/theme/ThemeContext', () => {
  const theme = {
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
  };
  return { useTheme: () => theme };
});

vi.mock('../src/components/ActionSheet', () => ({ ActionSheet: () => null }));
vi.mock('../src/components/Banner', () => ({ Banner: ({ kind, children }) => React.createElement('div', { 'data-banner': kind }, children) }));
vi.mock('../src/components/Diamond', () => ({ Diamond: () => null }));
vi.mock('../src/components/Fold', () => ({ Fold: () => null }));
vi.mock('../src/components/Dot', () => ({ Dot: () => null }));
vi.mock('../src/components/Icon', () => ({ Icon: () => null }));
vi.mock('../src/components/Meter', () => ({ Meter: () => null }));
vi.mock('../src/components/Toast', () => ({ useToast: () => vi.fn() }));

vi.mock('../src/features/chat/Bubble', () => ({
  WorkgroupMessage: ({ body }) => {
    h.painted.push(body);
    return React.createElement('span', { 'data-post': 'true' }, body);
  },
}));
vi.mock('../src/features/chat/ChatSkeleton', () => ({ ChatSkeleton: () => React.createElement('div', { 'data-skeleton': 'wg' }) }));
vi.mock('../src/features/chat/Composer', () => ({
  Composer: ({ onSend, disabled }) =>
    React.createElement(
      'button',
      { type: 'button', 'data-send': 'true', disabled: !!disabled, onClick: () => onSend('hola') },
      'send',
    ),
}));
vi.mock('../src/features/chat/MarkerCard', () => ({
  MarkerCard: ({ children, stale }) => {
    h.painted.push(`${stale ? 'stale ' : ''}card ${children}`);
    return null;
  },
}));
vi.mock('../src/features/chat/MessageActionsSheet', () => ({ MessageActionsSheet: () => null }));
vi.mock('../src/features/chat/PipelineStrip', () => ({ PipelineStrip: () => null }));
vi.mock('../src/features/chat/SoundWave', () => ({ SoundWave: () => null }));
vi.mock('../src/features/sheets/TasksSheet', () => ({ TasksSheet: () => null }));
vi.mock('../src/features/aln/deeplink', () => ({ isForeignConnection: () => false }));

vi.mock('../src/hooks/useActiveRole', () => ({ useCanAdminEarly: () => true }));
vi.mock('../src/hooks/useDaemonData', () => ({
  useProfileSummaries: () => ({ data: h.summaries, loading: false, refresh: vi.fn() }),
  useWorkgroups: () => ({ data: { workgroups: h.wg ? [h.wg] : [] }, loading: false, refresh: vi.fn() }),
  useWorkgroupMembers: () => ({ data: { members: [] }, loading: false, refresh: vi.fn() }),
  useWorkgroupTasks: () => ({ data: null, loading: false, refresh: h.refreshTasks }),
  useWorkgroupTranscript: () => ({
    data: h.transcript ?? { posts: h.posts },
    loading: false,
    refresh: h.refreshTranscript,
    invalidate: h.invalidateTranscript,
    reload: h.reloadTranscript,
  }),
}));
vi.mock('../src/hooks/useDebouncedCallback', () => ({ useDebouncedCallback: (fn) => fn }));
vi.mock('../src/hooks/useEvents', () => ({
  useEventEffect: (kinds, fn) => { h.eventHandler = (ev) => { if (!ev.event || kinds.includes(ev.event)) fn(ev); }; },
}));
vi.mock('../src/lib/EndpointContext', () => ({
  useEndpoint: () => ({
    endpoint: { id: 'c1', name: 'casa', url: 'http://casa' },
    activeId: 'c1',
    call: h.call,
    probeState: new Map([['c1', 'online']]),
  }),
}));
vi.mock('../src/lib/readAloud', () => ({ enqueueReadAloud: vi.fn() }));

import WorkgroupChat from '../app/wg/[id].jsx';

const WG = {
  id: 'alpha',
  name: 'alpha',
  profile: 'doc',
  hub_id: 'doc',
  is_hub: true,
  paused: false,
  auto_read: false,
  mtime: 1,
};

const LANDED = { seq: 1, from: '@doc', from_pubkey: 'local:doc', body: 'hola' };

function postTexts() {
  return [...document.querySelectorAll('[data-post]')].map((el) => el.textContent);
}

function send() {
  fireEvent.click(document.querySelector('[data-send]'));
}

beforeEach(() => {
  h.call.mockReset().mockResolvedValue({});
  h.refreshTasks.mockClear();
  h.eventHandler = null;
  h.posts = [];
  h.wg = { ...WG };
  h.refreshTranscript = vi.fn(async () => ({ posts: h.posts }));
  h.transcript = null;
  h.invalidateTranscript = undefined;
  h.reloadTranscript = undefined;
  h.painted = [];
});

describe('a posted workgroup message never leaves the thread', () => {
  it('keeps the post visible when the refresh that follows it comes back without it', async () => {
    render(<WorkgroupChat />);
    await act(async () => { send(); });
    expect(postTexts()).toEqual(['hola']);
  });

  it('keeps the post visible when a wg.post event fires while the post refresh is still in flight', async () => {
    h.refreshTranscript = vi.fn(() => new Promise(() => {}));
    render(<WorkgroupChat />);
    await act(async () => { send(); });
    expect(postTexts()).toEqual(['hola']);

    await act(async () => { h.eventHandler({ data: { wg_id: 'alpha' } }); });
    expect(postTexts()).toEqual(['hola']);
  });

  it('shows exactly one copy once the transcript carries the post', async () => {
    render(<WorkgroupChat />);
    await act(async () => { send(); });

    h.posts = [LANDED];
    await act(async () => { h.eventHandler({ data: { wg_id: 'alpha' } }); });
    expect(postTexts()).toEqual(['hola']);
  });

  it('keeps the failed post on screen with its error', async () => {
    h.call.mockRejectedValue(new Error('offline'));
    render(<WorkgroupChat />);
    await act(async () => { send(); });
    expect(postTexts()).toEqual(['hola']);
    expect(document.body.textContent).toMatch(/offline/);
  });
});

describe('the open workgroup catches up after missed events', () => {
  it('re-reads transcript and task state on a stream reconnect, a block or a change of its own workgroup only', async () => {
    render(<WorkgroupChat />);
    h.refreshTranscript.mockClear();
    h.refreshTasks.mockClear();

    await act(async () => { h.eventHandler({ event: 'stream.connected', data: {} }); });
    expect(h.refreshTranscript).toHaveBeenCalledTimes(1);
    expect(h.refreshTasks).toHaveBeenCalledTimes(1);

    await act(async () => { h.eventHandler({ event: 'wg.blocked', data: { wg_id: 'alpha' } }); });
    await act(async () => { h.eventHandler({ event: 'workgroup_changed', data: { wg_id: 'alpha' } }); });
    expect(h.refreshTasks).toHaveBeenCalledTimes(3);

    await act(async () => { h.eventHandler({ event: 'wg.post', data: { wg_id: 'beta' } }); });
    expect(h.refreshTasks).toHaveBeenCalledTimes(3);
  });
});

describe('the open workgroup reads no more than the event calls for', () => {
  beforeEach(() => {
    h.invalidateTranscript = vi.fn(async () => ({ posts: h.posts }));
    h.reloadTranscript = vi.fn(async () => ({ posts: h.posts }));
  });

  it('asks only for the new posts on a post, a close or a block', async () => {
    render(<WorkgroupChat />);
    for (const event of ['wg.post', 'wg.done', 'wg.blocked']) {
      await act(async () => { h.eventHandler({ event, data: { wg_id: 'alpha' } }); });
    }
    expect(h.invalidateTranscript).toHaveBeenCalledTimes(3);
    expect(h.reloadTranscript).not.toHaveBeenCalled();
  });

  it('reads the whole tail on a reconnect, a membership change or a change of the workgroup', async () => {
    render(<WorkgroupChat />);
    await act(async () => { h.eventHandler({ event: 'stream.connected', data: {} }); });
    await act(async () => { h.eventHandler({ event: 'workgroup_members', data: { wg_id: 'alpha' } }); });
    await act(async () => { h.eventHandler({ event: 'workgroup_changed', data: { wg_id: 'alpha' } }); });
    expect(h.reloadTranscript).toHaveBeenCalledTimes(3);
    expect(h.invalidateTranscript).not.toHaveBeenCalled();
  });
});

describe('an appended post paints only what it changes', () => {
  const said = (seq, body, author = 'pk-a') => ({ seq, from: '@a', from_pubkey: author, body });

  it('leaves the posts already on screen alone', () => {
    const known = [said(1, 'one'), said(2, 'two', 'pk-b')];
    h.transcript = { posts: known };
    const view = render(<WorkgroupChat />);
    expect([...h.painted].sort()).toEqual(['one', 'two']);

    h.painted = [];
    h.transcript = { posts: [...known, said(3, 'three')] };
    view.rerender(<WorkgroupChat />);

    expect(h.painted).toEqual(['three']);
  });

  it('repaints an earlier #working only when the new post supersedes it', () => {
    const known = [said(1, '#working on it'), said(2, 'two', 'pk-b')];
    h.transcript = { posts: known };
    const view = render(<WorkgroupChat />);
    expect([...h.painted].sort()).toEqual(['card on it', 'two']);

    h.painted = [];
    h.transcript = { posts: [...known, said(3, 'three', 'pk-c')] };
    view.rerender(<WorkgroupChat />);
    expect(h.painted).toEqual(['three']);

    h.painted = [];
    h.transcript = { posts: [...h.transcript.posts, said(4, 'still here')] };
    view.rerender(<WorkgroupChat />);
    expect([...h.painted].sort()).toEqual(['stale card on it', 'still here']);
  });
});
