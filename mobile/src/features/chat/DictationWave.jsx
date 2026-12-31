import { useEffect, useState } from 'react';
import { Text, View } from 'react-native';
import Animated, { cancelAnimation, Easing, useAnimatedStyle, useSharedValue, withRepeat, withTiming } from 'react-native-reanimated';

import { barCount, barHeight, dictationClock, meteringToLevel, pushLevel, SLOW_MS, SWEEP_BAND, SWEEP_MS, timeLeft, WAVE_BAR, WAVE_BARS, WAVE_GAP, WAVE_MAX, WAVE_SAMPLE_MS } from '../../lib/dictation';
import { useReduceMotion } from '../../lib/reduceMotion';
import { useTheme } from '../../theme/ThemeContext';
import { alpha, radii, space } from '../../theme/tokens';

const COMPACT = 0.6;
const ANNOUNCE = { preparing: 'Downloading the speech model', starting: 'Starting the microphone', listening: 'Recording', transcribing: 'Transcribing…' };

function Bars({ bars, color, dim = 1, scale = 1 }) {
  return (
    <View style={{ flex: 1, height: WAVE_MAX * scale, flexDirection: 'row', alignItems: 'center', justifyContent: 'flex-end', gap: WAVE_GAP, opacity: dim }}>
      {bars.map((v, i) => (
        <View key={i} style={{ width: WAVE_BAR, height: barHeight(v * scale), borderRadius: radii.pill, backgroundColor: color }} />
      ))}
    </View>
  );
}

export function DictationWave({ recorder = null, state = 'listening', level: fixedLevel = 0, seconds: fixedSeconds = 0, progress = 0, compact = false }) {
  const { colors, fonts, fontSizes } = useTheme();
  const reduceMotion = useReduceMotion();
  const [count, setCount] = useState(WAVE_BARS);
  const [width, setWidth] = useState(0);
  const [history, setHistory] = useState(() => new Array(WAVE_BARS).fill(0));
  const [seconds, setSeconds] = useState(fixedSeconds);
  const [slow, setSlow] = useState(false);
  const working = state === 'transcribing';
  const preparing = state === 'preparing';
  const scale = compact ? COMPACT : 1;
  const sweep = useSharedValue(0);

  useEffect(() => {
    if (state !== 'listening' || !recorder?.getStatus) return undefined;
    const id = setInterval(() => {
      const st = recorder.getStatus();
      setSeconds(Math.floor((st?.durationMillis ?? 0) / 1000));
      if (!reduceMotion) setHistory((h) => pushLevel(h, meteringToLevel(st?.metering), count));
    }, WAVE_SAMPLE_MS);
    return () => clearInterval(id);
  }, [recorder, state, reduceMotion, count]);

  useEffect(() => {
    setSlow(false);
    if (!working) return undefined;
    const t = setTimeout(() => setSlow(true), SLOW_MS);
    return () => clearTimeout(t);
  }, [working]);

  useEffect(() => {
    if (!working || reduceMotion) return undefined;
    sweep.value = 0;
    sweep.value = withRepeat(withTiming(1, { duration: SWEEP_MS, easing: Easing.linear }), -1, false);
    return () => cancelAnimation(sweep);
  }, [working, reduceMotion, sweep]);

  const travel = useAnimatedStyle(() => ({ transform: [{ translateX: sweep.value * (width + SWEEP_BAND) - SWEEP_BAND }] }));
  const counter = useAnimatedStyle(() => ({ transform: [{ translateX: SWEEP_BAND - sweep.value * (width + SWEEP_BAND) }] }));

  const shownSeconds = recorder ? seconds : fixedSeconds;
  const left = state === 'listening' ? timeLeft(shownSeconds) : null;
  const shown = reduceMotion && !working ? [] : recorder ? history.slice(-count) : new Array(count).fill(fixedLevel);
  const bars = [...new Array(Math.max(0, count - shown.length)).fill(0), ...shown];
  const note = preparing ? `Downloading speech model · ${Math.round(progress * 100)}%` : working ? (slow ? `Still transcribing · ${dictationClock(shownSeconds)} of audio` : null) : left ?? (reduceMotion ? dictationClock(shownSeconds) : null);
  return (
    <View
      testID="dictation-wave"
      accessible
      accessibilityRole="text"
      accessibilityLiveRegion="polite"
      accessibilityLabel={ANNOUNCE[state] ?? ''}
      style={{ ...(compact ? { alignSelf: 'stretch' } : { flex: 1, alignSelf: 'center' }), minWidth: 0, flexDirection: 'row', alignItems: 'center', gap: space.s3, paddingHorizontal: compact ? 0 : space.s2 }}
    >
      {preparing ? null : <View
        onLayout={(e) => {
          setWidth(e.nativeEvent.layout.width);
          setCount(barCount(e.nativeEvent.layout.width));
        }}
        style={{ flex: 1, minWidth: 0, height: WAVE_MAX * scale, flexDirection: 'row', overflow: 'hidden' }}
      >
        <Bars bars={bars} color={colors.ink3} dim={working ? alpha.muted : 1} scale={scale} />
        {working && !reduceMotion && width > 0 ? (
          <Animated.View testID="dictation-sweep" style={[{ position: 'absolute', top: 0, left: 0, width: SWEEP_BAND, height: WAVE_MAX * scale, overflow: 'hidden' }, travel]}>
            <Animated.View style={[{ position: 'absolute', top: 0, left: 0, width, height: WAVE_MAX * scale, flexDirection: 'row' }, counter]}>
              <Bars bars={bars} color={colors.ink} scale={scale} />
            </Animated.View>
          </Animated.View>
        ) : null}
      </View>}
      {note ? (
        <Text numberOfLines={1} style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.xs, color: colors.ink3, fontVariant: ['tabular-nums'] }}>{note}</Text>
      ) : null}
    </View>
  );
}
