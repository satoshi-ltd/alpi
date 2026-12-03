import { useEffect, useRef } from 'react';
import Animated, { useAnimatedStyle, useSharedValue, withTiming } from 'react-native-reanimated';

import { EASE_ENTER } from '../lib/motionEasing';
import { useReduceMotion } from '../lib/reduceMotion';

export const STREAM_FADE_MS = 150;

export function StreamFade({ live, children, style }) {
  const reduceMotion = useReduceMotion();
  const wrapped = useRef(live).current;
  const fades = live && !reduceMotion;
  const opacity = useSharedValue(fades ? 0 : 1);
  useEffect(() => {
    if (fades) opacity.value = withTiming(1, { duration: STREAM_FADE_MS, easing: EASE_ENTER });
  }, []);
  const faded = useAnimatedStyle(() => ({ opacity: opacity.value }));
  if (!wrapped) return children;
  return <Animated.View testID="stream-fade" style={[style, faded]}>{children}</Animated.View>;
}
