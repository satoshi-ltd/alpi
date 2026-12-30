import { useEffect, useRef, useState } from 'react';
import { Animated, StyleSheet } from 'react-native';
import { Pressable } from '../../components/Pressable';
import { radii, space } from '../../theme/tokens';
import { subscribeReadAloud, clearReadAloud } from '../../lib/readAloud';
import { PULSE_HALF_MS } from '../../lib/pulse';
import { useReduceMotion } from '../../lib/reduceMotion';

function Bar({ accent, delay, still }) {
  const h = useRef(new Animated.Value(still ? 9 : 4)).current;
  useEffect(() => {
    if (still) {
      h.setValue?.(9);
      return undefined;
    }
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(h, { toValue: 14, duration: PULSE_HALF_MS, delay, useNativeDriver: false }),
        Animated.timing(h, { toValue: 4, duration: PULSE_HALF_MS, useNativeDriver: false }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [h, delay, still]);
  return <Animated.View style={[styles.bar, { height: h, backgroundColor: accent }]} />;
}

export function SoundWave({ accent, floating = false }) {
  const [state, setState] = useState(null);
  const still = useReduceMotion();
  useEffect(
    () => subscribeReadAloud((s) =>
      setState(s?.kind === 'playing' || s?.kind === 'loading' ? s : null)),
    [],
  );
  if (!state) return null;
  const c = state.accent || accent;
  return (
    <Pressable onPress={clearReadAloud} hitSlop={floating ? 0 : { top: 13, bottom: 13, left: 12, right: 12 }} accessibilityRole="button" accessibilityLabel="Silence read-aloud" style={[styles.wave, floating && { width: 44, height: 44, justifyContent: 'center' }]}>
      <Bar accent={c} delay={0} still={still} />
      <Bar accent={c} delay={150} still={still} />
      <Bar accent={c} delay={300} still={still} />
    </Pressable>
  );
}

const styles = StyleSheet.create({
  wave: { flexDirection: 'row', alignItems: 'center', gap: 2, height: 18, paddingHorizontal: space.s2 },
  bar: { width: 2.5, borderRadius: radii.pill },
});
