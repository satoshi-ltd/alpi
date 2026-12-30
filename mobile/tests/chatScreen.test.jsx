import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';

afterEach(cleanup);

const h = vi.hoisted(() => ({
  dismiss: vi.fn(),
  push: vi.fn(),
  replace: vi.fn(),
  noEndpoint: false,
  back: vi.fn(),
  call: vi.fn(async () => ({})),
  refreshSummaries: vi.fn(async () => {}),
  refreshSessions: vi.fn(async () => {}),
  refreshSession: vi.fn(async () => {}),
  canAdmin: true,
  status: 'online',
  profile: null,
  ctxTokens: 0,
  params: { id: 'doc' },
  sessionIds: [],
  att: null,
  stream: { pendingTurn: null, isStreaming: false },
  needs: false,
}));

vi.mock('../src/features/sheets/ConnectionSheet', () => ({ ConnectionSheet: () => null }));
vi.mock('../src/hooks/useAttention', () => ({ useAttention: () => ({ att: h.att, refresh: () => {} }) }));
vi.mock('react-native', () => {
  const View = ({ children, style, accessibilityLabel, ...p }) =>
    React.createElement(
      'div',
      { ...p, ...(accessibilityLabel ? { 'aria-label': accessibilityLabel } : {}) },
      children,
    );
  const Text = ({ children, style, numberOfLines, ...p }) => React.createElement('span', p, children);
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
    FlatList: () => null,
    KeyboardAvoidingView: ({ children }) => React.createElement('div', {}, children),
    ScrollView: ({ children, horizontal, directionalLockEnabled, showsHorizontalScrollIndicator, style, contentContainerStyle, ...p }) =>
      React.createElement(
        'div',
        { ...p, 'data-scroll': horizontal ? 'horizontal' : 'vertical' },
        children,
      ),
    Modal: ({ children, visible }) => (visible ? React.createElement('div', { 'data-modal': 'open' }, children) : null),
    useWindowDimensions: () => ({ width: 393, height: 852 }),
    Platform: { OS: 'ios', select: (s) => s?.ios ?? s?.default },
    AppState: { addEventListener: () => ({ remove: () => {} }), currentState: 'active' },
    Dimensions: { get: () => ({ height: 852, width: 393 }), addEventListener: () => ({ remove: () => {} }) },
    Keyboard: { addListener: () => ({ remove: () => {} }), dismiss: h.dismiss },
    StyleSheet: { create: (s) => s },
  };
});

vi.mock('expo-router', () => ({
  useNavigation: () => ({ addListener: () => () => {} }),
  usePathname: () => '/chat/doc',
  useRouter: () => ({ push: h.push, back: h.back, replace: h.replace, canGoBack: () => true }),
  useLocalSearchParams: () => h.params,
}));

vi.mock('react-native-safe-area-context', () => ({
  SafeAreaView: ({ children }) => React.createElement('div', {}, children),
  useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }),
}));

vi.mock('../src/theme/ThemeContext', () => ({
  useTheme: () => ({
    colors: {
      bg: '#fff', bgElev: '#fff', bgPane: '#fff', bgInput: '#f1f3f5', line: '#eee', line2: '#ddd',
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

vi.mock('../src/components/ActionSheet', () => ({
  ActionSheet: ({ open, title, subtitle, actions = [] }) =>
    open
      ? React.createElement(
          'div',
          { 'data-sheet': title, 'data-subtitle': subtitle ?? '' },
          actions.map((a, i) =>
            a.divider
              ? React.createElement('hr', { key: `d-${i}` })
              : React.createElement(
                  'button',
                  { key: a.id, type: 'button', 'data-action': a.id, 'data-detail': a.detail, 'data-value': a.kind === 'switch' ? String(a.value) : undefined, onClick: a.onPress ?? (() => a.onValueChange?.(!a.value)) },
                  a.label,
                )),
        )
      : null,
}));
vi.mock('../src/components/Banner', () => ({
  Banner: ({ kind, children, action, onAction }) =>
    React.createElement('div', { 'data-banner': kind }, children, action ? React.createElement('button', { type: 'button', 'data-banner-action': action, onClick: onAction }) : null),
}));
vi.mock('../src/components/Button', () => ({ Button: ({ title, onPress }) => React.createElement('button', { type: 'button', onClick: onPress }, title) }));
vi.mock('../src/components/Diamond', () => ({ Diamond: () => React.createElement('span', { 'data-diamond': 'true' }) }));
vi.mock('../src/components/Fold', () => ({ Fold: ({ shape, color, size, outlined, state }) => React.createElement('span', { 'data-shape': shape ?? 'round', 'data-color': color, 'data-size': size, 'data-outlined': String(!!outlined), 'data-state': state ?? '' }) }));
vi.mock('../src/components/Icon', () => ({ Icon: ({ name }) => React.createElement('span', { 'data-icon': name }) }));
vi.mock('../src/components/Meter', () => ({
  Meter: ({ label, value, tail, pct, compactText }) =>
    React.createElement('div', { 'data-meter': label, 'data-pct': String(pct), 'data-compact': compactText ?? '' }, `${value}${tail ?? ''}`),
}));
vi.mock('../src/components/Toast', () => ({ useToast: () => vi.fn() }));

vi.mock('../src/features/chat/Bubble', () => ({
  ProfileAssistantMessage: () => null,
  ProfileUserMessage: () => null,
}));
vi.mock('../src/features/chat/ChatSkeleton', () => ({ ChatSkeleton: () => React.createElement('div', { 'data-skeleton': 'chat' }) }));
vi.mock('../src/features/chat/Composer', () => ({
  Composer: ({ disabled, placeholder, modelChip, initialText, onSend, onResume, busy, onStop, light }) =>
    React.createElement(
      'div',
      { 'data-composer': placeholder, 'data-disabled': String(!!disabled), 'data-initial': initialText ?? '', 'data-resume': String(!!onResume), 'data-busy': String(!!busy), 'data-light': light ? `${light.kind}${light.warm ? ':warm' : ''}` : '' },
      React.createElement('button', { type: 'button', 'data-stop': '', onClick: () => onStop?.() }, 'stop'),
      modelChip ? React.createElement('button', { type: 'button', 'data-chip': modelChip.label, onClick: modelChip.onPress }, modelChip.label) : null,
      React.createElement('button', { type: 'button', 'data-send': '', onClick: () => onSend?.('thanks', []) }, 'send'),
    ),
}));
vi.mock('../src/features/chat/ModelEffortSheets', () => ({
  ModelEffortSheets: ({ open, onSave }) =>
    open
      ? React.createElement(
          'div',
          { 'data-model-sheets': 'open' },
          React.createElement('button', { type: 'button', onClick: () => onSave('model_reasoning.effort', 'high') }, 'save effort'),
        )
      : null,
}));
vi.mock('../src/features/chat/MessageActionsSheet', () => ({ MessageActionsSheet: () => null }));
vi.mock('../src/features/chat/Reasoning', () => ({ Reasoning: () => null }));
vi.mock('../src/features/chat/SoundWave', () => ({ SoundWave: () => null }));
vi.mock('../src/features/chat/ToolCallRow', () => ({ ToolModule: () => null }));
vi.mock('../src/features/sheets/SessionsSheet', () => ({ SessionsSheet: () => null }));
vi.mock('../src/features/aln/deeplink', () => ({ isForeignConnection: () => false }));

vi.mock('../src/hooks/useActiveRole', () => ({ useCanAdminEarly: () => h.canAdmin }));
vi.mock('../src/hooks/useChatSend', () => ({
  useChatSend: () => ({ send: vi.fn(), isSending: () => false, ...h.stream }),
}));
vi.mock('../src/hooks/useActivity', async (importOriginal) => ({
  ...(await importOriginal()),
  useActivity: () => ({ states: new Map(h.needs ? [['profile:doc', { state: 'needs-you' }]] : []) }),
}));
vi.mock('../src/hooks/useDaemonData', () => ({
  useProfileSummaries: () => ({
    data: { profiles: h.profile ? [h.profile] : [] },
    loading: false,
    refresh: h.refreshSummaries,
  }),
  useSessionsList: () => ({ data: { sessions: [] }, loading: false, refresh: h.refreshSessions }),
}));
vi.mock('../src/hooks/useDebouncedCallback', () => ({ useDebouncedCallback: (fn) => fn }));
vi.mock('../src/hooks/useEvents', () => ({ useEventEffect: () => {} }));
vi.mock('../src/hooks/useTurnFollow', () => ({
  useTurnFollow: (props) => (h.followProps = props, { turn: props.stub ? h.followTurn : null, cancel: h.followCancel }),
}));
vi.mock('../src/hooks/useSessionTranscript', () => ({
  isMissingSession: () => false,
  useSessionTranscript: (_profile, sid) => (h.sessionIds.push(sid ?? null), {
    data: { turns: h.turns ?? [], last_ctx_tokens: h.ctxTokens },
    loading: false,
    turnsOffset: 0,
    inFlight: !!h.inFlight,
    hasMore: false,
    loadOlder: vi.fn(),
    refresh: h.refreshSession,
  }),
}));
vi.mock('../src/lib/EndpointContext', () => ({
  useEndpoint: () => ({
    endpoint: h.noEndpoint ? null : { id: 'c1', name: 'casa', url: 'http://casa' },
    activeId: 'c1',
    call: h.call,
    probeState: new Map([['c1', h.status]]),
  }),
}));
vi.mock('../src/lib/readAloud', () => ({ enqueueReadAloud: vi.fn() }));
vi.mock('../src/lib/readState', () => ({ markProfileRead: vi.fn() }));

import { DAEMON_STATUS_BANNERS } from '../src/components/DaemonBanner';
import ProfileChat from '../app/chat/[id].jsx';
import { EMPTY } from '../../common/emptyCopy.mjs';
import { PaneContext } from '../src/nav/PaneContext';

const READY = {
  name: 'doc',
  accent: '#abc123',
  model: 'anthropic/claude-opus-5',
  provider_keys: ['anthropic'],
  paused: false,
};

function sheet() {
  return document.querySelector('[data-sheet]');
}

function action(id) {
  return document.querySelector(`[data-action="${id}"]`);
}

function openMenu() {
  fireEvent.click(screen.getByLabelText('More'));
}

beforeEach(() => {
  h.push.mockClear();
  h.call.mockClear().mockResolvedValue({});
  h.refreshSummaries.mockClear();
  h.refreshSessions.mockClear();
  h.refreshSession.mockClear();
  h.canAdmin = true;
  h.status = 'online';
  h.ctxTokens = 0;
  h.profile = { ...READY };
  h.params = { id: 'doc' };
  h.sessionIds = [];
  h.stream = { pendingTurn: null, isStreaming: false };
  h.needs = false;
  h.turns = [];
  h.inFlight = false;
  h.followTurn = null;
  h.followProps = null;
  h.followCancel = vi.fn();
});

describe('Profile chat header menu', () => {
  it('closes the composer keyboard before the menu sheet opens over it', () => {
    render(<ProfileChat />);
    h.dismiss.mockClear();
    openMenu();
    expect(h.dismiss).toHaveBeenCalled();
  });

  it('opens a sheet instead of navigating to settings', () => {
    render(<ProfileChat />);
    expect(sheet()).toBeNull();
    openMenu();
    expect(sheet()).toBeTruthy();
    expect(h.push).not.toHaveBeenCalled();
  });

  it('carries the eight desktop actions', () => {
    render(<ProfileChat />);
    openMenu();
    expect([...document.querySelectorAll('[data-action]')].map((el) => el.textContent)).toEqual([
      'Profile settings',
      'Pause profile',
      'Auto-read replies',
      'Skills',
      'Memory',
      'Tools',
      'Schedule',
      'Refresh thread',
    ]);
  });

  it('keeps the settings route as the deep destination', () => {
    render(<ProfileChat />);
    openMenu();
    fireEvent.click(action('settings'));
    expect(h.push).toHaveBeenCalledWith('/profile/doc/settings');
  });

  it('routes each brain entry to its own screen', () => {
    render(<ProfileChat />);
    openMenu();
    for (const id of ['skills', 'memory', 'tools', 'schedule']) fireEvent.click(action(id));
    expect(h.push.mock.calls.map(([r]) => r)).toEqual([
      '/profile/doc/brain/skills',
      '/profile/doc/brain/memory',
      '/profile/doc/brain/tools',
      '/profile/doc/schedule',
    ]);
  });

  it('pauses through the same config field the settings screen writes', () => {
    render(<ProfileChat />);
    openMenu();
    fireEvent.click(action('pause'));
    expect(h.call).toHaveBeenCalledWith('host.config.set_field', {
      profile: 'doc',
      key: 'paused',
      value: 'true',
    });
  });

  it('offers Resume once the profile is paused, matching the banner copy', () => {
    h.profile = { ...READY, paused: true };
    render(<ProfileChat />);
    expect(screen.getByText(/You can read the history/)).toBeTruthy();
    expect(screen.queryByText(/···/)).toBeNull();
    openMenu();
    expect(action('pause').textContent).toBe('Resume profile');
    fireEvent.click(action('pause'));
    expect(h.call).toHaveBeenCalledWith('host.config.set_field', {
      profile: 'doc',
      key: 'paused',
      value: 'false',
    });
  });

  it('resumes from the paused banner with the same toggle as the menu', () => {
    h.profile = { ...READY, paused: true };
    render(<ProfileChat />);
    const banner = document.querySelector('[data-banner="warning"]');
    fireEvent.click(banner.querySelector('[data-banner-action="Resume"]'));
    expect(h.call).toHaveBeenCalledWith('host.config.set_field', { profile: 'doc', key: 'paused', value: 'false' });
  });

  it('keeps Resume in the banner only and leaves the paused composer disabled without one', () => {
    h.profile = { ...READY, paused: true };
    render(<ProfileChat />);
    expect(document.querySelectorAll('[data-banner-action="Resume"]')).toHaveLength(1);
    const composer = document.querySelector('[data-composer]');
    expect(composer.getAttribute('data-disabled')).toBe('true');
    expect(composer.getAttribute('data-resume')).toBe('false');
  });

  it('toggles auto-read through the voice RPC and shows its state', () => {
    render(<ProfileChat />);
    openMenu();
    expect(action('auto-read').getAttribute('data-value')).toBe('false');
    fireEvent.click(action('auto-read'));
    expect(h.call).toHaveBeenCalledWith('host.voice.set_auto_read', { profile: 'doc', enabled: true });
  });

  it('refreshes the thread without navigating', () => {
    render(<ProfileChat />);
    openMenu();
    fireEvent.click(action('refresh'));
    expect(h.refreshSession).toHaveBeenCalled();
    expect(h.refreshSessions).toHaveBeenCalled();
    expect(h.push).not.toHaveBeenCalled();
  });

  it('leaves a non-admin the refresh entry only', () => {
    h.canAdmin = false;
    render(<ProfileChat />);
    openMenu();
    expect([...document.querySelectorAll('[data-action]')].map((el) => el.getAttribute('data-action'))).toEqual([
      'refresh',
    ]);
  });
});

describe('Profile chat failed jobs', () => {
  const FLAGGED = { schedules: [{ id: 'j1', title: 'weekly labs', message: 'timed out' }] };
  afterEach(() => { h.att = null; });

  it('marks the menu button while a job of the profile has failed', () => {
    h.att = FLAGGED;
    render(<ProfileChat />);
    expect(document.querySelector('[aria-label="More, 1 job failed"]')).toBeTruthy();
    expect(document.querySelector('[testid="failed-jobs-dot"]')).toBeTruthy();
  });

  it('shows nothing while no job failed, and nothing to a member', () => {
    render(<ProfileChat />);
    expect(document.querySelector('[testid="failed-jobs-dot"]')).toBeNull();
    cleanup();
    h.att = FLAGGED;
    h.canAdmin = false;
    render(<ProfileChat />);
    expect(document.querySelector('[testid="failed-jobs-dot"]')).toBeNull();
  });
});

describe('Profile chat meters', () => {
  it('draws context and budget as proportional bars on two panes', async () => {
    h.ctxTokens = 20_000;
    h.profile = { ...READY, budget_daily_usd: 2, budget_used_usd: 0.5 };
    h.call.mockImplementation(async (method) =>
      method === 'host.model.ctx_window' ? { ctx_window: 200_000 } : {});
    render(<PaneContext.Provider value={{ twoPane: true, side: 'detail' }}><ProfileChat /></PaneContext.Provider>);

    const budget = document.querySelector('[data-meter="Daily budget"]');
    expect(budget.getAttribute('data-pct')).toBe('0.25');
    expect(budget.textContent).toBe('$0.50/$2.00');

    await waitFor(() => expect(document.querySelector('[data-meter="Context window"]')).toBeTruthy());
    const ctx = document.querySelector('[data-meter="Context window"]');
    expect(ctx.getAttribute('data-pct')).toBe('0.1');
    expect(ctx.textContent).toBe('20K/200K');
  });

  it('keeps the phone header to the chip, shows model, context and spend in its popover and the profile menu, and keeps the bars in two panes', async () => {
    h.ctxTokens = 20_000;
    h.profile = { ...READY, budget_daily_usd: 2, budget_used_usd: 0.5 };
    h.call.mockImplementation(async (method) =>
      method === 'host.model.ctx_window' ? { ctx_window: 200_000 } : {});
    render(<ProfileChat />);
    await waitFor(() => expect(h.call.mock.calls.some(([m]) => m === 'host.model.ctx_window')).toBe(true));
    expect(document.querySelector('[data-meter]')).toBeNull();
    expect(document.querySelector('[testid="header-model"], [data-testid="header-model"]')).toBeNull();
    fireEvent.click(screen.getByLabelText('doc, profile details'));
    const popover = document.querySelector('[data-modal="open"]');
    expect(popover.textContent).toMatch('claude-opus-5');
    expect(popover.querySelector('[data-meter="Context window"]').textContent).toBe('20K/200K');
    expect(popover.querySelector('[data-meter="Daily budget"]').textContent).toBe('$0.50/$2.00');
    fireEvent.click(document.querySelector('[testid="details-backdrop"]'));
    expect(document.querySelector('[data-modal="open"]')).toBeNull();
    openMenu();
    await waitFor(() => expect(sheet().getAttribute('data-subtitle')).toMatch('10% context'));
    expect(sheet().getAttribute('data-subtitle')).toMatch('$0.50 of $2.00 today');
    expect(sheet().getAttribute('data-subtitle')).toMatch('claude-opus-5');
    cleanup();
    render(
      <PaneContext.Provider value={{ twoPane: true, side: 'detail' }}>
        <ProfileChat />
      </PaneContext.Provider>,
    );
    await waitFor(() => expect(document.querySelector('[data-meter="Context window"]')).toBeTruthy());
    expect(document.querySelector('[data-meter="Context window"]').getAttribute('data-compact')).toBe('');
    expect(document.querySelector('[data-meter="Daily budget"]').getAttribute('data-compact')).toBe('');
  });

  it('omits the context meter until the window is known', () => {
    h.ctxTokens = 20_000;
    render(<ProfileChat />);
    expect(document.querySelector('[data-meter="Context window"]')).toBeNull();
  });

  it('omits the budget meter when no cap is set', () => {
    render(<ProfileChat />);
    expect(document.querySelector('[data-meter="Daily budget"]')).toBeNull();
  });
});

describe('Profile chat shape', () => {
  it('carries the profile shape into the phone header at list size', () => {
    h.profile = { ...READY, shape: 'bell' };
    render(<ProfileChat />);
    const mark = document.querySelector('[data-shape="bell"]');
    expect(mark.getAttribute('data-color')).toBe('#abc123');
    expect(mark.getAttribute('data-size')).toBe('40');
  });

  it('hands the header no shape for a profile that has none', () => {
    render(<ProfileChat />);
    expect(document.querySelector('[data-shape="round"][data-size="40"]')).not.toBeNull();
  });
});

describe('Profile chat header state', () => {
  const header = () => document.querySelector('[data-size="40"]').getAttribute('data-state');

  it('rests while nothing runs', () => {
    render(<ProfileChat />);
    expect(header()).toBe('idle');
  });

  it('works while a turn streams and shows done when it ends cleanly, then rests', () => {
    vi.useFakeTimers();
    try {
      h.stream = { pendingTurn: { pending: true }, isStreaming: true };
      const view = render(<ProfileChat />);
      expect(header()).toBe('working');
      h.stream = { pendingTurn: { pending: false }, isStreaming: false };
      view.rerender(<ProfileChat />);
      expect(header()).toBe('done');
      act(() => vi.advanceTimersByTime(2400));
      expect(header()).toBe('idle');
    } finally {
      vi.useRealTimers();
    }
  });

  it('fails when the turn ends in an error', () => {
    h.stream = { pendingTurn: { pending: true }, isStreaming: true };
    const view = render(<ProfileChat />);
    h.stream = { pendingTurn: { pending: false, error: 'boom' }, isStreaming: false };
    view.rerender(<ProfileChat />);
    expect(header()).toBe('failed');
  });

  it('needs you while a question or permission waits', () => {
    h.needs = true;
    h.stream = { pendingTurn: { pending: true }, isStreaming: true };
    render(<ProfileChat />);
    expect(header()).toBe('needs');
  });

  it('reads paused for a paused profile', () => {
    h.profile = { ...READY, paused: true };
    render(<ProfileChat />);
    expect(header()).toBe('paused');
  });
});

describe('Profile chat model label', () => {
  function shown(text) {
    return [...document.querySelectorAll('span')].filter((el) => el.textContent === text);
  }

  it('names the provider-less model in the empty state', () => {
    render(<ProfileChat />);
    expect(shown('claude-opus-5').length).toBe(1);
    expect(document.body.textContent).not.toMatch('anthropic/claude-opus-5');
  });

  it('drops the gateway and the vendor from a three-segment id', () => {
    h.profile = { ...READY, model: 'openrouter/deepseek/deepseek-v4-flash-0731' };
    render(<ProfileChat />);
    expect(shown('deepseek-v4-flash-0731').length).toBe(1);
    expect(document.body.textContent).not.toMatch('openrouter');
  });

  it('keeps the header model read-only; the composer chip is the way to change it', () => {
    render(<ProfileChat />);
    expect(screen.queryByLabelText('Change model')).toBeNull();
    expect(document.querySelector('[data-chip]')).toBeTruthy();
  });

  it('labels the chip model · effort once the profile detail lands', async () => {
    h.call.mockImplementation(async (method) =>
      method === 'host.profile.detail' ? { model_reasoning_effort: 'medium' } : {});
    render(<ProfileChat />);
    await waitFor(() => expect(document.querySelector('[data-chip]').getAttribute('data-chip')).toBe('claude-opus-5 · medium'));
  });

  it('opens model and effort from the chip and saves through the settings field', async () => {
    render(<ProfileChat />);
    expect(document.querySelector('[data-model-sheets]')).toBeNull();
    fireEvent.click(document.querySelector('[data-chip]'));
    expect(document.querySelector('[data-model-sheets]')).toBeTruthy();
    fireEvent.click(screen.getByText('save effort'));
    await waitFor(() => expect(h.call).toHaveBeenCalledWith('host.config.set_field', { profile: 'doc', key: 'model_reasoning.effort', value: 'high' }));
    expect(h.push).not.toHaveBeenCalled();
    await waitFor(() => expect(h.refreshSummaries).toHaveBeenCalled());
  });

  it('gives a member no chip', () => {
    h.canAdmin = false;
    render(<ProfileChat />);
    expect(document.querySelector('[data-chip]')).toBeNull();
  });

  it('keeps a bare Ollama id whole', () => {
    h.profile = { ...READY, model: 'llama3', provider_keys: [], provider_ollama: ['llama3'] };
    render(<ProfileChat />);
    expect(shown('llama3').length).toBe(1);
    fireEvent.click(screen.getByLabelText('doc, profile details'));
    expect(shown('llama3').length).toBe(2);
    expect(screen.queryByText('Provider')).toBeNull();
  });
});

describe('Profile chat header layout', () => {
  function metaRow() {
    return document.querySelector('[data-scroll="horizontal"]');
  }

  it('scrolls model and meters while the controls stay outside the row', async () => {
    h.ctxTokens = 20_000;
    h.profile = { ...READY, budget_daily_usd: 2, budget_used_usd: 0.5 };
    h.call.mockImplementation(async (method) =>
      method === 'host.model.ctx_window' ? { ctx_window: 200_000 } : {});
    render(<PaneContext.Provider value={{ twoPane: true, side: 'detail' }}><ProfileChat /></PaneContext.Provider>);
    await waitFor(() => expect(document.querySelector('[data-meter="Context window"]')).toBeTruthy());

    expect(metaRow().querySelector('[data-meter="Context window"]')).toBeTruthy();
    expect(metaRow().querySelector('[data-meter="Daily budget"]')).toBeTruthy();
    expect(metaRow().textContent).toMatch('claude-opus-5');
    expect(metaRow().querySelector('[aria-label="Sessions"]')).toBeNull();
    expect(metaRow().querySelector('[aria-label="More"]')).toBeNull();
  });

  it('keeps Sessions and the menu hit-testable in both pane modes', () => {
    for (const twoPane of [false, true]) {
      const view = render(
        <PaneContext.Provider value={{ twoPane, side: 'detail' }}>
          <ProfileChat />
        </PaneContext.Provider>,
      );
      expect(document.querySelector('[data-scroll="horizontal"] [aria-label="More"]')).toBeNull();
      expect(screen.getByLabelText('Sessions')).toBeTruthy();
      openMenu();
      expect(sheet()).toBeTruthy();
      view.unmount();
    }
  });
});

describe('Profile chat daemon health', () => {
  it('shows an offline banner in the detail pane and refuses the send', () => {
    h.status = 'offline';
    render(<ProfileChat />);
    expect(document.querySelector('[data-banner="danger"]').textContent).toMatch(/Daemon unreachable/);
    expect(document.querySelector('[data-composer]').getAttribute('data-disabled')).toBe('true');
  });

  it('shows a disabled-connection banner and refuses the send', () => {
    h.status = 'disabled';
    render(<ProfileChat />);
    expect(document.querySelector('[data-banner="warning"]').textContent).toMatch(/disabled by host/);
    expect(document.querySelector('[data-composer]').getAttribute('data-disabled')).toBe('true');
  });

  it('shows an auth-failed banner and refuses the send', () => {
    h.status = 'auth-failed';
    render(<ProfileChat />);
    expect(document.querySelector('[data-banner="danger"]').textContent).toMatch(/Token rejected/);
    expect(document.querySelector('[data-composer]').getAttribute('data-disabled')).toBe('true');
  });

  it('leaves a healthy daemon bannerless with a live composer', () => {
    render(<ProfileChat />);
    expect(document.querySelector('[data-banner]')).toBeNull();
    expect(document.querySelector('[data-composer]').getAttribute('data-disabled')).toBe('false');
  });

  it('explains every down status with the shared mapping copy', () => {
    for (const [status, entry] of Object.entries(DAEMON_STATUS_BANNERS)) {
      h.status = status;
      const view = render(<ProfileChat />);
      const banner = document.querySelector('[data-banner]');
      expect(banner.getAttribute('data-banner'), status).toBe(entry.kind);
      expect(banner.textContent, status).toContain(entry.message);
      expect(document.querySelector('[data-composer]').getAttribute('data-disabled'), status).toBe('true');
      view.unmount();
    }
  });
});

describe('Reply from a notification', () => {
  const LATEST = { ...READY, latest_session: { kind: 'chat', id: 's-latest', updated_at: 1 } };

  it('opens a fresh session with the quote waiting in the composer', () => {
    h.profile = LATEST;
    h.params = { id: 'doc', fresh: '1', draft: '> **Daily mail digest**\n\n' };
    const { container } = render(<ProfileChat />);
    expect(container.querySelector('[data-composer]').getAttribute('data-initial')).toBe('> **Daily mail digest**\n\n');
    expect(h.sessionIds).not.toContain('s-latest');
    expect(h.sessionIds.at(-1)).toBeNull();
  });

  it('does not start over or quote again when the chat remounts after the reply was sent', () => {
    h.profile = LATEST;
    h.params = { id: 'doc', fresh: 'spent-1', draft: '> **Daily mail digest**\n\n' };
    const first = render(<ProfileChat />);
    fireEvent.click(first.container.querySelector('[data-send]'));
    first.unmount();
    h.sessionIds.length = 0;
    const { container } = render(<ProfileChat />);
    expect(container.querySelector('[data-composer]').getAttribute('data-initial')).toBe('');
    expect(h.sessionIds.at(-1)).toBe('s-latest');
  });

  it('offers to continue the latest chat from a fresh thread and opens it there', () => {
    h.profile = { ...READY, bio: 'Keeps the knowledge base current.', latest_session: { kind: 'chat', id: 's-latest', first_user: 'Early check-outs', updated_at: 1 } };
    h.params = { id: 'doc', fresh: '1' };
    render(<ProfileChat />);
    expect(screen.getByText('Keeps the knowledge base current.')).toBeTruthy();
    expect(h.sessionIds.at(-1)).toBeNull();
    fireEvent.click(document.querySelector('[testid="thread-continue"]'));
    expect(h.sessionIds.at(-1)).toBe('s-latest');
  });

  it('resumes the latest session with an empty composer otherwise', () => {
    h.profile = LATEST;
    const { container } = render(<ProfileChat />);
    expect(container.querySelector('[data-composer]').getAttribute('data-initial')).toBe('');
    expect(h.sessionIds.at(-1)).toBe('s-latest');
  });
});


describe('Profile chat dead ends show a way out', () => {
  it('offers the way back to the inbox when the profile is gone', () => {
    h.profile = null;
    render(<ProfileChat />);
    expect(screen.getByText(EMPTY.missingProfile.title)).toBeTruthy();
    fireEvent.click(screen.getByText('Back to inbox'));
    expect(h.replace).toHaveBeenCalledWith('/');
  });

  it('sends an unpaired phone to pairing', () => {
    h.noEndpoint = true;
    try {
      render(<ProfileChat />);
      fireEvent.click(screen.getByText('Pair this phone'));
      expect(h.push).toHaveBeenCalledWith('/pair');
    } finally {
      h.noEndpoint = false;
    }
  });
});

describe('the composer light follows the header mark', () => {
  const light = () => document.querySelector('[data-composer]').getAttribute('data-light');

  it('is off at rest', () => {
    render(<ProfileChat />);
    expect(light()).toBe('');
  });

  it('travels while a turn runs, and is off again once the daemon stops answering', () => {
    h.params = { id: 'doc', sid: 's1' };
    h.turns = [{ at: 3, user: 'do a long research', assistant: '', tools: [] }];
    h.inFlight = true;
    render(<ProfileChat />);
    expect(light()).toBe('travel');
    cleanup();
    h.status = 'offline';
    render(<ProfileChat />);
    expect(light()).toBe('');
  });

  it('holds the warning light while a question or approval waits for this profile', () => {
    h.needs = true;
    render(<ProfileChat />);
    expect(light()).toBe('steady:warm');
  });

  it('is off for a paused profile, even with a turn in flight', () => {
    h.profile = { ...READY, paused: true };
    h.params = { id: 'doc', sid: 's1' };
    h.inFlight = true;
    render(<ProfileChat />);
    expect(light()).toBe('');
  });
});

describe('a turn still running when the chat is opened', () => {
  const stub = { at: 3, user: 'do a long research', assistant: '', tools: [] };

  it('follows it live, shows it as working with Stop, and never the dead "Still working" line', () => {
    h.params = { id: 'doc', sid: 's1' };
    h.turns = [stub];
    h.inFlight = true;
    h.followTurn = { req: 'follow:s1', user: stub.user, at: 3, assistant: '', reasoning: '', tools: [], pending: true };
    render(<ProfileChat />);
    expect(h.followProps).toMatchObject({ profile: 'doc', active: true, stub });
    expect(typeof h.followProps.onDone).toBe('function');
    expect(document.querySelector('[data-composer]').getAttribute('data-busy')).toBe('true');
    fireEvent.click(document.querySelector('[data-stop]'));
    expect(h.followCancel).toHaveBeenCalledTimes(1);
    expect(screen.queryByText('Still working…')).toBeNull();
  });

  it('leaves the composer free after following an answer that could not be saved', () => {
    h.params = { id: 'doc', sid: 's1' };
    h.turns = [{ ...stub, unfinished: true }];
    h.followTurn = { ...stub, req: 'follow:s1', assistant: 'Recovered answer', error: 'Not saved', pending: false };
    render(<ProfileChat />);
    expect(h.followProps.active).toBe(false);
    expect(h.followProps.stub).toEqual(h.turns[0]);
    expect(document.querySelector('[data-composer]').getAttribute('data-busy')).toBe('false');
  });

  it('does not follow a finished session, an interrupted turn or a turn this screen is streaming itself', () => {
    h.params = { id: 'doc', sid: 's1' };
    h.turns = [stub];
    render(<ProfileChat />);
    expect(h.followProps.active).toBe(false);
    cleanup();

    h.inFlight = true;
    h.turns = [{ ...stub, unfinished: true }];
    render(<ProfileChat />);
    expect(h.followProps.active).toBe(false);
    cleanup();

    h.turns = [stub];
    h.stream = { pendingTurn: { req: 'm-1', user: stub.user, pending: true, tools: [] }, isStreaming: true, cancel: vi.fn() };
    render(<ProfileChat />);
    expect(h.followProps.active).toBe(false);
    fireEvent.click(document.querySelector('[data-stop]'));
    expect(h.stream.cancel).toHaveBeenCalledTimes(1);
    expect(h.followCancel).not.toHaveBeenCalled();
  });

  it('takes over a turn whose own stream dropped while the daemon keeps running it, and waits while the daemon is down', () => {
    h.params = { id: 'doc', sid: 's1' };
    h.turns = [stub];
    h.inFlight = true;
    h.stream = { pendingTurn: { req: 'm-1', sessionId: 's1', user: stub.user, pending: false, error: 'connection closed before done', tools: [] }, isStreaming: false, cancel: vi.fn() };
    h.followTurn = { req: 'follow:s1', user: stub.user, at: 3, assistant: '', reasoning: '', tools: [], pending: true };
    render(<ProfileChat />);
    expect(h.followProps.active).toBe(true);
    expect(document.querySelector('[data-composer]').getAttribute('data-busy')).toBe('true');
    cleanup();

    h.status = 'offline';
    h.stream = { pendingTurn: null, isStreaming: false };
    render(<ProfileChat />);
    expect(h.followProps.active).toBe(false);
  });
});
