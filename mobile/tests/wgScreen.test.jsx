import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';

afterEach(cleanup);

const h = vi.hoisted(() => ({
  dismiss: vi.fn(),
  push: vi.fn(),
  replace: vi.fn(),
  back: vi.fn(),
  call: vi.fn(async () => ({})),
  refreshWgs: vi.fn(async () => {}),
  refreshTranscript: vi.fn(async () => {}),
  refreshTasks: vi.fn(async () => {}),
  canAdmin: true,
  status: 'online',
  wg: null,
  tasks: null,
  tasksError: null,
  foreign: false,
  endpoint: { id: 'c1', name: 'casa', url: 'http://casa' },
  flat: (style) => {
    const resolved = typeof style === 'function' ? style({ pressed: false }) : style;
    return [resolved].flat(Infinity).filter(Boolean).reduce((acc, s) => ({ ...acc, ...s }), {});
  },
}));

vi.mock('../src/features/sheets/ConnectionSheet', () => ({ ConnectionSheet: () => null }));
vi.mock('react-native', () => {
  const View = ({ children, style, accessibilityLabel, ...p }) =>
    React.createElement(
      'div',
      { ...p, ...(accessibilityLabel ? { 'aria-label': accessibilityLabel } : {}) },
      children,
    );
  const Text = ({ children, style, numberOfLines, ...p }) =>
    React.createElement('span', { ...p, 'data-style': JSON.stringify(h.flat(style)) }, children);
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
    Platform: { OS: 'ios', select: (s) => s?.ios ?? s?.default },
    AppState: { addEventListener: () => ({ remove: () => {} }), currentState: 'active' },
    Dimensions: { get: () => ({ height: 852, width: 393 }), addEventListener: () => ({ remove: () => {} }) },
    Keyboard: { addListener: () => ({ remove: () => {} }), dismiss: h.dismiss },
    StyleSheet: { create: (s) => s, absoluteFill: {} },
    Modal: ({ children, visible }) => (visible ? React.createElement('div', { 'data-modal': 'open' }, children) : null),
    useWindowDimensions: () => ({ width: 393, height: 852 }),
  };
});

vi.mock('expo-router', () => ({
  usePathname: () => '/wg/alpha',
  useRouter: () => ({ push: h.push, back: h.back, replace: h.replace, canGoBack: () => true }),
  useLocalSearchParams: () => ({ id: 'alpha' }),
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

vi.mock('../src/components/ActionSheet', () => ({
  ActionSheet: ({ open, title, actions = [] }) =>
    open
      ? React.createElement(
          'div',
          { 'data-sheet': title },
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
vi.mock('../src/components/Diamond', () => ({ Diamond: () => React.createElement('span', { 'data-diamond': 'true' }) }));
vi.mock('../src/components/Fold', () => ({ Fold: ({ shape, color, size, outlined }) => React.createElement('span', { 'data-shape': shape ?? 'diamond', 'data-color': color, 'data-size': size, 'data-outlined': String(!!outlined) }) }));
vi.mock('../src/components/Dot', () => ({ Dot: () => React.createElement('span', { 'data-dot': 'true' }) }));
vi.mock('../src/components/Icon', () => ({ Icon: ({ name }) => React.createElement('span', { 'data-icon': name }) }));
vi.mock('../src/components/Meter', () => ({
  Meter: ({ label, value, tail, pct }) =>
    React.createElement('div', { 'data-meter': label, 'data-pct': String(pct) }, `${value}${tail ?? ''}`),
}));
vi.mock('../src/components/Toast', () => ({ useToast: () => vi.fn() }));

vi.mock('../src/features/chat/Bubble', () => ({ WorkgroupMessage: () => null }));
vi.mock('../src/features/chat/ChatSkeleton', () => ({ ChatSkeleton: () => React.createElement('div', { 'data-skeleton': 'wg' }) }));
vi.mock('../src/features/chat/Composer', () => ({
  Composer: ({ disabled, placeholder, onResume }) =>
    React.createElement('div', { 'data-composer': placeholder, 'data-disabled': String(!!disabled), 'data-resume': String(!!onResume) }),
}));
vi.mock('../src/features/chat/MarkerCard', () => ({ MarkerCard: () => null }));
vi.mock('../src/features/chat/MessageActionsSheet', () => ({ MessageActionsSheet: () => null }));
vi.mock('../src/features/chat/PipelineStrip', () => ({
  PipelineStrip: (props) => { h.strip = props; return null; },
}));
vi.mock('../src/features/chat/SoundWave', () => ({ SoundWave: () => null }));
vi.mock('../src/features/sheets/TasksSheet', () => ({ TasksSheet: () => null }));
vi.mock('../src/features/aln/deeplink', () => ({ isForeignConnection: () => h.foreign }));

vi.mock('../src/hooks/useActiveRole', () => ({ useCanAdminEarly: () => h.canAdmin }));
vi.mock('../src/hooks/useDaemonData', () => ({
  useProfileSummaries: () => ({ data: { profiles: h.profiles ?? [] }, loading: false, refresh: vi.fn() }),
  useWorkgroups: () => ({
    data: { workgroups: h.wg ? [h.wg] : [] },
    loading: false,
    refresh: h.refreshWgs,
  }),
  useWorkgroupMembers: () => ({ data: { members: [] }, loading: false, refresh: vi.fn() }),
  useWorkgroupTasks: () => ({ data: h.tasks, loading: false, error: h.tasksError, refresh: h.refreshTasks }),
  useWorkgroupTranscript: () => ({ data: { posts: [] }, loading: false, refresh: h.refreshTranscript }),
}));
vi.mock('../src/hooks/useDebouncedCallback', () => ({ useDebouncedCallback: (fn) => fn }));
vi.mock('../src/hooks/useEvents', () => ({ useEventEffect: () => {} }));
vi.mock('../src/lib/EndpointContext', () => ({
  useEndpoint: () => ({
    endpoint: h.endpoint,
    activeId: 'c1',
    call: h.call,
    probeState: new Map([['c1', h.status]]),
  }),
}));
vi.mock('../src/lib/readAloud', () => ({ enqueueReadAloud: vi.fn() }));

import { DAEMON_STATUS_BANNERS } from '../src/components/DaemonBanner';
import { EMPTY } from '../../common/emptyCopy.mjs';
import WorkgroupChat from '../app/wg/[id].jsx';
import { PaneContext } from '../src/nav/PaneContext';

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

function sheet() {
  return document.querySelector('[data-sheet]');
}

function action(id) {
  return document.querySelector(`[data-action="${id}"]`);
}

function openMenu() {
  fireEvent.click(screen.getByLabelText('More'));
}

function fontOf(text) {
  return JSON.parse(screen.getByText(text).getAttribute('data-style')).fontFamily;
}

beforeEach(() => {
  h.push.mockClear();
  h.call.mockClear().mockResolvedValue({});
  h.refreshWgs.mockClear();
  h.refreshTranscript.mockClear();
  h.refreshTasks.mockClear();
  h.canAdmin = true;
  h.status = 'online';
  h.wg = { ...WG };
  h.tasks = null;
  h.tasksError = null;
  h.foreign = false;
  h.endpoint = { id: 'c1', name: 'casa', url: 'http://casa' };
});

describe('Workgroup header menu', () => {
  it('opens a sheet instead of navigating to settings', () => {
    render(<WorkgroupChat />);
    expect(sheet()).toBeNull();
    openMenu();
    expect(sheet()).toBeTruthy();
    expect(h.push).not.toHaveBeenCalled();
  });

  it('titles the sheet with the bare workgroup name, a hash belongs to phases', () => {
    render(<WorkgroupChat />);
    openMenu();
    expect(sheet().getAttribute('data-sheet')).toBe('alpha');
  });

  it('closes the composer keyboard before the menu sheet opens over it', () => {
    render(<WorkgroupChat />);
    h.dismiss.mockClear();
    openMenu();
    expect(h.dismiss).toHaveBeenCalled();
  });

  it('carries the workgroup actions with the workgroup noun', () => {
    render(<WorkgroupChat />);
    openMenu();
    expect([...document.querySelectorAll('[data-action]')].map((el) => el.textContent)).toEqual([
      'Workgroup settings',
      'Pause workgroup',
      'Auto-read replies',
      'Refresh thread',
    ]);
  });

  it('keeps the settings route as the deep destination', () => {
    render(<WorkgroupChat />);
    openMenu();
    fireEvent.click(action('settings'));
    expect(h.push).toHaveBeenCalledWith('/wg/alpha/settings');
  });

  it('offers Resume once paused, matching the banner copy', () => {
    h.wg = { ...WG, paused: true };
    render(<WorkgroupChat />);
    expect(screen.getByText(/New messages won't fire\./)).toBeTruthy();
    openMenu();
    expect(action('pause').textContent).toBe('Resume workgroup');
    fireEvent.click(action('pause'));
    expect(h.call).toHaveBeenCalledWith('host.workgroup.action', {
      profile: 'doc',
      wg_id: 'alpha',
      action: 'resume',
    });
  });

  it('pauses through the same action RPC the settings screen uses', () => {
    render(<WorkgroupChat />);
    openMenu();
    fireEvent.click(action('pause'));
    expect(h.call).toHaveBeenCalledWith('host.workgroup.action', {
      profile: 'doc',
      wg_id: 'alpha',
      action: 'pause',
    });
  });

  it('hides pause from a member — only the hub can pause', () => {
    h.wg = { ...WG, is_hub: false };
    render(<WorkgroupChat />);
    openMenu();
    expect(action('pause')).toBeNull();
    expect(action('settings')).toBeTruthy();
  });

  it('toggles auto-read through the workgroup update RPC and shows its state', () => {
    h.wg = { ...WG, auto_read: true };
    render(<WorkgroupChat />);
    openMenu();
    expect(action('auto-read').getAttribute('data-value')).toBe('true');
    fireEvent.click(action('auto-read'));
    expect(h.call).toHaveBeenCalledWith('host.workgroup.update', {
      profile: 'doc',
      wg_id: 'alpha',
      auto_read: false,
    });
  });

  it('refreshes the thread without navigating', () => {
    render(<WorkgroupChat />);
    openMenu();
    fireEvent.click(action('refresh'));
    expect(h.refreshTranscript).toHaveBeenCalled();
    expect(h.refreshTasks).toHaveBeenCalled();
    expect(h.push).not.toHaveBeenCalled();
  });
});

describe('Workgroup budget meter', () => {
  it('draws a proportional bar in the details the phone header opens when a budget is set', () => {
    h.wg = { ...WG, budget_usd: 4, spent_usd: 3 };
    render(<WorkgroupChat />);
    fireEvent.click(screen.getByLabelText('alpha, workgroup details'));
    const meter = document.querySelector('[data-meter="Workgroup budget"]');
    expect(meter.getAttribute('data-pct')).toBe('0.75');
    expect(meter.textContent).toBe('$3.00/$4.00');
  });

  it('stays absent when no budget is set', () => {
    render(<WorkgroupChat />);
    expect(document.querySelector('[data-meter="Workgroup budget"]')).toBeNull();
  });

  it('stays absent on a zero cap', () => {
    h.wg = { ...WG, budget_usd: 0, spent_usd: 0 };
    render(<WorkgroupChat />);
    expect(document.querySelector('[data-meter="Workgroup budget"]')).toBeNull();
  });
});

describe('Workgroup header status', () => {
  it('names the owner of the running phase in the Status row of the header details', () => {
    h.wg = { ...WG, pipeline_status: 'running', pipeline_phase: 'translate', phase_map: { translate: { owner: '@lingua' } } };
    render(<WorkgroupChat />);
    fireEvent.click(screen.getByLabelText('alpha, workgroup details'));
    expect(screen.getByText('Working · translate · @lingua')).toBeTruthy();
  });

  it('lights the header honeycomb in the colour of the profile that owns the running phase', () => {
    h.profiles = [{ name: 'Lingua', accent: '#9b5ad9' }];
    h.wg = { ...WG, pipeline_status: 'running', pipeline_phase: 'translate', phase_map: { translate: { owner: '@lingua' } } };
    render(<WorkgroupChat />);
    const marks = [...document.querySelectorAll('[data-shape="honeycomb"]')];
    h.profiles = null;
    expect(marks.length).toBeGreaterThan(0);
    expect(marks[0].getAttribute('data-color')).toBe('#9b5ad9');
  });

  it('names who a blocked phase waits on', () => {
    h.wg = { ...WG, pipeline_status: 'blocked', pipeline_phase: 'approval', phase_map: { approval: { owner: 'yuri' } } };
    render(<WorkgroupChat />);
    fireEvent.click(screen.getByLabelText('alpha, workgroup details'));
    expect(screen.getByText('Needs you · approval · @yuri')).toBeTruthy();
  });

  it('says nothing at rest', () => {
    render(<WorkgroupChat />);
    expect(screen.queryByText(/Working|Needs you/)).toBeNull();
  });
});

describe('Workgroup header layout', () => {
  function metaRow() {
    return document.querySelector('[data-scroll="horizontal"]');
  }

  it('scrolls hub, members and budget on two panes while the menu stays outside the row', () => {
    h.wg = { ...WG, budget_usd: 4, spent_usd: 3, members: 3 };
    render(<PaneContext.Provider value={{ twoPane: true, side: 'detail' }}><WorkgroupChat /></PaneContext.Provider>);
    expect(metaRow().textContent).toMatch('@doc · 3 members');
    expect(metaRow().querySelector('[data-meter="Workgroup budget"]')).toBeTruthy();
    expect(metaRow().querySelector('[aria-label="More"]')).toBeNull();
  });

  it('keeps the menu hit-testable in both pane modes', () => {
    for (const twoPane of [false, true]) {
      const view = render(
        <PaneContext.Provider value={{ twoPane, side: 'detail' }}>
          <WorkgroupChat />
        </PaneContext.Provider>,
      );
      expect(document.querySelector('[data-scroll="horizontal"] [aria-label="More"]')).toBeNull();
      openMenu();
      expect(sheet()).toBeTruthy();
      view.unmount();
    }
  });
});

describe('Workgroup daemon health', () => {
  it('shows an offline banner in the detail pane and refuses the send', () => {
    h.status = 'offline';
    render(<WorkgroupChat />);
    expect(document.querySelector('[data-banner="danger"]').textContent).toMatch(/Daemon unreachable/);
    expect(document.querySelector('[data-composer]').getAttribute('data-disabled')).toBe('true');
  });

  it('shows a disabled-connection banner and refuses the send', () => {
    h.status = 'disabled';
    render(<WorkgroupChat />);
    expect(document.querySelector('[data-banner="warning"]').textContent).toMatch(/disabled by host/);
    expect(document.querySelector('[data-composer]').getAttribute('data-disabled')).toBe('true');
  });

  it('shows an auth-failed banner and refuses the send', () => {
    h.status = 'auth-failed';
    render(<WorkgroupChat />);
    expect(document.querySelector('[data-banner="danger"]').textContent).toMatch(/Token rejected/);
    expect(document.querySelector('[data-composer]').getAttribute('data-disabled')).toBe('true');
  });

  it('refuses the send while paused', () => {
    h.wg = { ...WG, paused: true };
    render(<WorkgroupChat />);
    expect(document.querySelector('[data-composer]').getAttribute('data-disabled')).toBe('true');
  });

  it('leaves a healthy daemon bannerless with a live composer', () => {
    render(<WorkgroupChat />);
    expect(document.querySelector('[data-banner]')).toBeNull();
    expect(document.querySelector('[data-composer]').getAttribute('data-disabled')).toBe('false');
  });

  it('explains every down status with the shared mapping copy', () => {
    for (const [status, entry] of Object.entries(DAEMON_STATUS_BANNERS)) {
      h.status = status;
      const view = render(<WorkgroupChat />);
      const banner = document.querySelector('[data-banner]');
      expect(banner.getAttribute('data-banner'), status).toBe(entry.kind);
      expect(banner.textContent, status).toContain(entry.message);
      expect(document.querySelector('[data-composer]').getAttribute('data-disabled'), status).toBe('true');
      view.unmount();
    }
  });
});

describe('Workgroup task-state staleness', () => {
  it('warns that the phase strip and the blocked banner may be out of date', () => {
    h.tasksError = new Error('timeout');
    render(<WorkgroupChat />);
    const banner = document.querySelector('[data-banner="warning"]');
    expect(banner.textContent).toMatch(/Workgroup state unavailable\./);
    expect(banner.textContent).toMatch(/The daemon did not answer, so the phase strip and the blocked banner may be out of date\./);
  });

  it('keeps a stale blocked banner on screen rather than dropping it', () => {
    h.tasksError = new Error('timeout');
    h.tasks = { blocked: { slug: 'qa', reason: 'blocked qa · red gate' }, pipeline_run: null };
    render(<WorkgroupChat />);
    expect(screen.getByText(/Workgroup state unavailable\./)).toBeTruthy();
    expect(screen.getByText(/red gate/)).toBeTruthy();
  });

  it('resumes from the paused banner with the same call as the menu', () => {
    h.wg = { ...WG, paused: true };
    render(<WorkgroupChat />);
    fireEvent.click(document.querySelector('[data-banner="warning"] [data-banner-action="Resume"]'));
    expect(h.call).toHaveBeenCalledWith('host.workgroup.action', { profile: 'doc', wg_id: 'alpha', action: 'resume' });
  });

  it('keeps Resume in the banner only while the composer stays disabled', () => {
    h.wg = { ...WG, paused: true };
    render(<WorkgroupChat />);
    expect(document.querySelectorAll('[data-banner-action="Resume"]')).toHaveLength(1);
    const composer = document.querySelector('[data-composer]');
    expect(composer.getAttribute('data-disabled')).toBe('true');
    expect(composer.getAttribute('data-resume')).toBe('false');
  });

  it('orders the warning above the blocked and paused banners, as desktop orders them', () => {
    h.tasksError = new Error('timeout');
    h.tasks = { blocked: { slug: 'qa', reason: 'blocked qa · red gate' }, pipeline_run: null };
    h.wg = { ...WG, paused: true };
    render(<WorkgroupChat />);
    const stale = screen.getByText(/Workgroup state unavailable\./);
    const blocked = screen.getByText(/red gate/);
    const paused = screen.getByText(/New messages won't fire\./);
    expect(stale.compareDocumentPosition(blocked) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(blocked.compareDocumentPosition(paused) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it('stays silent once the task state answers', () => {
    h.tasks = { blocked: null, pipeline_run: null };
    render(<WorkgroupChat />);
    expect(document.querySelector('[data-banner="warning"]')).toBeNull();
    expect(screen.queryByText(/Workgroup state unavailable/)).toBeNull();
  });
});

describe('Workgroup dead-end screens', () => {
  const FOREIGN = EMPTY.foreignConnection.hint;
  const UNPAIRED = EMPTY.unpaired.hint;

  function unfamilied(container) {
    return [...container.querySelectorAll('span')]
      .filter((el) => el.textContent.trim())
      .filter((el) => !JSON.parse(el.getAttribute('data-style') ?? '{}').fontFamily)
      .map((el) => el.textContent.trim());
  }

  it('renders the foreign-connection notice in the app sans face, not the system font', () => {
    h.foreign = true;
    render(<WorkgroupChat />);
    expect(fontOf(FOREIGN)).toBe('r');
    expect(screen.getByText('Switch connection')).toBeTruthy();
  });

  it('sends an unpaired phone to pairing', () => {
    h.endpoint = null;
    render(<WorkgroupChat />);
    expect(fontOf(UNPAIRED)).toBe('r');
    fireEvent.click(screen.getByText('Pair this phone'));
    expect(h.push).toHaveBeenCalledWith('/pair');
  });

  it('offers the way back to the inbox when the workgroup is gone', () => {
    h.wg = null;
    render(<WorkgroupChat />);
    expect(screen.getByText(EMPTY.missingWorkgroup.title)).toBeTruthy();
    fireEvent.click(screen.getByText('Back to inbox'));
    expect(h.replace).toHaveBeenCalledWith('/');
  });

  it('leaves no copy on either dead end outside the text-size scale', () => {
    h.foreign = true;
    const { container } = render(<WorkgroupChat />);
    expect(unfamilied(container)).toEqual([]);
    cleanup();
    h.foreign = false;
    h.endpoint = null;
    expect(unfamilied(render(<WorkgroupChat />).container)).toEqual([]);
  });
});

describe('Workgroup header phase button', () => {
  it('shows the live phase, who works it and the strip count', () => {
    h.wg = { ...WG, phase_map: { build: { owner: 'pixel' }, qa: { owner: 'lens' } } };
    h.tasks = {
      active: { slug: 'qa', title: 'audit', opened_seq: 9, assignees: ['lens', 'lingua'] },
      closed: [],
      blocked: null,
      pipeline_run: { pipeline: 'setup', status: 'running', phases: [{ slug: 'build', state: 'completed', seq: 5 }, { slug: 'qa', state: 'current', seq: 9 }] },
    };
    render(<WorkgroupChat />);
    const button = screen.getByLabelText('#qa · @lingua · 1 of 2');
    expect(button.textContent).toContain('1 of 2');
    expect(button.querySelector('[data-shape="round"]')).toBeTruthy();
  });
});

describe('Workgroup header between phases', () => {
  it('keeps the strip count when no phase is live', () => {
    h.wg = { ...WG, phase_map: { build: { owner: 'pixel' }, qa: { owner: 'lens' } } };
    h.tasks = {
      active: null,
      closed: [],
      blocked: null,
      pipeline_run: { pipeline: 'setup', status: 'between', phases: [{ slug: 'build', state: 'completed', seq: 5 }, { slug: 'qa', state: 'pending', seq: null }] },
    };
    render(<WorkgroupChat />);
    expect(screen.getByLabelText('pipeline · 1 of 2').textContent).toContain('1 of 2');
  });
});

describe('Workgroup pipeline strip before the run state', () => {
  const PIPELINES = { setup: ['build', 'qa'] };

  it('hands the strip the chain the row already carries while the run state is on its way', () => {
    h.wg = { ...WG, pipelines: PIPELINES, launch_pipeline: 'setup', phase_map: { build: { owner: 'pixel' } }, pipeline_status: 'running', pipeline_mode: true };
    h.tasks = null;
    render(<WorkgroupChat />);
    expect(h.strip).toMatchObject({ run: null, pending: true, mode: true, status: 'running', pipelines: PIPELINES, launch: 'setup', phaseMap: { build: { owner: 'pixel' } } });
    cleanup();
    h.wg = { ...WG, pipelines: PIPELINES, launch_pipeline: 'setup' };
    render(<WorkgroupChat />);
    expect(h.strip.status).toBe(null);
    expect(h.strip.mode).toBe(false);
  });

  it('stops waiting once the run state arrives or fails', () => {
    h.wg = { ...WG, pipelines: PIPELINES, launch_pipeline: 'setup' };
    h.tasks = { active: null, closed: [], blocked: null, pipeline_run: null };
    render(<WorkgroupChat />);
    expect(h.strip.pending).toBe(false);
    cleanup();
    h.tasks = null;
    h.tasksError = new Error('timeout');
    render(<WorkgroupChat />);
    expect(h.strip.pending).toBe(false);
  });
});
