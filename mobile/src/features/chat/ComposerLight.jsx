import { useEffect, useState } from 'react';
import Animated, { Easing, FadeIn, FadeOut, cancelAnimation, useAnimatedProps, useAnimatedStyle, useSharedValue, withRepeat, withSequence, withTiming } from 'react-native-reanimated';
import Svg, { Rect } from 'react-native-svg';

import { COMPOSER_LIGHT, composerLightTones } from '../../../../common/composerLight.mjs';
import { useAppActive } from '../../lib/appActive';
import { useReduceMotion } from '../../lib/reduceMotion';
import { useTheme } from '../../theme/ThemeContext';
import { radii } from '../../theme/tokens';

const AnimatedRect = Animated.createAnimatedComponent(Rect);
export const HALO_PAD = 4;
export const HALO_WIDTH = 3;
const FILL = { position: 'absolute', top: 0, left: 0, right: 0, bottom: 0 };

export function ringGeometry(width, height) {
  const w = COMPOSER_LIGHT.width;
  const rw = width - w;
  const rh = height - w;
  const rx = Math.max(0, Math.min(radii.sheet - w / 2, rw / 2, rh / 2));
  return { rw, rh, rx, perimeter: 2 * (rw - 2 * rx) + 2 * (rh - 2 * rx) + 2 * Math.PI * rx };
}

export function LightRing({ width, height, kind, core, wash, still }) {
  const g = ringGeometry(width, height);
  const travelling = kind === 'travel' && !still;
  const breathing = kind === 'breathe' && !still;
  const phase = useSharedValue(0);
  const fade = useSharedValue(1);
  useEffect(() => {
    if (!travelling) {
      cancelAnimation(phase);
      phase.value = 0;
      return undefined;
    }
    phase.value = 0;
    phase.value = withRepeat(withTiming(1, { duration: COMPOSER_LIGHT.lapMs, easing: Easing.linear }), -1, false);
    return () => cancelAnimation(phase);
  }, [travelling, phase]);
  useEffect(() => {
    if (!breathing) {
      cancelAnimation(fade);
      fade.value = 1;
      return undefined;
    }
    const half = { duration: COMPOSER_LIGHT.breatheMs / 2, easing: Easing.inOut(Easing.ease) };
    fade.value = withRepeat(withSequence(withTiming(COMPOSER_LIGHT.low, half), withTiming(1, half)), -1, false);
    return () => cancelAnimation(fade);
  }, [breathing, fade]);
  const perimeter = g.perimeter;
  const arcProps = useAnimatedProps(() => ({ strokeDashoffset: -phase.value * perimeter }), [perimeter]);
  const breatheStyle = useAnimatedStyle(() => ({ opacity: fade.value }));
  const edge = COMPOSER_LIGHT.width;
  const shape = { x: HALO_PAD + edge / 2, y: HALO_PAD + edge / 2, width: g.rw, height: g.rh, rx: g.rx, ry: g.rx, fill: 'none', strokeLinecap: 'round' };
  const arcLength = g.perimeter * COMPOSER_LIGHT.arc;
  const dash = `${arcLength} ${g.perimeter - arcLength}`;
  return (
    <Animated.View
      testID="composer-light-ring"
      style={[{ position: 'absolute', top: -HALO_PAD, left: -HALO_PAD, width: width + HALO_PAD * 2, height: height + HALO_PAD * 2 }, breatheStyle]}
    >
      <Svg width={width + HALO_PAD * 2} height={height + HALO_PAD * 2}>
        <Rect
          x={HALO_PAD - HALO_WIDTH / 2}
          y={HALO_PAD - HALO_WIDTH / 2}
          width={width + HALO_WIDTH}
          height={height + HALO_WIDTH}
          rx={g.rx + edge / 2 + HALO_WIDTH / 2}
          ry={g.rx + edge / 2 + HALO_WIDTH / 2}
          fill="none"
          stroke={wash}
          strokeWidth={HALO_WIDTH}
          strokeOpacity={COMPOSER_LIGHT.wash}
        />
        {travelling ? (
          <>
            <Rect {...shape} stroke={core} strokeWidth={edge} strokeOpacity={COMPOSER_LIGHT.track} />
            <AnimatedRect {...shape} stroke={core} strokeWidth={edge * 3} strokeOpacity={0.28} strokeDasharray={dash} animatedProps={arcProps} />
            <AnimatedRect {...shape} stroke={core} strokeWidth={edge} strokeDasharray={dash} animatedProps={arcProps} />
          </>
        ) : (
          <Rect {...shape} stroke={core} strokeWidth={edge} />
        )}
      </Svg>
    </Animated.View>
  );
}

export function ComposerLight({ light, accent = null }) {
  const { mode, colors } = useTheme();
  const reduceMotion = useReduceMotion();
  const appActive = useAppActive();
  const [size, setSize] = useState(null);
  const still = reduceMotion || !appActive;
  const own = accent && accent !== colors.accent && accent !== colors.ink3 ? accent : null;
  const { core, wash } = composerLightTones(own, mode, light.warm);
  const kind = still && light.kind === 'breathe' ? 'steady' : light.kind;
  return (
    <Animated.View
      testID="composer-light"
      pointerEvents="none"
      accessibilityElementsHidden
      importantForAccessibility="no-hide-descendants"
      entering={still ? undefined : FadeIn.duration(COMPOSER_LIGHT.enterMs)}
      exiting={still ? undefined : FadeOut.duration(COMPOSER_LIGHT.exitMs)}
      onLayout={(e) => {
        const { width, height } = e.nativeEvent.layout;
        setSize((cur) => (cur && cur.width === width && cur.height === height ? cur : { width, height }));
      }}
      style={FILL}
    >
      {size ? <LightRing width={size.width} height={size.height} kind={kind} core={core} wash={wash} still={still} /> : null}
    </Animated.View>
  );
}
