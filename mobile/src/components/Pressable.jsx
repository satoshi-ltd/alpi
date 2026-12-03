import { forwardRef, useCallback, useMemo, useState } from 'react';
import { Pressable as NativePressable } from 'react-native';
import Animated, { useAnimatedStyle, useSharedValue, withSpring, withTiming } from 'react-native-reanimated';

import { useReduceMotion } from '../lib/reduceMotion';
import { POP_SPRING } from '../lib/springs';
import { motion } from '../theme/tokens';

const AnimatedPressable = Animated.createAnimatedComponent(NativePressable);
export const PRESS_DELAY_MS = 60;

function transformOf(style) {
  if (!style) return null;
  if (Array.isArray(style)) {
    let found = null;
    for (const part of style) found = transformOf(part) ?? found;
    return found;
  }
  return typeof style === 'object' ? style.transform ?? null : null;
}

export function usePressMotion({ disabled = false } = {}) {
  const reduceMotion = useReduceMotion();
  const progress = useSharedValue(0);
  const pressIn = useCallback(() => {
    if (disabled || reduceMotion) return;
    progress.value = withTiming(1, { duration: motion.press.ms });
  }, [disabled, reduceMotion, progress]);
  const pressOut = useCallback(() => {
    progress.value = reduceMotion ? 0 : withSpring(0, POP_SPRING);
  }, [reduceMotion, progress]);
  return { progress, pressIn, pressOut };
}

export const Pressable = forwardRef(function Pressable({ style, children, onPressIn, onPressOut, disabled, sink, unstable_pressDelay, ...rest }, ref) {
  const [pressed, setPressed] = useState(false);
  const sinks = sink ?? (rest.accessible !== false && typeof rest.onPress === 'function');
  const { progress, pressIn, pressOut } = usePressMotion({ disabled: !!disabled || !sinks });
  const state = { pressed };
  const resolved = typeof style === 'function' ? style(state) : style;
  const ownTransform = transformOf(resolved);
  const baseKey = ownTransform ? JSON.stringify(ownTransform) : '';
  const base = useMemo(() => ownTransform, [baseKey]);
  const sinkStyle = useAnimatedStyle(() => {
    if (!sinks) return {};
    const scale = 1 - (1 - motion.press.scale) * progress.value;
    return { transform: [...(base ?? []), { scale }] };
  }, [base, sinks]);
  const handleIn = useCallback((e) => {
    setPressed(true);
    pressIn();
    onPressIn?.(e);
  }, [pressIn, onPressIn]);
  const handleOut = useCallback((e) => {
    setPressed(false);
    pressOut();
    onPressOut?.(e);
  }, [pressOut, onPressOut]);
  return (
    <AnimatedPressable
      ref={ref}
      {...rest}
      disabled={disabled}
      unstable_pressDelay={unstable_pressDelay ?? (sinks ? PRESS_DELAY_MS : undefined)}
      onPressIn={handleIn}
      onPressOut={handleOut}
      style={[resolved, sinkStyle]}
    >
      {typeof children === 'function' ? children(state) : children}
    </AnimatedPressable>
  );
});

export function useSquash() {
  const { progress, pressIn, pressOut } = usePressMotion();
  const style = useAnimatedStyle(() => ({
    transformOrigin: 'bottom',
    transform: [
      { scaleX: 1 + (motion.press.squash.x - 1) * progress.value },
      { scaleY: 1 - (1 - motion.press.squash.y) * progress.value },
    ],
  }));
  return { style, pressIn, pressOut };
}
