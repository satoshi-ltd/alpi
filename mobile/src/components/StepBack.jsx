import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { View } from 'react-native';
import Animated, { makeMutable, useAnimatedStyle, useDerivedValue, withSpring } from 'react-native-reanimated';
import { scheduleOnRN } from 'react-native-worklets';

import { EXIT_SPRING } from '../lib/springs';

import { radii } from '../theme/tokens';
import { useTheme } from '../theme/ThemeContext';

export const STEP_BACK_SCALE = 0.93;
export const STEP_BACK_DROP = 14;

const SourcesContext = createContext(null);
const RegisterContext = createContext(null);
const NONE = [];

export function stepBackAt(depth) {
  'worklet';
  return {
    transform: [{ translateY: STEP_BACK_DROP * depth }, { scale: 1 - (1 - STEP_BACK_SCALE) * depth }],
    borderRadius: depth > 0 ? radii.sheet : 0,
  };
}

export function StepBackProvider({ children }) {
  const [sources, setSources] = useState(NONE);
  const register = useCallback((source) => {
    setSources((list) => [...list, source]);
    return () => {
      const left = source.value;
      if (left > 0) {
        const fade = makeMutable(left);
        const drop = () => setSources((list) => list.filter((s) => s !== fade));
        setSources((list) => [...list.filter((s) => s !== source), fade]);
        fade.value = withSpring(0, EXIT_SPRING, (finished) => {
          if (finished) scheduleOnRN(drop);
        });
        return;
      }
      setSources((list) => list.filter((s) => s !== source));
    };
  }, []);
  return (
    <RegisterContext.Provider value={register}>
      <SourcesContext.Provider value={sources}>{children}</SourcesContext.Provider>
    </RegisterContext.Provider>
  );
}

export function useStepBackSources() {
  return useContext(SourcesContext) ?? NONE;
}

export function StepBackSurface({ children }) {
  const { colors } = useTheme();
  const sources = useStepBackSources();
  const stepped = useAnimatedStyle(() => {
    let depth = 0;
    for (const source of sources) depth = Math.max(depth, source.value);
    return stepBackAt(depth);
  }, [sources]);
  return (
    <View style={{ flex: 1, backgroundColor: colors.bgSide }}>
      <Animated.View testID="step-back" style={[{ flex: 1, overflow: 'hidden', transformOrigin: 'top', backgroundColor: colors.bg }, stepped]}>
        {children}
      </Animated.View>
    </View>
  );
}

export function useStepBack(offset, range, active) {
  const register = useContext(RegisterContext);
  const depth = useDerivedValue(() => {
    const travel = range.value > 0 ? range.value : 1;
    return Math.min(1, Math.max(0, 1 - offset.value / travel));
  });
  const latest = useRef(depth);
  latest.current = depth;
  useEffect(() => {
    if (!register || !active) return undefined;
    return register(latest.current);
  }, [register, active]);
  return depth;
}
