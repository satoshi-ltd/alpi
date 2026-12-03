import { useEffect, useState } from 'react';
import { Text, View } from 'react-native';

import { barCount, barHeight, dictationClock, meteringToLevel, pushLevel, timeLeft, WAVE_BAR, WAVE_BARS, WAVE_GAP, WAVE_MAX, WAVE_SAMPLE_MS } from '../../lib/dictation';
import { useReduceMotion } from '../../lib/reduceMotion';
import { useTheme } from '../../theme/ThemeContext';
import { radii, space } from '../../theme/tokens';

const ANNOUNCE = { starting: 'Starting the microphone', listening: 'Recording', transcribing: 'Transcribing…' };

export function DictationWave({ recorder = null, state = 'listening', level: fixedLevel = 0, seconds: fixedSeconds = 0 }) {
  const { colors, fonts, fontSizes } = useTheme();
  const reduceMotion = useReduceMotion();
  const [count, setCount] = useState(WAVE_BARS);
  const [history, setHistory] = useState(() => new Array(WAVE_BARS).fill(0));
  const [seconds, setSeconds] = useState(fixedSeconds);
  useEffect(() => {
    if (state !== 'listening' || !recorder?.getStatus) return undefined;
    const id = setInterval(() => {
      const st = recorder.getStatus();
      setSeconds(Math.floor((st?.durationMillis ?? 0) / 1000));
      if (!reduceMotion) setHistory((h) => pushLevel(h, meteringToLevel(st?.metering), count));
    }, WAVE_SAMPLE_MS);
    return () => clearInterval(id);
  }, [recorder, state, reduceMotion, count]);
  const shownSeconds = recorder ? seconds : fixedSeconds;
  const label = state === 'transcribing' ? 'Transcribing…' : null;
  const left = state === 'listening' ? timeLeft(shownSeconds) : null;
  const shown = reduceMotion ? [] : recorder ? history.slice(-count) : new Array(count).fill(fixedLevel);
  const bars = [...new Array(Math.max(0, count - shown.length)).fill(0), ...shown];
  return (
    <View
      testID="dictation-wave"
      accessible
      accessibilityRole="text"
      accessibilityLiveRegion="polite"
      accessibilityLabel={ANNOUNCE[state] ?? ''}
      style={{ flex: 1, minWidth: 0, alignSelf: 'center', flexDirection: 'row', alignItems: 'center', gap: space.s3, paddingHorizontal: space.s2 }}
    >
      {label ? (
        <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink3 }}>{label}</Text>
      ) : (
        <>
          <View
            onLayout={(e) => setCount(barCount(e.nativeEvent.layout.width))}
            style={{ flex: 1, minWidth: 0, height: WAVE_MAX, flexDirection: 'row', alignItems: 'center', justifyContent: 'flex-end', gap: WAVE_GAP, overflow: 'hidden' }}
          >
            {bars.map((v, i) => (
              <View key={i} style={{ width: WAVE_BAR, height: barHeight(v), borderRadius: radii.pill, backgroundColor: colors.ink3 }} />
            ))}
          </View>
          {left || reduceMotion ? (
            <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.xs, color: colors.ink3, fontVariant: ['tabular-nums'] }}>{left ?? dictationClock(shownSeconds)}</Text>
          ) : null}
        </>
      )}
    </View>
  );
}
