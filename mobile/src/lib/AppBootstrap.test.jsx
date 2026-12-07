import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render } from '@testing-library/react';

afterEach(cleanup);

const h = vi.hoisted(() => ({ endpointReady: false, bioOn: false, unlock: false, appStateListener: null, auths: 0, back: null }));

vi.mock('react-native', () => ({
  View: ({ children, accessibilityElementsHidden }) => React.createElement('div', { 'data-a11y-hidden': accessibilityElementsHidden ? 'yes' : undefined }, children),
  Text: ({ children }) => React.createElement('span', {}, children),
  Pressable: ({ children, onPress }) => React.createElement('button', { type: 'button', onClick: onPress }, children),
  StyleSheet: { absoluteFill: {} },
  BackHandler: {
    addEventListener: (_event, fn) => {
      h.back = fn;
      return { remove: () => { h.back = null; } };
    },
  },
  AppState: {
    addEventListener: (_event, fn) => {
      h.appStateListener = fn;
      return { remove: () => { h.appStateListener = null; } };
    },
  },
}));
vi.mock('expo-router', () => ({ useRouter: () => ({ replace: vi.fn() }), useSegments: () => ['index'] }));
vi.mock('../components/Fold', () => ({
  Fold: ({ shape, color, size }) => React.createElement('span', { 'data-shape': shape, 'data-color': color ?? '', 'data-size': size }),
}));
vi.mock('../components/Busy', () => ({
  Busy: ({ label, size }) => React.createElement('span', { 'data-busy': size }, label),
}));
vi.mock('../features/aln/backgroundTask', () => ({ ensureRegistered: async () => {} }));
vi.mock('./biometric', () => ({
  getBiometricPref: async () => h.bioOn,
  biometricCapabilities: async () => ({ hasHardware: true, enrolled: true, label: 'Face ID' }),
  authenticate: async () => { h.auths += 1; return h.unlock; },
}));
vi.mock('./EndpointContext', () => ({ useEndpoint: () => ({ ready: h.endpointReady, connections: [{ id: 'c1' }] }) }));
vi.mock('../theme/ThemeContext', () => ({
  useTheme: () => ({
    colors: { bg: '#fff', bgPane: '#fff', ink: '#000', ink2: '#333', ink3: '#666' },
    fonts: { mono: 'mono', sans: { regular: 'r', medium: 'm', semibold: 's' } },
    fontSizes: { xs: 11, md: 14, xxl: 28 },
  }),
}));

import { AppBootstrap } from './AppBootstrap';
import { getLockState, setLockState } from './lockState';

beforeEach(() => {
  h.endpointReady = false;
  h.bioOn = false;
  h.unlock = false;
  h.appStateListener = null;
  h.auths = 0;
  setLockState({ enabled: false, locked: false, covered: false });
});

const markOf = (container) => container.querySelector('[data-shape]');

describe('AppBootstrap brand mark', () => {
  it('waits with the ink Twin and its words while connecting, never a still mark beside a spinner', async () => {
    const { container, getByText } = render(<AppBootstrap><span>app</span></AppBootstrap>);
    await act(async () => {});
    expect(getByText('Connecting').getAttribute('data-busy')).toBe('64');
    expect(markOf(container)).toBeNull();
  });

  it('draws Twin on the biometric lock screen', async () => {
    h.endpointReady = true;
    h.bioOn = true;
    const { container, getByText } = render(<AppBootstrap><span>app</span></AppBootstrap>);
    await act(async () => {});
    expect(getByText('Locked')).toBeTruthy();
    expect(markOf(container).getAttribute('data-shape')).toBe('twin');
    expect(markOf(container).getAttribute('data-size')).toBe('72');
  });
});

describe('AppBootstrap lock after time away', () => {
  async function unlockedApp() {
    h.endpointReady = true;
    h.bioOn = true;
    h.unlock = true;
    const view = render(<AppBootstrap><span>app</span></AppBootstrap>);
    await act(async () => {});
    h.unlock = false;
    return view;
  }

  afterEach(() => vi.useRealTimers());

  it('locks again after six minutes in the background and keeps the app mounted under the lock', async () => {
    vi.useFakeTimers({ toFake: ['Date'] });
    const { getByText } = await unlockedApp();
    expect(getLockState().locked).toBe(false);
    await act(async () => h.appStateListener('background'));
    vi.setSystemTime(Date.now() + 6 * 60 * 1000);
    await act(async () => h.appStateListener('active'));
    expect(getLockState().locked).toBe(true);
    expect(h.auths).toBe(2);
    expect(getByText('Locked')).toBeTruthy();
    expect(getByText('app')).toBeTruthy();
  });

  it('covers the app while inactive and uncovers without asking after a short absence', async () => {
    vi.useFakeTimers({ toFake: ['Date'] });
    const { queryByText, container } = await unlockedApp();
    await act(async () => h.appStateListener('inactive'));
    expect(getLockState().covered).toBe(true);
    expect(container.querySelector('[data-shape]')).toBeTruthy();
    expect(queryByText('Locked')).toBeNull();
    vi.setSystemTime(Date.now() + 60 * 1000);
    await act(async () => h.appStateListener('active'));
    expect(getLockState()).toMatchObject({ locked: false, covered: false });
    expect(h.auths).toBe(1);
  });

  it('starts locking after five minutes once the lock is turned on in settings, without a restart', async () => {
    vi.useFakeTimers({ toFake: ['Date'] });
    h.endpointReady = true;
    render(<AppBootstrap><span>app</span></AppBootstrap>);
    await act(async () => {});
    expect(h.appStateListener).toBeNull();
    await act(async () => setLockState({ enabled: true }));
    await act(async () => h.appStateListener('background'));
    vi.setSystemTime(Date.now() + 6 * 60 * 1000);
    await act(async () => h.appStateListener('active'));
    expect(getLockState().locked).toBe(true);
    await act(async () => setLockState({ enabled: false, locked: false, covered: false }));
    expect(h.appStateListener).toBeNull();
  });

  it('swallows the back button and hides the app from screen readers while locked', async () => {
    vi.useFakeTimers({ toFake: ['Date'] });
    const { container } = await unlockedApp();
    expect(h.back).toBeNull();
    await act(async () => h.appStateListener('background'));
    vi.setSystemTime(Date.now() + 6 * 60 * 1000);
    await act(async () => h.appStateListener('active'));
    expect(h.back()).toBe(true);
    expect(container.querySelector('[data-a11y-hidden="yes"]').textContent).toContain('app');
  });

  it('leaves the app alone when the lock is off', async () => {
    h.endpointReady = true;
    render(<AppBootstrap><span>app</span></AppBootstrap>);
    await act(async () => {});
    expect(h.appStateListener).toBeNull();
  });
});
