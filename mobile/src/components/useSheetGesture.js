import { useCallback, useEffect, useRef, useState } from 'react';
import { Gesture } from 'react-native-gesture-handler';
import Animated, { useAnimatedStyle, useSharedValue, withSpring } from 'react-native-reanimated';
import { scheduleOnRN } from 'react-native-worklets';

import { useReduceMotion } from '../lib/reduceMotion';
import { usePane } from '../nav/PaneContext';
import { useStepBack } from './StepBack';
import { EXIT_SPRING, SURFACE_SPRING } from '../lib/springs';

export { SHEET_EXIT_MS, UNMOUNT_BUFFER } from '../lib/springs';
const DISMISS_PX = 80;
const DISMISS_VELOCITY = 800;
const OFF_SCREEN = 900;

export function useSheetGesture(open, onClose, offScreen = OFF_SCREEN, itemKey = null) {
  const tx = useSharedValue(offScreen);
  const backdrop = useSharedValue(0);
  const range = useSharedValue(offScreen / 2);
  const [mounted, setMounted] = useState(open);
  const reduceMotion = useReduceMotion();
  const { twoPane } = usePane();
  const lift = useStepBack(tx, range, mounted && !twoPane && !reduceMotion);
  const onSheetLayout = useCallback((e) => {
    const height = e?.nativeEvent?.layout?.height;
    if (height > 0) range.value = height;
  }, [range]);
  const openRef = useRef(open);
  openRef.current = open;
  const settleClosed = useCallback(() => {
    if (!openRef.current) setMounted(false);
  }, []);

  // itemKey: a swipe that leaves the sheet open on its next item has already sent it off screen, so it must spring back.
  useEffect(() => {
    if (open) {
      setMounted(true);
      if (reduceMotion) {
        tx.value = 0;
        backdrop.value = 1;
        return;
      }
      tx.value = withSpring(0, SURFACE_SPRING);
      backdrop.value = withSpring(1, SURFACE_SPRING);
      return;
    }
    if (reduceMotion) {
      tx.value = offScreen;
      backdrop.value = 0;
      setMounted(false);
      return;
    }
    tx.value = withSpring(offScreen, EXIT_SPRING, (finished) => {
      if (finished) scheduleOnRN(settleClosed);
    });
    backdrop.value = withSpring(0, EXIT_SPRING);
  }, [open, itemKey, offScreen, tx, backdrop, reduceMotion, settleClosed]);

  const close = () => {
    onClose?.();
  };

  const gesture = Gesture.Pan()
    .activeOffsetY([-8, 8])
    .onUpdate((e) => {
      if (e.translationY > 0) {
        tx.value = e.translationY;
      }
    })
    .onEnd((e) => {
      if (e.translationY > DISMISS_PX || e.velocityY > DISMISS_VELOCITY) {
        tx.value = withSpring(offScreen, { ...EXIT_SPRING, velocity: e.velocityY }, (finished) => {
          if (finished) scheduleOnRN(close);
        });
        backdrop.value = withSpring(0, EXIT_SPRING);
      } else {
        tx.value = withSpring(0, { ...SURFACE_SPRING, velocity: e.velocityY });
      }
    });

  const sheetStyle = useAnimatedStyle(() => ({
    transform: [{ translateY: Math.max(0, tx.value) }],
  }));

  const backdropStyle = useAnimatedStyle(() => ({
    opacity: backdrop.value,
  }));

  return { gesture, sheetStyle, backdropStyle, mounted, onSheetLayout, lift, backdrop, Animated };
}
