import {
  Geist_400Regular,
  Geist_500Medium,
  Geist_600SemiBold,
  Geist_700Bold,
} from '@expo-google-fonts/geist';
import {
  GeistMono_400Regular,
  GeistMono_500Medium,
  GeistMono_600SemiBold,
} from '@expo-google-fonts/geist-mono';
import { useFonts } from 'expo-font';
import { Stack, usePathname, useRouter } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { StatusBar } from 'expo-status-bar';
import { useEffect, useMemo, useRef } from 'react';
import { Text, View } from 'react-native';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { ConfirmProvider } from '../src/components/ConfirmProvider';
import { StepBackProvider, StepBackSurface } from '../src/components/StepBack';
import { ToastProvider, useToast } from '../src/components/Toast';
import { ApprovalSheet } from '../src/features/approval/ApprovalSheet';
import { ClarificationSheet } from '../src/features/clarification/ClarificationSheet';
import { useNotificationTapRouter } from '../src/features/aln/deeplink';
import { SystemBack } from '../src/hooks/useBack';
import { NotificationBridge } from '../src/features/aln/NotificationBridge';
import { PaneShell } from '../src/features/shell/PaneShell';
import { EventsProvider } from '../src/hooks/useEvents';
import { useScheduleToast } from '../src/hooks/useScheduleToast';
import { useTwoPane } from '../src/hooks/useTwoPane';
import { AppBootstrap } from '../src/lib/AppBootstrap';
import { useEndpoint } from '../src/lib/EndpointContext';
import { EndpointProvider } from '../src/lib/EndpointProvider';
import { handoffAnimation, isPaneRoot, PANE_FADE_MS, paneAnimation } from '../src/lib/panes';
import { HandoffLayer } from '../src/features/handoff/HandoffLayer';
import { useReduceMotion } from '../src/lib/reduceMotion';
import { hasLiveSocket, setAuthFailedHandler, setRateLimitedHandler } from '../src/lib/rpc';
import { RATE_LIMITED_STATUS } from '../src/lib/rateLimit';
import { ThemeProvider, useTheme } from '../src/theme/ThemeContext';
import { Busy } from '../src/components/Busy';

// Hold native splash until fonts load so first frame isn't unstyled text.
SplashScreen.preventAutoHideAsync().catch(() => { /* */ });


// rpc.js handler is module-global; stateRef lets it read latest endpoint state without re-registering each render.
function AuthFailedBridge() {
  const router = useRouter();
  const toast = useToast();
  const { activeId, forget, connections, markConnectionStatus } = useEndpoint();
  const stateRef = useRef({ activeId, forget, connections, markConnectionStatus });
  useEffect(() => {
    stateRef.current = { activeId, forget, connections, markConnectionStatus };
  }, [activeId, forget, connections, markConnectionStatus]);
  useEffect(() => {
    setAuthFailedHandler(async ({ endpoint, reason } = {}) => {
      const {
        activeId: active,
        forget: forgetFn,
        connections: list,
        markConnectionStatus: markStatus,
      } = stateRef.current;
      const failedId = endpoint?.id;
      if (!failedId) return;
      if (reason === 'connection-disabled') {
        markStatus?.(failedId, 'disabled');
        toast({
          title: 'Connection disabled',
          hint: 'Ask an admin to enable it in Settings → Connections',
          kind: 'warning',
        });
        return;
      }
      try { await forgetFn?.(failedId); } catch { /* */ }
      const wasActive = active === failedId;
      const remaining = (list ?? []).filter((c) => c.id !== failedId);
      toast({
        title: wasActive ? 'This phone’s pairing was revoked' : `Forgot ${endpoint?.name ?? 'a stale daemon'}`,
        hint: wasActive
          ? (remaining.length ? 'Switched to another paired daemon' : 'Pair again to keep going')
          : 'Its token was refused, so it left the list',
        kind: wasActive ? 'danger' : 'warning',
      });
      if (wasActive && remaining.length === 0) {
        router.replace('/pair');
      }
    });
    // Throttling is temporary: mark the connection so the banner explains it, keep the token, let the reprobe recover. A refused new socket while another one still streams means the operation failed, not the daemon.
    setRateLimitedHandler(({ endpoint } = {}) => {
      const failedId = endpoint?.id;
      if (!failedId || hasLiveSocket(endpoint)) return;
      stateRef.current.markConnectionStatus?.(failedId, RATE_LIMITED_STATUS);
    });
    return () => {
      setAuthFailedHandler(null);
      setRateLimitedHandler(null);
    };
  }, [router, toast]);
  return null;
}

function Routes() {
  const { mode, colors } = useTheme();
  const twoPane = useTwoPane();
  const pathname = usePathname();
  const reduceMotion = useReduceMotion();
  useScheduleToast();
  useNotificationTapRouter();
  const paneRoot = twoPane && isPaneRoot(pathname);
  // Never key or wrap <Stack> — a remount drops navigation state.
  const screenOptions = useMemo(() => ({
    headerShown: false,
    contentStyle: { backgroundColor: colors.bg },
    animation: paneAnimation(twoPane, reduceMotion),
    animationDuration: twoPane ? PANE_FADE_MS : undefined,
    gestureEnabled: !paneRoot,
    freezeOnBlur: true,
  }), [colors.bg, twoPane, paneRoot, reduceMotion]);
  const chatOptions = useMemo(() => handoffAnimation(twoPane, reduceMotion), [twoPane, reduceMotion]);
  return (
    <>
      <StatusBar style={mode === 'dark' ? 'light' : 'dark'} />
      <AuthFailedBridge />
      <StepBackSurface>
        <AppBootstrap>
          <PaneShell>
            <NotificationBridge />
            <SystemBack twoPane={twoPane} />
            <Stack screenOptions={screenOptions}>
              <Stack.Screen name="chat/[id]" options={chatOptions} />
            </Stack>
            <HandoffLayer />
            <ApprovalSheet />
            <ClarificationSheet />
          </PaneShell>
        </AppBootstrap>
      </StepBackSurface>
    </>
  );
}

function Boot() {
  const { colors } = useTheme();
  return (
    <View style={{ flex: 1, backgroundColor: colors.bg }}>
      <Busy fill size={56} />
    </View>
  );
}

export { ErrorBoundary } from '../src/features/shell/CrashScreen';

export default function RootLayout() {
  const [fontsReady] = useFonts({
    Geist_400Regular,
    Geist_500Medium,
    Geist_600SemiBold,
    Geist_700Bold,
    GeistMono_400Regular,
    GeistMono_500Medium,
    GeistMono_600SemiBold,
    BricolageGrotesque_800ExtraBold: require('../assets/fonts/BricolageGrotesque-800.ttf'),
  });

  useEffect(() => {
    if (fontsReady) SplashScreen.hideAsync().catch(() => { /* */ });
  }, [fontsReady]);

  return (
    <GestureHandlerRootView style={{ flex: 1 }}>
      <SafeAreaProvider>
        <ThemeProvider>
          <EndpointProvider>
            <EventsProvider>
              <StepBackProvider>
                <ToastProvider><ConfirmProvider>{fontsReady ? <Routes /> : <Boot />}</ConfirmProvider></ToastProvider>
              </StepBackProvider>
            </EventsProvider>
          </EndpointProvider>
        </ThemeProvider>
      </SafeAreaProvider>
    </GestureHandlerRootView>
  );
}
