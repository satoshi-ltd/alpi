import { useCallback, useEffect, useRef, useState } from 'react';
import { View } from 'react-native';
import Animated, { useAnimatedStyle, useSharedValue, withSpring } from 'react-native-reanimated';
import { scheduleOnRN } from 'react-native-worklets';

import { SURFACE_SPRING } from '../lib/springs';
import { useReduceMotion } from '../lib/reduceMotion';

export const SWAP_DRIFT = 3;
export const SWAP_FROM = 0.98;

export const swapDir = (from, to) => (Number(to) < Number(from) ? -1 : 1);

function Crossing({ prev, dir, onDone, children }) {
  const t = useSharedValue(0);
  const done = useRef(onDone);
  done.current = onDone;
  const finish = useCallback(() => done.current(), []);
  useEffect(() => {
    t.value = withSpring(1, SURFACE_SPRING, (finished) => {
      if (finished) scheduleOnRN(finish);
    });
  }, [t, finish]);
  const out = useAnimatedStyle(() => ({ opacity: 1 - t.value, transform: [{ translateY: -dir * SWAP_DRIFT * t.value }] }));
  const inn = useAnimatedStyle(() => ({
    opacity: t.value,
    transform: [{ translateY: dir * SWAP_DRIFT * (1 - t.value) }, { scale: SWAP_FROM + (1 - SWAP_FROM) * t.value }],
  }));
  return (
    <View testID="swap" style={{ position: 'relative', flexShrink: 1, minWidth: 0 }}>
      <Animated.View testID="swap-out" pointerEvents="none" importantForAccessibility="no-hide-descendants" accessibilityElementsHidden style={[{ position: 'absolute', top: 0, left: 0, right: 0, alignItems: 'center' }, out]}>{prev}</Animated.View>
      <Animated.View testID="swap-in" style={inn}>{children}</Animated.View>
    </View>
  );
}

export function Swap({ k, dir = 1, children }) {
  const reduceMotion = useReduceMotion();
  const last = useRef(children);
  const [state, setState] = useState({ k, prev: null, dir, n: 0 });
  if (state.k !== k) setState({ k, prev: reduceMotion ? null : last.current, dir, n: state.n + 1 });
  useEffect(() => {
    last.current = children;
  });
  const prev = state.k === k ? state.prev : null;
  if (prev == null) return children;
  const n = state.n;
  const settle = () => setState((s) => (s.n === n ? { ...s, prev: null } : s));
  return <Crossing key={n} prev={prev} dir={state.dir} onDone={settle}>{children}</Crossing>;
}
