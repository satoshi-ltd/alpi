import { useCallback, useEffect, useState } from 'react';
import { Platform, RefreshControl, View } from 'react-native';
import Animated, { useAnimatedStyle, useSharedValue, withSequence, withSpring } from 'react-native-reanimated';

import { MARK_SIZES } from '../../../common/agentMarks.mjs';
import { TWIN_SHAPE } from '../../../common/shapes.mjs';
import { selection } from '../lib/haptics';
import { useReduceMotion } from '../lib/reduceMotion';
import { POP_SPRING, SURFACE_SPRING } from '../lib/springs';
import { useTheme } from '../theme/ThemeContext';
import { Fold } from './Fold';

export const PULL_GAP = 60;
export const PULL_STRETCH = 1.12;
export const PULL_DONE_MS = 600;

function PullTwin({ phase }) {
  const reduceMotion = useReduceMotion();
  const sy = useSharedValue(1);
  useEffect(() => {
    if (phase === 'working' && !reduceMotion) sy.value = withSequence(withSpring(PULL_STRETCH, POP_SPRING), withSpring(1, SURFACE_SPRING));
  }, [phase, reduceMotion]);
  const stretched = useAnimatedStyle(() => ({ transform: [{ scaleY: sy.value }] }));
  const state = reduceMotion ? 'working' : phase === 'rest' ? 'idle' : phase;
  return (
    // A zero-height direct child of the iOS scroll view: its frame joins the content bounds, so only its child may reach above 0.
    <View
      testID="pull-twin"
      collapsable={false}
      pointerEvents="none"
      importantForAccessibility="no-hide-descendants"
      accessibilityElementsHidden
      style={{ position: 'absolute', top: 0, left: 0, right: 0, height: 0 }}
    >
      <View testID="pull-gap" style={{ position: 'absolute', left: 0, right: 0, bottom: 0, height: PULL_GAP, alignItems: 'center', justifyContent: 'center' }}>
        <Animated.View style={[{ transformOrigin: 'bottom' }, stretched]}>
          <Fold shape={TWIN_SHAPE} size={MARK_SIZES.header} state={state} still={reduceMotion} seed="pull" />
        </Animated.View>
      </View>
    </View>
  );
}

export function PullRefresh({ refreshing, onRefresh, ...rest }) {
  const { colors } = useTheme();
  const trigger = useCallback(() => {
    selection();
    return onRefresh?.();
  }, [onRefresh]);
  const [held, setHeld] = useState(!!refreshing);
  const [phase, setPhase] = useState(refreshing ? 'working' : 'rest');
  useEffect(() => {
    if (refreshing) {
      setHeld(true);
      setPhase('working');
      return undefined;
    }
    if (!held) return undefined;
    setPhase('done');
    const t = setTimeout(() => {
      setHeld(false);
      setPhase('rest');
    }, PULL_DONE_MS);
    return () => clearTimeout(t);
  }, [refreshing]);

  if (Platform.OS !== 'ios') {
    return <RefreshControl {...rest} refreshing={!!refreshing} onRefresh={trigger} colors={[colors.ink]} progressBackgroundColor={colors.bgPane} />;
  }
  return (
    <>
      <RefreshControl {...rest} refreshing={held} onRefresh={trigger} tintColor="transparent" />
      <PullTwin phase={phase} />
    </>
  );
}
