import { useState } from 'react';
import { Text, View } from 'react-native';
import { Pressable } from './Pressable';

import { LEGACY_EFFORTS, effortAt, effortLabel, effortOptions } from '../../../common/reasoningEfforts.mjs';
import { selection } from '../lib/haptics';
import { useTheme } from '../theme/ThemeContext';
import { mobile, radii, space } from '../theme/tokens';

const KNOB = 28;

export function EffortSlider({ value = '', levels = LEGACY_EFFORTS, accent = null, onChange, captions = false }) {
  const { colors, shadow, fonts, fontSizes } = useTheme();
  const [width, setWidth] = useState(0);
  const [preview, setPreview] = useState(null);
  const shown = preview ?? value ?? '';
  const at = levels.indexOf(shown);
  const last = levels.length - 1;
  const offset = (i) => (last > 0 ? (i / last) * Math.max(width - KNOB, 0) : 0);

  const levelAt = (x) => (width > 0 ? effortAt(x / width, levels) : null);
  const track = (x) => {
    const level = levelAt(x);
    if (level != null && level !== shown) {
      selection();
      setPreview(level);
    }
  };
  const commit = (level) => {
    setPreview(null);
    if (level != null && level !== (value ?? '')) onChange?.(level);
  };
  const step = (delta) => {
    if (at < 0 && delta < 0) return;
    commit(levels[Math.min(Math.max(at + delta, 0), last)]);
  };

  return (
    <View style={{ gap: space.s3 }}>
      <View style={{ flexDirection: 'row', alignItems: 'baseline', justifyContent: 'space-between' }}>
        <Text style={{ fontFamily: fonts.sans.semibold, fontSize: fontSizes.md, color: colors.ink }}>{effortLabel(shown)}</Text>
        {value ? (
          <Pressable onPress={() => commit('')} accessibilityRole="button" hitSlop={14}>
            <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink3 }}>Use default</Text>
          </Pressable>
        ) : (
          <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink3 }}>provider decides</Text>
        )}
      </View>
      <View
        accessible
        accessibilityRole="adjustable"
        accessibilityLabel="Reasoning effort"
        accessibilityValue={{ text: effortLabel(shown) }}
        accessibilityActions={[{ name: 'increment' }, { name: 'decrement' }]}
        onAccessibilityAction={(event) => step(event.nativeEvent.actionName === 'increment' ? 1 : -1)}
        onLayout={(event) => setWidth(event.nativeEvent.layout.width)}
        onStartShouldSetResponder={() => true}
        onMoveShouldSetResponder={() => true}
        onResponderTerminationRequest={() => false}
        onResponderGrant={(event) => track(event.nativeEvent.locationX)}
        onResponderMove={(event) => track(event.nativeEvent.locationX)}
        onResponderRelease={(event) => commit(levelAt(event.nativeEvent.locationX) ?? preview)}
        onResponderTerminate={() => setPreview(null)}
        style={{ height: mobile.tap, justifyContent: 'center' }}
      >
        <View pointerEvents="none" style={{ height: KNOB, borderRadius: radii.pill, backgroundColor: colors.fill }}>
          {at >= 0 ? (
            <View pointerEvents="none" style={{ position: 'absolute', left: 0, top: 0, bottom: 0, width: offset(at) + KNOB, borderRadius: radii.pill, backgroundColor: accent ?? colors.accent }} />
          ) : null}
          {levels.map((level, i) => (i === at ? null : (
            <View
              key={level}
              pointerEvents="none"
              style={{ position: 'absolute', top: KNOB / 2 - 2, left: offset(i) + KNOB / 2 - 2, width: 4, height: 4, borderRadius: radii.pill, backgroundColor: at >= 0 && i < at ? colors.bgPane : colors.ink3, opacity: at >= 0 && i < at ? 0.7 : 1 }}
            />
          )))}
          {at >= 0 ? (
            <View pointerEvents="none" style={[{ position: 'absolute', top: 0, left: offset(at), width: KNOB, height: KNOB, borderRadius: radii.pill, backgroundColor: colors.bgPane }, shadow?.popover]} />
          ) : null}
        </View>
      </View>
      {captions && shown ? (
        <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink3 }}>{effortOptions(levels).find((opt) => opt.value === shown)?.caption}</Text>
      ) : null}
    </View>
  );
}
