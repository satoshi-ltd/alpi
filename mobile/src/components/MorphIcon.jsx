import { useCallback, useEffect, useRef, useState } from 'react';
import { View } from 'react-native';
import Animated, { cancelAnimation, Easing, useAnimatedProps, useAnimatedStyle, useSharedValue, withRepeat, withSpring, withTiming } from 'react-native-reanimated';
import Svg, { Circle, Line, Path, Rect } from 'react-native-svg';
import { scheduleOnRN } from 'react-native-worklets';

import { canonicalIcon, iconElements, morphFor, SPINNING } from '../../../common/iconMorphs.mjs';
import { POP_SPRING, SURFACE_SPRING } from '../lib/springs';
import { useReduceMotion } from '../lib/reduceMotion';
import { useTheme } from '../theme/ThemeContext';
import { iconSizes, iconStrokeFor } from '../theme/tokens';

const TAG = { path: Path, circle: Circle, rect: Rect, line: Line };
const AnimatedPath = Animated.createAnimatedComponent(Path);
const pxFor = (size) => (size === 'xs' ? iconSizes.xs : size === 'lg' ? iconSizes.lg : iconSizes.md);

function Glyph({ els, px, tint, children }) {
  return (
    <Svg width={px} height={px} viewBox="0 0 24 24" fill="none" stroke={tint} strokeWidth={iconStrokeFor(px)} strokeLinecap="round" strokeLinejoin="round">
      {els.map(([tag, attrs], i) => {
        const C = TAG[tag];
        return <C key={i} {...attrs} />;
      })}
      {children}
    </Svg>
  );
}

function Drawn({ attrs, len, t }) {
  const props = useAnimatedProps(() => ({ strokeDashoffset: len * (1 - t.value) }));
  return <AnimatedPath {...attrs} strokeDasharray={len} animatedProps={props} />;
}

function Morph({ from, to, px, tint, onDone }) {
  const spec = morphFor(from, to);
  const t = useSharedValue(0);
  const done = useRef(onDone);
  done.current = onDone;
  const finish = useCallback(() => done.current(), []);
  useEffect(() => {
    t.value = withSpring(1, spec.spring === 'pop' ? POP_SPRING : SURFACE_SPRING, (finished) => {
      if (finished) scheduleOnRN(finish);
    });
  }, [t, spec.spring, finish]);
  const leave = useAnimatedStyle(() => ({
    opacity: 1 - t.value,
    transform: [{ rotate: `${spec.leaveRotate * t.value}deg` }, { scale: 1 + (spec.leaveScale - 1) * t.value }],
  }));
  const enter = useAnimatedStyle(() => ({
    opacity: t.value,
    transform: [{ rotate: `${spec.enterRotate * (1 - t.value)}deg` }, { scale: spec.enterScale + (1 - spec.enterScale) * t.value }],
  }));
  const toEls = iconElements(to);
  const drawn = Object.entries(spec.draw);
  const layer = { position: 'absolute', top: 0, left: 0 };
  return (
    <View testID="icon-morph" data-morph={`${canonicalIcon(from)}>${canonicalIcon(to)}`} style={{ width: px, height: px }}>
      <Animated.View style={[layer, leave]}><Glyph els={iconElements(from)} px={px} tint={tint} /></Animated.View>
      <Animated.View style={[layer, enter]}><Glyph els={toEls.filter((_, i) => !(i in spec.draw))} px={px} tint={tint} /></Animated.View>
      {drawn.length ? (
        <View style={layer}>
          <Glyph els={[]} px={px} tint={tint}>
            {drawn.map(([i, len]) => <Drawn key={i} attrs={toEls[Number(i)][1]} len={len} t={t} />)}
          </Glyph>
        </View>
      ) : null}
    </View>
  );
}

export const SPIN_MS = 900;

function Spin({ still, px, children }) {
  const turn = useSharedValue(0);
  useEffect(() => {
    if (still) return undefined;
    turn.value = withRepeat(withTiming(1, { duration: SPIN_MS, easing: Easing.linear }), -1, false);
    return () => cancelAnimation(turn);
  }, [still, turn]);
  const style = useAnimatedStyle(() => ({ transform: [{ rotate: `${turn.value * 360}deg` }] }));
  return <Animated.View testID="icon-spin" style={[{ width: px, height: px }, style]}>{children}</Animated.View>;
}

export function MorphIcon({ name, size = 'md', color }) {
  const { colors } = useTheme();
  const reduceMotion = useReduceMotion();
  const [state, setState] = useState({ from: null, to: name, n: 0 });
  if (state.to !== name) setState({ from: reduceMotion ? null : state.to, to: name, n: state.n + 1 });
  const tint = color ?? colors.ink2;
  const px = pxFor(size);
  const els = iconElements(name);
  if (!els) return null;
  const from = state.to === name ? state.from : null;
  if (from && iconElements(from)) {
    const n = state.n;
    const settle = () => setState((s) => (s.n === n ? { ...s, from: null } : s));
    return <Morph key={n} from={from} to={name} px={px} tint={tint} onDone={settle} />;
  }
  if (SPINNING.has(canonicalIcon(name))) {
    return <Spin still={reduceMotion} px={px}><Glyph els={els} px={px} tint={tint} /></Spin>;
  }
  return (
    <View style={{ width: px, height: px }}>
      <Glyph els={els} px={px} tint={tint} />
    </View>
  );
}
