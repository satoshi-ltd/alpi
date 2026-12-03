import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render } from '@testing-library/react';

afterEach(cleanup);

const h = vi.hoisted(() => ({
  window: { width: 393, height: 852 },
  pathname: '/',
  options: [],
  screens: {},
  mounts: 0,
  reduceMotion: false,
  toast: vi.fn(),
  authFailed: null,
}));

vi.mock('../src/lib/reduceMotion', () => ({ useReduceMotion: () => h.reduceMotion }));

vi.mock('react-native', () => ({
  View: ({ children }) => React.createElement('div', {}, children),
  Platform: { OS: 'ios', select: (sel) => sel?.ios ?? sel?.default },
  Keyboard: { addListener: () => ({ remove: () => {} }), dismiss: () => {} },
  StyleSheet: { create: (s) => s },
  BackHandler: { addEventListener: () => ({ remove: () => {} }) },
  useWindowDimensions: () => h.window,
}));

vi.mock('expo-router', () => ({
  usePathname: () => h.pathname,
  useRouter: () => ({ push: vi.fn(), back: vi.fn(), replace: vi.fn() }),
  Stack: Object.assign(({ screenOptions, children }) => {
    h.options.push(screenOptions);
    React.useEffect(() => {
      h.mounts += 1;
    }, []);
    return React.createElement('div', { 'data-testid': 'stack' }, children);
  }, {
    Screen: ({ name, options }) => {
      h.screens[name] = options;
      return null;
    },
  }),
}));

vi.mock('expo-font', () => ({ useFonts: () => [true] }));
vi.mock('expo-splash-screen', () => ({
  preventAutoHideAsync: vi.fn(async () => {}),
  hideAsync: vi.fn(async () => {}),
}));
vi.mock('expo-status-bar', () => ({ StatusBar: () => React.createElement('span', {}) }));
vi.mock('@expo-google-fonts/geist', () => ({
  Geist_400Regular: 'g400', Geist_500Medium: 'g500', Geist_600SemiBold: 'g600', Geist_700Bold: 'g700',
}));
vi.mock('@expo-google-fonts/inter', () => ({
  Geist_400Regular: 'i400', Geist_500Medium: 'i500', Geist_600SemiBold: 'i600', Geist_700Bold: 'i700',
}));
vi.mock('@expo-google-fonts/jetbrains-mono', () => ({
  GeistMono_400Regular: 'j400', GeistMono_500Medium: 'j500', GeistMono_600SemiBold: 'j600',
}));
vi.mock('react-native-gesture-handler', () => ({
  GestureHandlerRootView: ({ children }) => React.createElement('div', {}, children),
}));
vi.mock('react-native-safe-area-context', () => ({
  SafeAreaProvider: ({ children }) => React.createElement('div', {}, children),
}));

vi.mock('../src/theme/ThemeContext', () => ({
  ThemeProvider: ({ children }) => React.createElement('div', {}, children),
  useTheme: () => ({ mode: 'light', colors: { bg: '#fff', bgPane: '#fff', line: '#eee', ink2: '#333' } }),
}));
vi.mock('../src/components/ConfirmProvider', () => ({ ConfirmProvider: ({ children }) => React.createElement('div', {}, children) }));
vi.mock('../src/components/Toast', () => ({
  ToastProvider: ({ children }) => React.createElement('div', {}, children),
  useToast: () => h.toast,
}));
vi.mock('../src/features/approval/ApprovalSheet', () => ({ ApprovalSheet: () => React.createElement('i', { 'data-testid': 'approval' }) }));
vi.mock('../src/components/StepBack', () => ({
  StepBackProvider: ({ children }) => React.createElement('div', { 'data-testid': 'step-provider' }, children),
  StepBackSurface: ({ children }) => React.createElement('div', { 'data-testid': 'step-surface' }, children),
}));
vi.mock('../src/features/clarification/ClarificationSheet', () => ({ ClarificationSheet: () => null }));
vi.mock('../src/features/aln/deeplink', () => ({ useNotificationTapRouter: () => {} }));
vi.mock('../src/features/handoff/HandoffLayer', () => ({ HandoffLayer: () => React.createElement('i', { 'data-testid': 'handoff-layer' }) }));
vi.mock('../src/features/aln/NotificationBridge', () => ({ NotificationBridge: () => null }));
vi.mock('../src/features/shell/SidebarPane', () => ({
  SidebarPane: () => React.createElement('div', { 'data-testid': 'sidebar' }),
}));
vi.mock('../src/hooks/useEvents', () => ({ EventsProvider: ({ children }) => React.createElement('div', {}, children) }));
vi.mock('../src/hooks/useScheduleToast', () => ({ useScheduleToast: () => {} }));
vi.mock('../src/lib/AppBootstrap', () => ({ AppBootstrap: ({ children }) => React.createElement('div', {}, children) }));
vi.mock('../src/lib/EndpointContext', () => ({
  useEndpoint: () => ({ activeId: 'e1', forget: vi.fn(), connections: [], markConnectionStatus: vi.fn() }),
}));
vi.mock('../src/lib/EndpointProvider', () => ({
  EndpointProvider: ({ children }) => React.createElement('div', {}, children),
}));
vi.mock('../src/lib/rpc', () => ({ setAuthFailedHandler: (fn) => { h.authFailed = fn; }, setRateLimitedHandler: vi.fn() }));

import RootLayout from '../app/_layout.jsx';

const PHONE = { width: 393, height: 852 };
const TABLET = { width: 834, height: 1194 };

function lastOptions() {
  return h.options[h.options.length - 1];
}

function stackNode(container) {
  return container.querySelector('[data-testid="stack"]');
}

beforeEach(() => {
  h.window = PHONE;
  h.pathname = '/';
  h.options = [];
  h.mounts = 0;
  h.reduceMotion = false;
});

describe('root layout and the screen that steps back', () => {
  it('puts the navigator and the global sheets on the surface that steps back, under its provider', () => {
    const { container } = render(<RootLayout />);
    const surface = container.querySelector('[data-testid="step-provider"] [data-testid="step-surface"]');
    expect(surface).not.toBeNull();
    expect(surface.contains(stackNode(container))).toBe(true);
    expect(surface.contains(container.querySelector('[data-testid="approval"]'))).toBe(true);
  });
});

describe('opening a chat on the phone', () => {
  it('fades the chat up in place of the slide, so the mark can fly into its header above the stack', () => {
    const { container } = render(<RootLayout />);
    expect(h.screens['chat/[id]']).toEqual({ animation: 'fade', animationMatchesGesture: true });
    expect(container.querySelector('[data-testid="handoff-layer"]')).not.toBeNull();
  });

  it('keeps the slide under reduced motion and the cut on a fold', () => {
    h.reduceMotion = true;
    render(<RootLayout />);
    expect(h.screens['chat/[id]']).toEqual({});
    h.reduceMotion = false;
    cleanup();
    h.window = { width: 900, height: 1200 };
    render(<RootLayout />);
    expect(h.screens['chat/[id]']).toEqual({});
    h.window = { width: 393, height: 852 };
  });
});

describe('root layout screenOptions', () => {
  it('slides the pane in on a phone', () => {
    render(<RootLayout />);
    expect(lastOptions().animation).toBe('slide_from_right');
  });

  it('crossfades the detail pane in 120 ms on a tablet', () => {
    h.window = TABLET;
    render(<RootLayout />);
    expect(lastOptions().animation).toBe('fade');
    expect(lastOptions().animationDuration).toBe(120);
  });

  it('drops the crossfade under reduced motion', () => {
    h.window = TABLET;
    h.reduceMotion = true;
    render(<RootLayout />);
    expect(lastOptions().animation).toBe('none');
  });

  it('keeps the slide on a tablet route that stays single-pane', () => {
    h.window = TABLET;
    h.pathname = '/pair';
    render(<RootLayout />);
    expect(lastOptions().animation).toBe('slide_from_right');
  });

  it('stops blurred screens re-rendering behind the transition, in both pane modes', () => {
    render(<RootLayout />);
    expect(lastOptions().freezeOnBlur).toBe(true);
    cleanup();
    h.window = TABLET;
    render(<RootLayout />);
    expect(lastOptions().freezeOnBlur).toBe(true);
  });

  it('hands the navigator one stable options object across redundant renders', () => {
    render(<RootLayout />);
    const { rerender } = render(<RootLayout />);
    const before = lastOptions();
    rerender(<RootLayout />);
    expect(lastOptions()).toBe(before);
  });

  it.each([
    ['a phone subject, where the roster is a real screen underneath', PHONE, '/chat/doc', true],
    ['a phone shell destination', PHONE, '/settings', true],
    ['a two-pane subject, where the sidebar is the roster', TABLET, '/chat/doc', false],
    ['a two-pane shell destination', TABLET, '/settings', false],
    ['a two-pane drilled screen, which has a real parent', TABLET, '/wg/alpha/settings', true],
    ['a two-pane profile drill', TABLET, '/profile/doc/settings', true],
  ])('offers the swipe on %s', (_name, window, pathname, expected) => {
    h.window = window;
    h.pathname = pathname;
    render(<RootLayout />);
    expect(lastOptions().gestureEnabled).toBe(expected);
  });

  it('hands the swipe back the moment a two-pane subject folds to one pane', () => {
    h.window = TABLET;
    h.pathname = '/chat/doc';
    const { container, rerender } = render(<RootLayout />);
    const node = stackNode(container);
    expect(lastOptions().gestureEnabled).toBe(false);

    h.window = PHONE;
    rerender(<RootLayout />);
    expect(lastOptions().gestureEnabled).toBe(true);

    h.window = TABLET;
    rerender(<RootLayout />);
    expect(lastOptions().gestureEnabled).toBe(false);
    expect(stackNode(container)).toBe(node);
    expect(h.mounts).toBe(1);
  });

  it('flips the animation without remounting the navigator', () => {
    h.window = TABLET;
    const { container, rerender } = render(<RootLayout />);
    const node = stackNode(container);
    expect(lastOptions().animation).toBe('fade');
    expect(h.mounts).toBe(1);

    for (const [window, animation] of [
      [PHONE, 'slide_from_right'],
      [TABLET, 'fade'],
      [{ width: 1194, height: 834 }, 'fade'],
      [PHONE, 'slide_from_right'],
    ]) {
      h.window = window;
      rerender(<RootLayout />);
      expect(lastOptions().animation).toBe(animation);
      expect(stackNode(container)).toBe(node);
      expect(h.mounts).toBe(1);
    }
  });
});

describe('a refused pairing', () => {
  it('reads as an error when this phone lost its active daemon, and as a warning for a stale one', async () => {
    h.toast = vi.fn();
    render(<RootLayout />);
    await h.authFailed({ endpoint: { id: 'e1', name: 'mirai' } });
    expect(h.toast).toHaveBeenLastCalledWith(expect.objectContaining({ title: 'This phone’s pairing was revoked', kind: 'danger' }));
    await h.authFailed({ endpoint: { id: 'e2', name: 'old box' } });
    expect(h.toast).toHaveBeenLastCalledWith(expect.objectContaining({ title: 'Forgot old box', kind: 'warning' }));
  });
});
