import { useRouter, useSegments } from 'expo-router';
import { useEffect, useRef, useState } from 'react';
import { AppState, BackHandler, StyleSheet, Text, View } from 'react-native';
import { Pressable } from '../components/Pressable';
import { radii, space } from '../theme/tokens';

import { TWIN_SHAPE } from '../../../common/shapes.mjs';
import { Fold } from '../components/Fold';
import { ensureRegistered as ensureAlnRegistered } from '../features/aln/backgroundTask';
import { lockEnabled, lockOnReturn, unlockOnce } from './appLock';
import { getLockState, setLockState, useLockState } from './lockState';
import { useEndpoint } from './EndpointContext';
import { useTheme } from '../theme/ThemeContext';
import { Busy } from '../components/Busy';

export function AppBootstrap({ children }) {
  const router = useRouter();
  const segments = useSegments();
  const firstSegment = segments[0];
  const { colors, fonts, fontSizes } = useTheme();
  // connections + ready come from EndpointProvider — already kept in sync by addConnection/forget/unpair, so post-pairing redirects react to the live count instead of a stale loadConnections() snapshot.
  const { ready: endpointReady, connections } = useEndpoint();
  const hasConn = (connections?.length ?? 0) > 0;
  const [bioChecked, setBioChecked] = useState(false);
  const [bioLabel, setBioLabel] = useState('Biometric');
  const { enabled: lockOn, locked, covered } = useLockState();
  const appShown = useRef(false);
  const awayAt = useRef(null);

  // Cold-start biometric prompt — must not depend on route or connection state.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      const caps = await lockEnabled();
      if (caps && !cancelled) {
        setBioLabel(caps.label);
        setLockState({ enabled: true, locked: true });
        await unlockOnce(caps.label);
      }
      if (!cancelled) setBioChecked(true);
    })();
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    if (!lockOn) return undefined;
    let current = true;
    lockEnabled().then((caps) => { if (current && caps) setBioLabel(caps.label); }).catch(() => {});
    awayAt.current = null;
    const sub = AppState.addEventListener('change', (next) => {
      if (next !== 'active') {
        if (awayAt.current == null) awayAt.current = Date.now();
        setLockState({ covered: true });
        return;
      }
      const away = awayAt.current;
      awayAt.current = null;
      if (!getLockState().locked && lockOnReturn(away, Date.now())) {
        setLockState({ locked: true, covered: false });
        unlockOnce(bioLabel);
        return;
      }
      setLockState({ covered: false });
    });
    return () => {
      current = false;
      sub?.remove?.();
    };
  }, [lockOn, bioLabel]);

  useEffect(() => {
    setLockState({ coverColor: colors.bg });
  }, [colors.bg]);

  useEffect(() => {
    if (!locked) return undefined;
    const sub = BackHandler.addEventListener('hardwareBackPress', () => true);
    return () => sub?.remove?.();
  }, [locked]);

  useEffect(() => {
    if (bioChecked && !locked) appShown.current = true;
  }, [bioChecked, locked]);

  const ready = bioChecked && endpointReady;

  useEffect(() => {
    if (!ready) return;
    const allowWhileUnpaired = firstSegment === 'pair' || firstSegment === 'onboarding';
    if (!hasConn && !allowWhileUnpaired) router.replace('/onboarding');
  }, [ready, hasConn, firstSegment, router]);

  useEffect(() => {
    if (!ready || !hasConn) return;
    ensureAlnRegistered().catch(() => { /* */ });
  }, [ready, hasConn]);

  if (!ready) {
    return (
      <View
        style={{
          flex: 1,
          backgroundColor: colors.bg,
          alignItems: 'center',
          justifyContent: 'center',
          gap: space.s9,
        }}
      >
        <Busy size={64} label="Connecting" />
      </View>
    );
  }

  const lockView = (
    <View
      style={{
        flex: 1,
        backgroundColor: colors.bg,
        alignItems: 'center',
        justifyContent: 'center',
        gap: space.s9,
      }}
    >
      <Fold shape={TWIN_SHAPE} size={72} />
      {locked ? (
        <>
          <Text style={{ fontFamily: fonts.sans.semibold, fontSize: fontSizes.xxl, color: colors.ink }}>Locked</Text>
          <Text
            style={{
              fontFamily: fonts.sans.regular,
              fontSize: fontSizes.md,
              color: colors.ink2,
              textAlign: 'center',
              paddingHorizontal: space.s11,
            }}
          >
            {`Authenticate with ${bioLabel} to open alpi.`}
          </Text>
          <Pressable
            onPress={() => unlockOnce(bioLabel)}
            style={{
              paddingHorizontal: space.s9,
              paddingVertical: space.s6,
              backgroundColor: colors.ink,
              borderRadius: radii.pill,
            }}
          >
            <Text style={{ fontFamily: fonts.sans.medium, fontSize: fontSizes.md, color: colors.bgPane }}>
              Unlock
            </Text>
          </Pressable>
        </>
      ) : null}
    </View>
  );

  if (locked && !appShown.current) return lockView;

  const hidden = locked || covered;
  // The app stays mounted under the lock so navigation and open chats survive; lockedModal hides its sheets.
  return (
    <>
      <View
        style={{ flex: 1 }}
        collapsable={false}
        accessibilityElementsHidden={hidden}
        importantForAccessibility={hidden ? 'no-hide-descendants' : 'auto'}
      >
        {children}
      </View>
      {hidden ? <View style={StyleSheet.absoluteFill} accessibilityViewIsModal>{lockView}</View> : null}
    </>
  );
}
