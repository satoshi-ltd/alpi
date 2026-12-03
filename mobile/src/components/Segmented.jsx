import { useCallback, useEffect, useRef, useState } from 'react';
import { Text, View } from 'react-native';
import { Gesture, GestureDetector } from 'react-native-gesture-handler';
import Animated, { useAnimatedStyle, useSharedValue, withSpring } from 'react-native-reanimated';
import { scheduleOnRN } from 'react-native-worklets';
import { Pressable } from './Pressable';

import { selection } from '../lib/haptics';
import { useTheme } from '../theme/ThemeContext';
import { alpha, mobile, radii, space } from '../theme/tokens';
import { SPRING_MS, SURFACE_SPRING } from '../lib/springs';
import { useReduceMotion } from '../lib/reduceMotion';
import { focusRingStyle, useFocusRing } from './focusRing';

export const SEGMENT_INSET = space.s1;
const INSET = SEGMENT_INSET;
const GAP = 2;
export const THUMB_STRETCH = 0.06;

export function thumbGeometry(width, count) {
  const cell = (width - 2 * INSET - GAP * (count - 1)) / count;
  return { cell, leftOf: (i) => INSET + i * (cell + GAP) };
}

export function travelStretch(x, from, to) {
  'worklet';
  const span = to - from;
  if (Math.abs(span) < 0.5) return 0;
  const p = Math.max(0, Math.min(1, (x - from) / span));
  return Math.sin(Math.PI * p);
}

export function nearestIndex(x, width, count) {
  const { cell } = thumbGeometry(width, count);
  return Math.max(0, Math.min(count - 1, Math.round((x - INSET - cell / 2) / (cell + GAP))));
}

export function Segmented({ options, value, onChange, label }) {
  const { colors, mode } = useTheme();
  const reduceMotion = useReduceMotion();
  const [width, setWidth] = useState(null);
  const [released, setReleased] = useState(0);
  const index = Math.max(0, options.findIndex((o) => o.value === value));
  const count = options.length;
  const geo = width ? thumbGeometry(width, count) : null;
  const x = useSharedValue(geo ? geo.leftOf(index) : 0);
  const target = useSharedValue(geo ? geo.leftOf(index) : 0);
  const origin = useSharedValue(geo ? geo.leftOf(index) : 0);
  const cell = useSharedValue(geo ? geo.cell : 0);
  const dragging = useSharedValue(false);

  useEffect(() => {
    if (!geo) return;
    const to = geo.leftOf(index);
    const first = cell.value === 0;
    cell.value = geo.cell;
    target.value = to;
    origin.value = x.value;
    x.value = reduceMotion || first ? to : withSpring(to, SURFACE_SPRING);
  }, [geo?.cell, index, reduceMotion, released]);

  const settleTimer = useRef(0);
  useEffect(() => () => clearTimeout(settleTimer.current), []);
  const pick = useCallback((i) => {
    const option = options[i];
    if (!option || option.disabled || option.value === value) {
      setReleased((n) => n + 1);
      return;
    }
    selection();
    onChange?.(option.value);
    clearTimeout(settleTimer.current);
    settleTimer.current = setTimeout(() => setReleased((n) => n + 1), SPRING_MS.surface);
  }, [options, value, onChange]);

  const drag = Gesture.Pan()
    .enabled(!!geo)
    .activeOffsetX([-8, 8])
    .onStart(() => { dragging.value = true; })
    .onUpdate((e) => {
      x.value = Math.max(INSET, Math.min(width - INSET - cell.value, e.x - cell.value / 2));
    })
    .onEnd((e) => {
      dragging.value = false;
      scheduleOnRN(pick, nearestIndex(e.x, width, count));
    });

  const thumb = useAnimatedStyle(() => {
    return {
      width: cell.value,
      transform: [{ translateX: x.value }, { scaleX: dragging.value ? 1 : 1 + THUMB_STRETCH * travelStretch(x.value, origin.value, target.value) }],
    };
  });

  return (
    <GestureDetector gesture={drag}>
      <View
        accessibilityRole="radiogroup"
        accessibilityLabel={label}
        onLayout={(e) => setWidth(e.nativeEvent.layout.width)}
        style={{ flexDirection: 'row', gap: GAP, padding: INSET, borderRadius: radii.pill, backgroundColor: colors.fill }}
      >
        {geo ? (
          <Animated.View
            testID="segmented-thumb"
            pointerEvents="none"
            style={[{
              position: 'absolute',
              top: INSET,
              bottom: INSET,
              left: 0,
              borderRadius: radii.pill,
              borderWidth: 1,
              borderColor: mode === 'dark' ? colors.line2 : 'transparent',
              backgroundColor: colors.raised,
              ...RAISED_CELL,
            }, thumb]}
          />
        ) : null}
        {options.map((option) => (
          <Segment key={option.value} option={option} on={option.value === value} onChange={onChange} thumb={!!geo} />
        ))}
      </View>
    </GestureDetector>
  );
}

function Segment({ option, on, onChange, thumb }) {
  const { colors, fonts, fontSizes, mode } = useTheme();
  const [focused, focusHandlers] = useFocusRing();
  const off = !!option.disabled && !on;
  return (
    <Pressable
      onPress={() => {
        if (on || off) return;
        selection();
        onChange?.(option.value);
      }}
      disabled={off}
      accessibilityRole="radio"
      accessibilityState={{ selected: on, disabled: off }}
      accessibilityLabel={option.spoken ?? option.label}
      {...focusHandlers}
      style={{
        opacity: off ? alpha.disabled : 1,
        flex: 1,
        minHeight: mobile.tap,
        paddingHorizontal: space.s4,
        alignItems: 'center',
        justifyContent: 'center',
        borderRadius: radii.pill,
        borderWidth: 1,
        borderColor: on && !thumb && mode === 'dark' ? colors.line2 : 'transparent',
        backgroundColor: on && !thumb ? colors.raised : 'transparent',
        ...(on && !thumb ? RAISED_CELL : null),
        ...focusRingStyle(colors, focused),
      }}
    >
      <Text
        numberOfLines={1}
        adjustsFontSizeToFit
        minimumFontScale={0.75}
        maxFontSizeMultiplier={1.2}
        style={{ fontFamily: on ? fonts.sans.semibold : fonts.sans.regular, fontSize: fontSizes.md, color: on ? colors.ink : colors.ink2 }}
      >
        {option.label}
      </Text>
    </Pressable>
  );
}

const RAISED_CELL = { shadowColor: '#000', shadowOpacity: 0.12, shadowRadius: 3, shadowOffset: { width: 0, height: 1 }, elevation: 1 };
