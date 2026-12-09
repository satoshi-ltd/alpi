import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';

afterEach(cleanup);

const h = vi.hoisted(() => ({
  call: vi.fn(async () => ({})),
  summary: null,
  loading: false,
  refresh: vi.fn(async () => null),
  params: { id: 'conn_1' },
  endpoint: { id: 'phone-conn', deviceId: 'dev_me' },
  push: vi.fn(),
  replace: vi.fn(),
  toast: vi.fn(),
}));

vi.mock('react-native', () => {
  const View = ({ children, style, onLayout, ...p }) => React.createElement('div', p, children);
  const Text = ({ children, style, numberOfLines, ellipsizeMode, selectable, ...p }) => React.createElement('span', p, children);
  const Pressable = ({ children, onPress, onLongPress, style, hitSlop, android_ripple, accessibilityRole, accessibilityLabel, ...p }) =>
    React.createElement('button', { type: 'button', onClick: onPress, 'aria-label': accessibilityLabel, 'data-hit': hitSlop, 'data-w': typeof style === 'function' ? style({ pressed: false }).width : undefined, ...p }, children);
  return {
    View,
    Text,
    Pressable,
    ScrollView: ({ children, contentContainerStyle, keyboardShouldPersistTaps, refreshControl, ...p }) => React.createElement('div', p, children),
    RefreshControl: () => null,
    Share: { share: vi.fn(async () => ({})) },
    StyleSheet: { create: (s) => s },
    TextInput: ({ value, onChangeText, placeholder, style, ...p }) =>
      React.createElement('input', { value, placeholder, onChange: (e) => onChangeText?.(e.target.value) }),
  };
});

vi.mock('../src/components/Busy', () => ({
  Busy: ({ label, visible, fill }) => (visible === false ? React.createElement('div', { 'data-busy-slot': String(!!fill) }) : React.createElement('div', { 'data-busy': String(!!fill) }, label)),
}));
vi.mock('../src/components/Dot', () => ({ Dot: () => React.createElement('span', { 'data-dot': 'true' }) }));

vi.mock('../src/components/Toggle', () => ({
  Toggle: ({ on, label, onChange, disabled }) =>
    React.createElement('button', { type: 'button', 'aria-label': label, disabled, onClick: () => onChange?.(!on) }, on ? 'on' : 'off'),
}));

vi.mock('react-native-safe-area-context', () => ({
  SafeAreaView: ({ children }) => React.createElement('div', {}, children),
}));

vi.mock('expo-router', () => ({
  useRouter: () => ({ push: h.push, replace: h.replace, back: vi.fn(), canGoBack: () => true }),
  useLocalSearchParams: () => h.params,
  usePathname: () => '/connections',
  useFocusEffect: (fn) => { fn?.(); },
}));

vi.mock('../src/theme/ThemeContext', () => ({
  useTheme: () => ({
    colors: {
      bg: '#fff', bgPane: '#fff', bgInput: '#f1f3f5', line: '#eee', line2: '#ddd', selected: '#eaeaea',
      ink: '#000', ink2: '#333', ink3: '#666', ink4: '#999', accent: '#c90',
      danger: '#c00', dangerText: '#b00', warning: '#dd0', success: '#0a0',
    },
    fonts: { sans: { regular: 'r', medium: 'm', semibold: 's' }, mono: 'mono', monoMedium: 'monoMedium', monoSemibold: 'monoSemibold' },
    fontSizes: { xxs: 9, label: 10, xs: 11, sm: 12, md: 14, lg: 15, xl: 18, display: 28 },
    mobile: { tap: 44, inputH: 44, btnH: 48 },
  }),
}));

vi.mock('../src/components/AdminGuard', () => ({ AdminGuard: ({ children }) => children }));
vi.mock('../src/components/Button', () => ({ Button: ({ title, onPress }) => React.createElement('button', { type: 'button', onClick: onPress }, title) }));
vi.mock('../src/components/Icon', () => ({ Icon: ({ name }) => React.createElement('span', { 'data-icon': name }) }));
vi.mock('../src/components/ScreenHeader', () => ({ ScreenHeader: ({ title, right }) => React.createElement('h1', {}, title, right) }));
vi.mock('../src/components/SyncBar', () => ({ SyncBar: () => null }));
vi.mock('../src/components/TextPrompt', () => ({ TextPrompt: () => null }));
vi.mock('../src/components/Toast', () => ({ useToast: () => h.toast }));
vi.mock('../src/components/UsageChart', () => ({ UsageChart: () => React.createElement('div', { 'data-chart': 'true' }) }));
vi.mock('../src/components/ActionSheet', () => ({
  ActionSheet: ({ open, actions = [] }) =>
    open
      ? React.createElement('div', { 'data-sheet': 'add' }, actions.map((a) =>
          React.createElement('button', { key: a.id, type: 'button', onClick: a.onPress }, a.label)))
      : null,
}));
vi.mock('../src/components/Sheet', () => ({
  Sheet: ({ open, title, children, primaryAction }) =>
    open
      ? React.createElement('div', { 'data-sheet': title }, children,
          primaryAction ? React.createElement('button', { type: 'button', onClick: primaryAction.onPress, disabled: primaryAction.disabled }, primaryAction.label) : null)
      : null,
}));
vi.mock('../src/components/ConfirmDialog', () => ({
  Bold: ({ children }) => React.createElement('b', {}, children),
  Code: ({ children }) => React.createElement('code', {}, children),
  ConfirmDialog: ({ open, title, body, onConfirm }) =>
    open ? React.createElement('div', {}, React.createElement('p', { 'data-confirm-body': '' }, body), React.createElement('button', { type: 'button', 'data-confirm': title, onClick: onConfirm }, 'confirm')) : null,
}));
vi.mock('../src/hooks/useBack', () => ({ useBack: () => vi.fn() }));
vi.mock('../src/hooks/useDaemonData', () => ({
  useConnectionsSummary: () => ({ data: h.summary, loading: h.loading, error: h.summaryError ?? null, refresh: h.refresh }),
  useProfileSummaries: () => ({ data: { profiles: [{ name: 'doc' }, { name: 'abby' }] }, loading: false, refresh: vi.fn() }),
}));
vi.mock('../src/lib/EndpointContext', () => ({
  useEndpoint: () => ({ call: h.call, activeId: 'phone-conn', endpoint: h.endpoint }),
}));

import ConnectionsRoute from '../app/connections/index.jsx';
import ConnectionRoute from '../app/connections/[id].jsx';

const SUMMARY = {
  connections: [
    { id: 'host', label: 'Host', role: 'admin', status: 'active', profile_scope: [], devices: [], sessions: 12, last_seen: null, cost_14d: 1.5, tokens_14d: 100, usage_days: [] },
    {
      id: 'conn_1', label: 'Support', role: 'member', status: 'active', profile_scope: ['doc'], session_scope: 'connection',
      sessions: 3, last_seen: null, cost_14d: 0.42, tokens_14d: 100, usage_days: [{ iso: '2026-09-28', tokIn: 10, tokOut: 5, cost: 0.42 }],
      devices: [
        { id: 'dev_a', name: 'Pixel', client: 'mobile', app_version: '0.5.0', status: 'active', last_seen: null, provisioner: false, expired: false },
        { id: 'dev_b', name: 'server', client: 'web', app_version: '1.0', status: 'active', last_seen: null, provisioner: true, expired: false },
      ],
    },
    { id: 'conn_2', label: 'Off', role: 'admin', status: 'disabled', profile_scope: [], devices: [], sessions: 0, last_seen: null, cost_14d: 0, tokens_14d: 0, usage_days: [] },
  ],
};

beforeEach(() => {
  h.call.mockClear().mockResolvedValue({ ok: true });
  h.refresh.mockClear();
  h.push.mockClear();
  h.replace.mockClear();
  h.summary = SUMMARY;
  h.loading = false;
  h.params = { id: 'conn_1' };
  h.endpoint = { id: 'phone-conn', deviceId: 'dev_me' };
});

describe('connections list', () => {
  it('lists paired connections led by the profiles they reach, then role and devices, and the host apart', () => {
    const { container } = render(<ConnectionsRoute />);
    expect(screen.getByText('Support')).toBeTruthy();
    const access = container.querySelector('[testID="connection-access"]');
    expect(access.textContent).toBe('doc');
    expect(access.querySelector('[data-shape]')).toBeTruthy();
    expect(screen.getByText('member · 2 devices · seen never')).toBeTruthy();
    expect(screen.getByText('disabled')).toBeTruthy();
    expect(screen.getByText('Local host')).toBeTruthy();
    expect(screen.getByText('12 sessions · seen never')).toBeTruthy();
    const host = screen.getByText('Local host');
    const first = screen.getByText('Support');
    expect(Boolean(host.compareDocumentPosition(first) & Node.DOCUMENT_POSITION_FOLLOWING)).toBe(true);
  });

  it('opens a connection on press', () => {
    render(<ConnectionsRoute />);
    fireEvent.click(screen.getByText('Support'));
    expect(h.push).toHaveBeenCalledWith('/connections/conn_1');
  });

  it('creates a connection from the sheet and hands its grant to the pairing sheet', async () => {
    h.call.mockImplementation(async (method) =>
      method === 'host.connections.create'
        ? { connection_id: 'conn_9', pairing_id: 'pair_1', pairing_token: 'tok', pairing_status: 'pending', label: 'Web', role: 'member', endpoints: [{ url: 'ws://10.0.0.2:49200', label: 'lan' }] }
        : { status: 'pending' });
    render(<ConnectionsRoute />);
    fireEvent.click(screen.getByText('New'));
    fireEvent.click(screen.getByLabelText('Include @doc'));
    fireEvent.click(screen.getByText('Sessions private per device'));
    const input = document.querySelector('input');
    fireEvent.change(input, { target: { value: 'Web' } });
    fireEvent.click(screen.getByText('Create + pair'));
    await waitFor(() => expect(h.call).toHaveBeenCalledWith('host.connections.create', {
      label: 'Web', role: 'member', profiles: ['doc'], session_scope: 'device',
    }));
    await waitFor(() => expect(screen.getByText(/alpi:\/\/device\?url=ws%3A%2F%2F10\.0\.0\.2%3A49200/)).toBeTruthy());
    expect(h.refresh).toHaveBeenCalled();
  });

  it('picks the pairing route with the picker dot and puts it in the link', async () => {
    h.call.mockImplementation(async (method) =>
      method === 'host.connections.create'
        ? { connection_id: 'conn_9', pairing_id: 'pair_1', pairing_token: 'tok', pairing_status: 'pending', label: 'Web', role: 'member', endpoints: [{ url: 'ws://10.0.0.2:49200', label: 'lan' }, { url: 'wss://atlas.example.com', label: 'public' }] }
        : { status: 'pending' });
    render(<ConnectionsRoute />);
    fireEvent.click(screen.getByText('New'));
    fireEvent.change(document.querySelector('input'), { target: { value: 'Web' } });
    fireEvent.click(screen.getByText('Create + pair'));
    await waitFor(() => expect(screen.getByLabelText('public')).toBeTruthy());
    const dotIn = (name) => !!screen.getByLabelText(name).querySelector('[data-dot]');
    await waitFor(() => expect(dotIn('lan')).toBe(true));
    fireEvent.click(screen.getByLabelText('public'));
    expect(dotIn('public')).toBe(true);
    expect(dotIn('lan')).toBe(false);
    expect(screen.getByText(/url=wss%3A%2F%2Fatlas\.example\.com/)).toBeTruthy();
  });

  it('marks the chosen role with the picker dot, like every other single choice', () => {
    render(<ConnectionsRoute />);
    fireEvent.click(screen.getByText('New'));
    const dotIn = (name) => !!screen.getByLabelText(name).querySelector('[data-dot]');
    expect(dotIn('Member')).toBe(true);
    expect(dotIn('Admin')).toBe(false);
    fireEvent.click(screen.getByLabelText('Admin'));
    expect(dotIn('Admin')).toBe(true);
    expect(dotIn('Member')).toBe(false);
  });

  it('says the admin role is full control of the machine', () => {
    render(<ConnectionsRoute />);
    fireEvent.click(screen.getByText('New'));
    expect(screen.getByText('full control: can run commands where alpi runs')).toBeTruthy();
  });
});

describe('connection detail', () => {
  it('shows devices with their flags and this phone marked', () => {
    h.params = { id: 'conn_1' };
    render(<ConnectionRoute />);
    expect(screen.getByText('Pixel')).toBeTruthy();
    expect(screen.getByText('web · 1.0 · never · provisioner')).toBeTruthy();
    expect(screen.getByText('per connection')).toBeTruthy();
    expect(document.querySelector('[data-chart]')).toBeTruthy();
  });

  it('draws the Profiles row as the marks of the profiles in scope and speaks their names', () => {
    const { container } = render(<ConnectionRoute />);
    const access = container.querySelector('[testID="connection-access"]');
    expect(access.textContent).toBe('doc');
    expect(access.querySelector('[data-shape]')).toBeTruthy();
    expect(screen.getByLabelText('Profiles, doc, blank = all')).toBeTruthy();
  });

  it('draws the revoke control as a 44 pt button with no extra hit slop', () => {
    render(<ConnectionRoute />);
    const button = screen.getByLabelText('Revoke Pixel');
    expect(button.getAttribute('data-w')).toBe('44');
    expect(button.getAttribute('data-hit')).toBe('0');
  });

  it('warns that promoting gives the connection full control of the machine', () => {
    render(<ConnectionRoute />);
    fireEvent.click(screen.getByText('Role'));
    expect(document.querySelector('[data-confirm-body]').textContent).toMatch(/full control of the computer alpi runs on/);
  });

  it('revokes a device after the typed confirmation', async () => {
    render(<ConnectionRoute />);
    fireEvent.click(screen.getByLabelText('Revoke Pixel'));
    fireEvent.click(screen.getByText('confirm'));
    await waitFor(() => expect(h.call).toHaveBeenCalledWith('host.connections.revoke_device', { connection_id: 'conn_1', device_id: 'dev_a' }));
    expect(h.refresh).toHaveBeenCalled();
  });

  it('flips the session scope through update', async () => {
    render(<ConnectionRoute />);
    fireEvent.click(screen.getByText('Session scope'));
    fireEvent.click(screen.getByText('confirm'));
    await waitFor(() => expect(h.call).toHaveBeenCalledWith('host.connections.update', { connection_id: 'conn_1', session_scope: 'device' }));
  });

  it('disables another connection from its switch', async () => {
    render(<ConnectionRoute />);
    fireEvent.click(screen.getByLabelText('Enabled'));
    await waitFor(() => expect(h.call).toHaveBeenCalledWith('host.connections.set_status', { connection_id: 'conn_1', status: 'disabled' }));
  });

  it('asks for a typed confirmation before disabling the connection this phone is paired through', async () => {
    h.endpoint = { id: 'phone-conn', connectionId: 'conn_1', deviceId: 'dev_me' };
    render(<ConnectionRoute />);
    expect(screen.getByText('this phone goes offline with it · an admin elsewhere must re-enable it')).toBeTruthy();
    fireEvent.click(screen.getByLabelText('Enabled'));
    expect(h.call).not.toHaveBeenCalledWith('host.connections.set_status', expect.anything());
    fireEvent.click(screen.getByText('confirm'));
    await waitFor(() => expect(h.call).toHaveBeenCalledWith('host.connections.set_status', { connection_id: 'conn_1', status: 'disabled' }));
  });

  it('marks this phone by the device id the daemon issued, not by the daemon identity', () => {
    h.endpoint = { id: 'phone-conn', deviceId: 'dev_a', ownDeviceId: 'dev_b' };
    render(<ConnectionRoute />);
    expect(screen.getByText('this phone')).toBeTruthy();
    expect(screen.getByText('this phone goes offline with it · an admin elsewhere must re-enable it')).toBeTruthy();
  });

  it('recognises this phone by the daemon connection id, not the local endpoint id', () => {
    h.endpoint = { id: 'conn_1', deviceId: 'dev_me' };
    render(<ConnectionRoute />);
    expect(screen.queryByText('this phone goes offline with it · an admin elsewhere must re-enable it')).toBeNull();
  });

  it('mints a provisioning grant from the add-device sheet', async () => {
    h.call.mockImplementation(async (method) =>
      method === 'host.connections.add_device'
        ? { connection_id: 'conn_1', pairing_id: 'pair_2', pairing_token: 'tok2', pairing_status: 'pending', label: 'Support', url: 'ws://h:1' }
        : { status: 'pending' });
    render(<ConnectionRoute />);
    fireEvent.click(screen.getByText('+ Add device'));
    fireEvent.click(screen.getByText('Provisioning link'));
    await waitFor(() => expect(h.call).toHaveBeenCalledWith('host.connections.add_device', { connection_id: 'conn_1', provisioner: true }));
    await waitFor(() => expect(screen.getByText(/pairing_token=tok2/)).toBeTruthy());
  });

  it('deletes the connection and returns to the list', async () => {
    render(<ConnectionRoute />);
    fireEvent.click(screen.getByText('Delete connection'));
    fireEvent.click(screen.getByText('confirm'));
    await waitFor(() => expect(h.call).toHaveBeenCalledWith('host.connections.delete', { connection_id: 'conn_1' }));
    await waitFor(() => expect(h.replace).toHaveBeenCalledWith('/connections'));
  });

  it('keeps the host row read-only', () => {
    h.params = { id: 'host' };
    render(<ConnectionRoute />);
    expect(screen.getByText('Local host')).toBeTruthy();
    expect(screen.queryByText('+ Add device')).toBeNull();
    expect(screen.queryByText('Delete connection')).toBeNull();
  });
});

describe('connections page waiting on the daemon', () => {
  beforeEach(() => { vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'Date'] }); });
  afterEach(() => { vi.useRealTimers(); });
  const tick = (ms) => act(() => { vi.advanceTimersByTime(ms); });

  it('shows the ink Twin with what it waits for after 300 ms and holds it 400 ms after the answer', () => {
    h.summary = null;
    h.loading = true;
    const view = render(<ConnectionsRoute />);
    expect(screen.queryByText('Reaching the daemon')).toBeNull();
    tick(300);
    expect(screen.getByText('Reaching the daemon').dataset.busy).toBe('true');
    h.summary = SUMMARY;
    h.loading = false;
    view.rerender(<ConnectionsRoute />);
    expect(screen.getByText('Reaching the daemon')).toBeTruthy();
    expect(screen.queryByText('Support')).toBeNull();
    tick(400);
    expect(screen.queryByText('Reaching the daemon')).toBeNull();
    expect(screen.getByText('Support')).toBeTruthy();
  });

  it('never flashes the wait when the daemon answers inside the delay', () => {
    h.summary = null;
    h.loading = true;
    const view = render(<ConnectionsRoute />);
    tick(100);
    h.summary = SUMMARY;
    h.loading = false;
    view.rerender(<ConnectionsRoute />);
    expect(screen.getByText('Support')).toBeTruthy();
    tick(1000);
    expect(screen.queryByText('Reaching the daemon')).toBeNull();
  });
});


describe('connection detail for a deleted connection', () => {
  it('offers the way back to the inbox once the summary has loaded without it', () => {
    h.params = { id: 'conn_gone' };
    render(<ConnectionRoute />);
    expect(screen.getByText('Connection not found')).toBeTruthy();
    fireEvent.click(screen.getByText('Back to inbox'));
    expect(h.replace).toHaveBeenCalledWith('/');
  });
});


describe('connection detail when the summary failed to load', () => {
  it('offers Retry rather than saying the connection was deleted', () => {
    h.params = { id: 'conn_gone' };
    const saved = h.summaryError;
    h.summaryError = { message: 'request timed out after 15000ms' };
    try {
      render(<ConnectionRoute />);
      expect(screen.queryByText('Connection not found')).toBeNull();
      fireEvent.click(screen.getByText('Retry'));
      expect(h.refresh).toHaveBeenCalled();
    } finally {
      h.summaryError = saved;
    }
  });
});

describe('connection access ends', () => {
  const now = Math.floor(Date.now() / 1000);
  const WITH_ENDS = {
    connections: [
      { ...SUMMARY.connections[0], expires_at: null, expired: false },
      { ...SUMMARY.connections[1], expires_at: now + 8 * 86400, expired: false },
      { ...SUMMARY.connections[2], id: 'conn_3', label: 'Audit', status: 'active', role: 'member', expires_at: now - 60, expired: true },
    ],
  };

  beforeEach(() => {
    h.summary = WITH_ENDS;
  });

  it('adds the end to the list and marks an ended connection', () => {
    render(<ConnectionsRoute />);
    expect(screen.getByText(/^member · 2 devices · seen never · ends in \d+ days$/)).toBeTruthy();
    expect(screen.getByText('ended')).toBeTruthy();
    expect(screen.getByText(/· ended \d+ \w{3}$/)).toBeTruthy();
  });

  it('sends the chosen end when it creates a connection', async () => {
    h.call.mockImplementation(async (method) =>
      method === 'host.connections.create'
        ? { connection_id: 'conn_9', pairing_id: 'pair_1', pairing_token: 'tok', pairing_status: 'pending', label: 'Guest', role: 'member', endpoints: [{ url: 'ws://10.0.0.2:49200', label: 'lan' }] }
        : { status: 'pending' });
    render(<ConnectionsRoute />);
    fireEvent.click(screen.getByText('New'));
    fireEvent.change(document.querySelector('input'), { target: { value: 'Guest' } });
    fireEvent.click(screen.getByLabelText(/^Access ends in 7 days/));
    expect(screen.getByText(/every device stops then, sessions and spend stay/)).toBeTruthy();
    fireEvent.click(screen.getByText('Create + pair'));
    await waitFor(() => expect(h.call).toHaveBeenCalledWith('host.connections.create', expect.objectContaining({ label: 'Guest', expires_at: expect.any(Number) })));
    const sent = h.call.mock.calls.find(([method]) => method === 'host.connections.create')[1].expires_at;
    expect(new Date(sent * 1000).getHours()).toBe(23);
  });

  it('sends no end to a daemon that does not know it', async () => {
    h.summary = SUMMARY;
    render(<ConnectionsRoute />);
    fireEvent.click(screen.getByText('New'));
    expect(screen.queryByLabelText(/^Access ends/)).toBeNull();
  });

  it('shows the end on the connection page and changes it from the picker', async () => {
    render(<ConnectionRoute />);
    expect(screen.getByText('Access ends')).toBeTruthy();
    fireEvent.click(screen.getByText('Access ends'));
    fireEvent.click(screen.getByLabelText('In 30 days'));
    await waitFor(() => expect(h.call).toHaveBeenCalledWith('host.connections.update', { connection_id: 'conn_1', expires_at: expect.any(Number) }));
  });

  it('brings an ended connection back by removing its end', async () => {
    h.params = { id: 'conn_3' };
    render(<ConnectionRoute />);
    expect(screen.getByText(/bring every device back/)).toBeTruthy();
    fireEvent.click(screen.getByText('Access ends'));
    fireEvent.click(screen.getByLabelText('Never'));
    await waitFor(() => expect(h.call).toHaveBeenCalledWith('host.connections.update', { connection_id: 'conn_3', expires_at: null }));
  });

  it('leaves the row out for a daemon that does not know the end', () => {
    h.summary = SUMMARY;
    render(<ConnectionRoute />);
    expect(screen.queryByText('Access ends')).toBeNull();
  });
});

describe('connection access ends · edge cases', () => {
  it('trusts the daemon when it says a connection has ended', () => {
    const now = Math.floor(Date.now() / 1000);
    h.summary = { connections: [{ ...SUMMARY.connections[1], expires_at: now + 3 * 86400, expired: true }] };
    render(<ConnectionsRoute />);
    expect(screen.getByText(/· ended \d+ \w{3}$/)).toBeTruthy();
  });

  it('sends nothing when Never is picked for a connection without an end', async () => {
    h.summary = { connections: [{ ...SUMMARY.connections[1], expires_at: null, expired: false }] };
    render(<ConnectionRoute />);
    fireEvent.click(screen.getByText('Access ends'));
    fireEvent.click(screen.getByLabelText('Never'));
    await new Promise((r) => setTimeout(r, 0));
    expect(h.call.mock.calls.some(([method]) => method === 'host.connections.update')).toBe(false);
  });
});
