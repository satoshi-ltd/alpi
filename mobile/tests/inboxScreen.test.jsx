import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, act } from '@testing-library/react';

afterEach(cleanup);

const h = vi.hoisted(() => ({
  push: vi.fn(),
  replace: vi.fn(),
  refresh: vi.fn(async () => {}),
  toggleProfile: vi.fn(),
  toast: vi.fn(),
  items: [],
  pinnedProfiles: [],
  role: 'admin',
  endpoint: { id: 'c1', name: 'casa', url: 'ws://casa:49200' },
  pathname: '/',
  status: 'online',
  unread: 0,
  edges: [],
  list: null,
  activity: { supported: false, states: new Map(), needsYouCount: 0, refresh: async () => {} },
}));

vi.mock('react-native', () => {
  const View = ({ children, style, accessibilityLabel, ...p }) =>
    React.createElement('div', { ...p, ...(accessibilityLabel ? { 'aria-label': accessibilityLabel } : {}) }, children);
  const Text = ({ children, style, numberOfLines, ...p }) => React.createElement('span', p, children);
  const Pressable = ({ children, style, onPress, onLongPress, android_ripple, hitSlop, accessibilityLabel, ...p }) =>
    React.createElement(
      'button',
      { type: 'button', onClick: onPress, onContextMenu: onLongPress, 'aria-label': accessibilityLabel, ...p },
      typeof children === 'function' ? children({ pressed: false }) : children,
    );
  const TextInput = ({ value, onChangeText, accessibilityLabel }) =>
    React.createElement('input', {
      value,
      onChange: (e) => onChangeText?.(e.target.value),
      'aria-label': accessibilityLabel,
    });
  const SectionList = (props) => {
    h.list = props;
    const { sections = [], renderItem, renderSectionHeader, keyExtractor, ListEmptyComponent, ListFooterComponent } = props;
    const el = (c) => (typeof c === 'function' ? React.createElement(c) : c);
    const rows = sections.flatMap((section) => [
      React.createElement('div', { key: `h-${section.key}` }, renderSectionHeader?.({ section })),
      ...section.data.map((item, index) =>
        React.createElement(
          'div',
          { key: keyExtractor(item, index), 'data-item': keyExtractor(item, index) },
          renderItem({ item, index, section }),
        )),
    ]);
    return React.createElement(
      'div',
      { 'data-testid': 'list' },
      rows.length ? rows : el(ListEmptyComponent),
      el(ListFooterComponent),
    );
  };
  return {
    View,
    Text,
    Pressable,
    TextInput,
    SectionList,
    RefreshControl: () => null,
    Keyboard: { addListener: () => ({ remove: () => {} }), dismiss: () => {} },
    StyleSheet: { create: (s) => s },
    useWindowDimensions: () => ({ width: 390, height: 844, fontScale: 1 }),
  };
});

vi.mock('expo-router', () => ({
  useRouter: () => ({ push: h.push, replace: h.replace }),
  usePathname: () => h.pathname,
  useFocusEffect: (cb) => React.useEffect(() => cb(), [cb]),
}));

vi.mock('react-native-safe-area-context', () => ({
  SafeAreaView: ({ children, edges }) => {
    h.edges = edges ?? [];
    return React.createElement('div', {}, children);
  },
}));

vi.mock('expo-constants', () => ({ default: { expoConfig: { version: '0.3.1' } } }));

vi.mock('react-native-gesture-handler', () => ({
  GestureDetector: ({ children }) => React.createElement('div', { 'data-gesture': 'true' }, children),
}));

vi.mock('../src/theme/ThemeContext', () => ({
  useTheme: () => ({
    colors: {
      bg: '#fff', bgPane: '#fff', bgInput: '#f1f3f5', line: '#eee', line2: '#ddd',
      selected: '#eaeaea', hover: '#f4f4f4',
      ink: '#000', ink2: '#333', ink3: '#666', ink4: '#999', accent: '#c90', danger: '#c00',
    },
    fonts: {
      sans: { regular: 'r', medium: 'm', semibold: 's', bold: 'b' },
      mono: 'mono', monoMedium: 'monoMedium', monoSemibold: 'monoSemibold',
    },
    fontSizes: { xxs: 9, xs: 11, sm: 12, md: 14, lg: 15 },
    alpha: { muted: 0.55 },
    mobile: { inputH: 44 },
  }),
}));

vi.mock('../src/components/ActionSheet', () => ({
  ActionSheet: ({ open, title, actions = [] }) =>
    open
      ? React.createElement(
          'div',
          { 'data-sheet': title },
          actions.map((a) =>
            React.createElement(
              'button',
              { key: a.id, type: 'button', onClick: a.onPress },
              React.createElement('span', { key: 'icon' }, a.icon),
              a.label,
            )),
        )
      : null,
}));
vi.mock('../src/components/Banner', () => ({
  Banner: ({ kind, children, action, onAction }) =>
    React.createElement(
      'div',
      { 'data-banner': kind },
      children,
      action
        ? React.createElement('button', { type: 'button', 'data-banner-action': action, onClick: onAction })
        : null,
    ),
}));
vi.mock('../src/components/Icon', () => ({ Icon: ({ name }) => React.createElement('span', { 'data-icon': name }) }));
vi.mock('../src/components/Fold', () => ({ Fold: ({ size }) => React.createElement('span', { 'data-mark': 'fold', 'data-size': size }) }));
vi.mock('../src/components/Glyph', () => ({ Glyph: ({ offline }) => React.createElement('span', { 'data-glyph': 'true', 'data-offline': String(!!offline) }) }));
vi.mock('../src/components/Dot', () => ({ Dot: () => React.createElement('span', { 'data-dot': 'true' }) }));
vi.mock('../src/features/inbox/ConnHeader', () => ({
  ConnHeader: ({ name, host, onBellPress, onGearPress }) =>
    React.createElement(
      'div',
      { 'data-conn': name, 'data-host': host },
      onBellPress ? React.createElement('button', { type: 'button', 'aria-label': 'Header bell' }) : null,
      onGearPress ? React.createElement('button', { type: 'button', 'aria-label': 'Header gear' }) : null,
    ),
}));
vi.mock('../src/features/inbox/InboxSkeleton', () => ({
  InboxSkeleton: () => React.createElement('div', { 'data-testid': 'skeleton' }),
}));
vi.mock('../src/features/inbox/Pip', () => ({ Pip: ({ kind }) => React.createElement('span', { 'data-pip': kind }) }));
vi.mock('../src/features/sheets/ConnectionSheet', () => ({ ConnectionSheet: () => null }));
vi.mock('../src/features/sheets/CreateProfileSheet', () => ({
  CreateProfileSheet: ({ open }) => (open ? React.createElement('div', { 'data-create': 'profile' }) : null),
}));
vi.mock('../src/features/sheets/CreateWorkgroupSheet', () => ({
  CreateWorkgroupSheet: ({ open }) => (open ? React.createElement('div', { 'data-create': 'workgroup' }) : null),
}));
vi.mock('../src/features/shell/HomePane', () => ({ HomePane: ({ empty }) => React.createElement('div', { 'data-home': 'true', 'data-empty': String(!!empty) }) }));

vi.mock('../src/components/Toast', () => ({ useToast: () => h.toast }));
vi.mock('../src/hooks/useDebouncedCallback', () => ({ useDebouncedCallback: (fn) => fn }));
vi.mock('../src/hooks/useEvents', () => ({
  useEventEffect: (kinds, fn) => { h.inboxEvent = (ev) => { if (kinds.includes(ev.event)) fn(ev); }; },
}));
vi.mock('../src/hooks/useInbox', () => ({
  useInbox: () => ({ items: h.items, loading: !!h.loading, refresh: h.refresh, invalidate: h.invalidate }),
}));
vi.mock('../src/hooks/useActivity', async (importOriginal) => ({
  ...(await importOriginal()),
  useActivity: () => h.activity,
}));
vi.mock('../src/features/inbox/RowState', async (importOriginal) => ({
  ...(await importOriginal()),
  RowState: ({ state, phases }) => React.createElement('span', { 'data-state': state }, phases ?? state),
}));
vi.mock('../src/hooks/useUnifiedOutputs', () => ({
  useUnifiedOutputs: () => ({ rows: Array.from({ length: h.unread }, (_, i) => ({ id: `o${i}` })) }),
}));
vi.mock('../src/lib/EndpointContext', () => ({
  useEndpoint: () => ({ endpoint: h.endpoint, probeState: new Map([['c1', h.status]]), activeRole: h.role }),
}));
vi.mock('../src/lib/pins', () => ({
  usePins: () => ({
    isProfilePinned: (name) => h.pinnedProfiles.includes(name),
    isWorkgroupPinned: () => false,
    toggleProfile: h.toggleProfile,
    toggleWorkgroup: () => {},
  }),
}));
import { DAEMON_STATUS_BANNERS } from '../src/components/DaemonBanner';
import { space } from '../src/theme/tokens';
import { PaneContext } from '../src/nav/PaneContext';
import { _resetLaunchRestore } from '../src/features/shell/launchRestore';
import Index from '../app/index.jsx';

const ITEMS = [
  { kind: 'profile', id: 'doc', name: 'doc', label: 'doc', preview: 'hi', ts: '2m' },
  { kind: 'profile', id: 'agora', name: 'agora', label: 'agora', preview: 'ok', ts: '5m' },
  { kind: 'workgroup', id: 'alpha', profile: 'doc', name: 'alpha', label: 'alpha', preview: 'go', ts: '1h' },
];

function row(label) {
  return screen.getByText(label).closest('button');
}

function header(label) {
  return screen.getByText(label).closest('div');
}

beforeEach(() => {
  _resetLaunchRestore();
  h.items = ITEMS;
  h.pinnedProfiles = [];
  h.role = 'admin';
  h.endpoint = { id: 'c1', name: 'casa', url: 'ws://casa:49200' };
  h.pathname = '/';
  h.status = 'online';
  h.unread = 0;
  h.edges = [];
  h.list = null;
  h.push.mockClear();
  h.replace.mockClear();
  h.toggleProfile.mockClear();
  h.toast.mockClear();
});

function settingsEntry() {
  return screen.getByLabelText('Settings');
}

function bellEntry(unread = 0) {
  return screen.getByLabelText(unread > 0 ? `Notifications · ${unread} unread` : 'Notifications');
}

describe('Inbox screen launch', () => {
  it('lands on the roster and opens no chat, unlike the two-pane sidebar', () => {
    h.items = ITEMS;
    render(<Index />);
    expect(screen.getByText('doc')).toBeTruthy();
    expect(h.replace).not.toHaveBeenCalled();
    expect(h.push).not.toHaveBeenCalled();
  });
});

describe('Inbox screen footer', () => {
  it('carries Settings then notifications and no version', () => {
    render(<Index />);
    expect(settingsEntry().compareDocumentPosition(bellEntry()) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.queryByText('v0.3.1')).toBeNull();
  });

  it('leaves the header with the connection and the search toggle alone', () => {
    render(<Index />);
    expect(screen.queryByLabelText('Header bell')).toBeNull();
    expect(screen.queryByLabelText('Header gear')).toBeNull();
    expect(document.querySelector('[data-conn="casa"]')).toBeTruthy();
  });

  it('opens settings as the route the tablet already uses', () => {
    render(<Index />);
    fireEvent.click(settingsEntry());
    expect(h.push).toHaveBeenCalledWith('/settings');
  });

  it('sends the bell to the /outputs route, keeping its own back affordance', () => {
    h.unread = 3;
    render(<Index />);
    fireEvent.click(bellEntry(3));
    expect(h.push).toHaveBeenCalledWith('/outputs');
    expect(h.replace).not.toHaveBeenCalled();
    expect(document.querySelector('[data-sheet]')).toBeNull();
  });

  it('gives a member Settings but no bell', () => {
    h.role = 'member';
    h.unread = 2;
    render(<Index />);
    expect(settingsEntry()).toBeTruthy();
    expect(screen.queryByLabelText('Notifications')).toBeNull();
    expect(screen.queryByLabelText('Notifications · 2 unread')).toBeNull();
  });
});

describe('Inbox screen footer seating', () => {
  it('takes the bottom safe-area inset on the container, so the footer clears the gesture bar', () => {
    render(<Index />);
    expect(h.edges).toContain('bottom');
    expect(h.edges).toContain('top');
  });

  it('sits below the list in flow and pads the scroll by a gutter, so the last row stays reachable', () => {
    render(<Index />);
    const list = screen.getByTestId('list');
    expect(list.compareDocumentPosition(settingsEntry()) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(h.list.contentContainerStyle.paddingBottom).toBe(space.s9);
  });
});

describe('Inbox screen creation', () => {
  it('floats no compose button — creation lives on the headings', () => {
    render(<Index />);
    expect(screen.queryByLabelText('Compose')).toBeNull();
  });

  it('gives an admin a + on the profiles and workgroups headings only', () => {
    h.pinnedProfiles = ['doc'];
    render(<Index />);
    expect(header('Profiles').querySelector('[aria-label="New profile"]')).toBeTruthy();
    expect(header('Workgroups').querySelector('[aria-label="New workgroup"]')).toBeTruthy();
    expect(screen.queryByText('Pinned')).toBeNull();
  });

  it('gives a non-admin no + at all', () => {
    h.role = 'member';
    render(<Index />);
    expect(screen.queryByLabelText('New profile')).toBeNull();
    expect(screen.queryByLabelText('New workgroup')).toBeNull();
  });

  it('opens the create sheet from each + and never navigates to a create route', () => {
    render(<Index />);
    fireEvent.click(screen.getByLabelText('New profile'));
    expect(document.querySelector('[data-create="profile"]')).toBeTruthy();

    fireEvent.click(screen.getByLabelText('New workgroup'));
    expect(document.querySelector('[data-create="workgroup"]')).toBeTruthy();
    expect(document.querySelector('[data-create="profile"]')).toBeNull();

    expect(h.push).not.toHaveBeenCalled();
  });

  it('creates the first workgroup on a daemon that has none', () => {
    h.items = ITEMS.filter((it) => it.kind === 'profile');
    render(<Index />);
    expect(screen.queryByText('alpha')).toBeNull();
    fireEvent.click(screen.getByLabelText('New workgroup'));
    expect(document.querySelector('[data-create="workgroup"]')).toBeTruthy();
  });

  it('keeps both + reachable when every row is a pinned tile', () => {
    h.items = ITEMS.filter((it) => it.kind === 'profile');
    h.pinnedProfiles = ['doc', 'agora'];
    render(<Index />);
    expect(header('Profiles')).toBeTruthy();
    fireEvent.click(screen.getByLabelText('New profile'));
    expect(document.querySelector('[data-create="profile"]')).toBeTruthy();
    fireEvent.click(screen.getByLabelText('New workgroup'));
    expect(document.querySelector('[data-create="workgroup"]')).toBeTruthy();
  });

  it('offers the first profile as the one action of the first-run page on a daemon with nothing at all', () => {
    h.items = [];
    render(<Index />);
    expect(screen.getByText('No profiles or workgroups yet')).toBeTruthy();
    expect(document.querySelector('[data-mark="fold"]').getAttribute('data-size')).toBe('72');
    expect(screen.queryByLabelText('New workgroup')).toBeNull();
    expect(screen.getAllByLabelText('New profile')).toHaveLength(1);
    fireEvent.click(screen.getByLabelText('New profile'));
    expect(document.querySelector('[data-create="profile"]')).toBeTruthy();
  });

  it('leaves a non-admin the empty verdict with no + to press', () => {
    h.items = [];
    h.role = 'member';
    render(<Index />);
    expect(screen.getByText('Nothing shared with this device yet')).toBeTruthy();
    expect(screen.getByText('member · nothing shared yet')).toBeTruthy();
    expect(screen.queryByLabelText('New profile')).toBeNull();
    expect(screen.queryByLabelText('New workgroup')).toBeNull();
  });

  it('tells the fold detail pane the roster is empty, and only then', () => {
    const fold = (ui) => React.createElement(PaneContext.Provider, { value: { twoPane: true, side: 'detail', sidebarOpen: true, toggleSidebar() {} } }, ui);
    h.items = [];
    render(fold(<Index />));
    expect(document.querySelector('[data-home]').dataset.empty).toBe('true');
    cleanup();
    h.items = [{ kind: 'profile', id: 'alpi', name: 'alpi', label: 'alpi', preview: '' }];
    render(fold(<Index />));
    expect(document.querySelector('[data-home]').dataset.empty).toBe('false');
  });

  it('holds the skeleton, not the empty page, when the active connection changes to one still loading', () => {
    const fold = (ui) => React.createElement(PaneContext.Provider, { value: { twoPane: true, side: 'detail', sidebarOpen: true, toggleSidebar() {} } }, ui);
    h.items = [];
    h.loading = false;
    const view = render(fold(<Index />));
    expect(document.querySelector('[data-home]').dataset.empty).toBe('true');
    h.endpoint = { id: 'c2', name: 'work', url: 'ws://work:49200' };
    h.loading = true;
    view.rerender(fold(<Index />));
    expect(document.querySelector('[data-home]').dataset.empty).toBe('false');
    h.loading = false;
    view.rerender(fold(<Index />));
    expect(document.querySelector('[data-home]').dataset.empty).toBe('true');
    h.loading = true;
    view.rerender(fold(<Index />));
    expect(document.querySelector('[data-home]').dataset.empty).toBe('true');
    h.loading = false;
    h.endpoint = { id: 'c1', name: 'casa', url: 'ws://casa:49200' };
  });

  it('does not call the roster empty while the daemon is down, a load failed or nothing is paired', () => {
    const fold = (ui) => React.createElement(PaneContext.Provider, { value: { twoPane: true, side: 'detail', sidebarOpen: true, toggleSidebar() {} } }, ui);
    h.items = [];
    h.status = 'offline';
    render(fold(<Index />));
    expect(document.querySelector('[data-home]').dataset.empty).toBe('false');
    h.status = 'online';
  });

  it('mounts no create sheet for a non-admin', () => {
    h.role = 'member';
    render(<Index />);
    expect(document.querySelector('[data-create]')).toBeNull();
  });

  it('offers no + while the role probe is still out', () => {
    h.role = null;
    render(<Index />);
    expect(screen.queryByLabelText('New profile')).toBeNull();
    expect(screen.queryByLabelText('New workgroup')).toBeNull();
    expect(document.querySelector('[data-create]')).toBeNull();
  });

  it('takes back an open create form when the daemon demotes the device, and says why', () => {
    const { rerender } = render(<Index />);
    fireEvent.click(screen.getByLabelText('New workgroup'));
    expect(document.querySelector('[data-create="workgroup"]')).toBeTruthy();

    h.role = 'member';
    rerender(<Index />);
    expect(document.querySelector('[data-create]')).toBeNull();
    expect(h.toast).toHaveBeenCalledWith(expect.objectContaining({ title: 'Admin only' }));
  });
});

describe('Inbox screen rows', () => {
  it('wraps no row in a swipe container — long-press owns row actions', () => {
    const { container } = render(<Index />);
    expect(container.querySelector('[data-gesture]')).toBeNull();
    expect(row('doc').parentElement.getAttribute('data-item')).toBe('profile:doc');
  });

  it('keeps long-press opening the context sheet with Pin', () => {
    render(<Index />);
    fireEvent.contextMenu(row('doc'));
    expect(document.querySelector('[data-sheet]').getAttribute('data-sheet')).toBe('@doc');
    expect(screen.getByText('Pin').querySelector('[data-icon="pin"]')).toBeTruthy();
    fireEvent.click(screen.getByText('Pin'));
    expect(h.toggleProfile).toHaveBeenCalledWith('doc');
  });

  it('offers Unpin from the context sheet of a pinned row', () => {
    h.pinnedProfiles = ['doc'];
    render(<Index />);
    fireEvent.contextMenu(row('doc'));
    expect(screen.getByText('Unpin')).toBeTruthy();
    expect(screen.queryByText('Pin')).toBeNull();
  });

  it('opens the row it was tapped on', () => {
    render(<Index />);
    fireEvent.click(row('doc'));
    expect(h.push).toHaveBeenCalledWith('/chat/doc');
    fireEvent.click(row('alpha'));
    expect(h.push).toHaveBeenCalledWith('/wg/alpha');
  });
});

const WITH_HISTORY = ITEMS.map((it, i) => ({ ...it, sortKey: 300 - i }));

describe('Inbox screen arrival', () => {
  it('holds the roster on launch, however recent the last chat is', () => {
    h.items = WITH_HISTORY;
    render(<Index />);
    expect(h.push).not.toHaveBeenCalled();
    expect(h.replace).not.toHaveBeenCalled();
    expect(row('agora')).toBeTruthy();
  });

  it('opens only what the user taps, however the roster refreshes after', () => {
    h.items = WITH_HISTORY;
    const { rerender } = render(<Index />);

    fireEvent.click(row('agora'));
    h.pathname = '/chat/agora';
    expect(h.push).toHaveBeenCalledWith('/chat/agora');

    h.items = WITH_HISTORY.map((it) => ({ ...it, sortKey: it.sortKey + 100 }));
    rerender(<Index />);
    expect(h.push).toHaveBeenCalledTimes(1);
  });
});

describe('Inbox screen connection identity', () => {
  it('shows a legacy ip/port connection as its address instead of claiming it is unpaired', () => {
    h.endpoint = { id: 'c1', name: 'casa', ip: '100.99.29.84', port: 49200 };
    render(<Index />);
    expect(document.querySelector('[data-conn]').getAttribute('data-host')).toBe('ws://100.99.29.84:49200');
  });

  it('says not paired only when there is no connection at all', () => {
    h.endpoint = null;
    render(<Index />);
    expect(document.querySelector('[data-conn]').getAttribute('data-host')).toBe('not paired');
  });
});

describe('Inbox screen daemon health', () => {
  it('explains a rejected token instead of leaving the roster silent', () => {
    h.status = 'auth-failed';
    render(<Index />);
    const banner = document.querySelector('[data-banner]');
    expect(banner.getAttribute('data-banner')).toBe('danger');
    expect(banner.textContent).toContain(DAEMON_STATUS_BANNERS['auth-failed'].message);
  });

  it('explains every down status with the shared mapping copy', () => {
    for (const [status, entry] of Object.entries(DAEMON_STATUS_BANNERS)) {
      h.status = status;
      const view = render(<Index />);
      const banner = document.querySelector('[data-banner]');
      expect(banner.getAttribute('data-banner'), status).toBe(entry.kind);
      expect(banner.textContent, status).toContain(entry.message);
      view.unmount();
    }
  });

  it('keeps the offline retry wired to the roster refresh', () => {
    h.status = 'offline';
    render(<Index />);
    h.refresh.mockClear();
    fireEvent.click(document.querySelector('[data-banner-action="Retry"]'));
    expect(h.refresh).toHaveBeenCalled();
  });

  it('stays silent on a healthy daemon and while unpaired', () => {
    render(<Index />);
    expect(document.querySelector('[data-banner]')).toBeNull();
    cleanup();
    h.endpoint = null;
    h.status = 'offline';
    render(<Index />);
    expect(document.querySelector('[data-banner]')).toBeNull();
  });
});

describe('Inbox screen activity', () => {
  const on = (states, needsYouCount = 0) => ({ supported: true, states: new Map(states), needsYouCount, refresh: async () => {} });

  afterEach(() => {
    h.activity = { supported: false, states: new Map(), needsYouCount: 0, refresh: async () => {} };
  });

  it('shows each row its state and the footer what needs the user', () => {
    h.items = ITEMS;
    h.activity = on([['profile:doc', { state: 'needs-you' }], ['workgroup:alpha', { state: 'working', phases: '1/3' }]], 1);
    const { container } = render(<Index />);
    expect(container.querySelector('[data-state="needs-you"]')).toBeTruthy();
    expect(container.querySelector('[data-state="working"]').textContent).toBe('1/3');
    fireEvent.click(screen.getByLabelText('Activity · 1 need you'));
    expect(h.push).toHaveBeenCalledWith('/activity');
  });

  it('keeps the rows idle and the entry out of the footer on an older daemon', () => {
    h.items = ITEMS;
    const { container } = render(<Index />);
    expect(container.querySelector('[data-state]')).toBeNull();
    expect(screen.queryByLabelText(/^Activity/)).toBeNull();
  });
});

describe('phone roster while the daemon is away', () => {
  it('unfolds every roster object and folds them back when it answers', () => {
    h.status = 'offline';
    const { rerender } = render(<Index />);
    const glyphs = [...document.querySelectorAll('[data-glyph]')];
    expect(glyphs.length).toBeGreaterThan(0);
    expect(glyphs.every((g) => g.getAttribute('data-offline') === 'true')).toBe(true);
    h.status = 'online';
    rerender(<Index />);
    expect(document.querySelector('[data-offline="true"]')).toBeNull();
  });
});


describe('Inbox screen catches up after missed events', () => {
  it('invalidates the roster on a stream reconnect and on a blocked workgroup, not on unrelated events', async () => {
    h.invalidate = vi.fn(async () => {});
    render(<Index />);
    await act(async () => { h.inboxEvent({ event: 'stream.connected', data: {} }); });
    await act(async () => { h.inboxEvent({ event: 'wg.blocked', data: { wg_id: 'alpha' } }); });
    await act(async () => { h.inboxEvent({ event: 'memory_changed', data: {} }); });
    expect(h.invalidate).toHaveBeenCalledTimes(2);
  });
});

describe('Inbox screen on focus', () => {
  it('asks for a visit read, which a pending probe or data two seconds old answers', () => {
    h.refresh.mockClear();
    render(<Index />);
    expect(h.refresh).toHaveBeenCalledWith({ profiles: 'visit', workgroups: 'visit' });
    expect(h.refresh.mock.calls.every((c) => c[0]?.profiles === 'visit')).toBe(true);
  });
});
