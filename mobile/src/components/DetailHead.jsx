import { useEffect, useRef, useState } from 'react';
import { Text, View } from 'react-native';
import { Pressable } from './Pressable';
import { mobile, space } from '../theme/tokens';
import { useTheme } from '../theme/ThemeContext';
import { code } from '../theme/code';
import { copyText } from '../lib/clipboard';
import { detailTitleStyle } from './detailTitle';
import { MorphIcon } from './MorphIcon';
import { useToast } from './Toast';

export const COPIED_MS = 1500;

export function DetailHead({ title, state = null, stateTone = null, id = null, right = null }) {
  const theme = useTheme();
  const { colors, fonts, fontSizes } = theme;
  const toast = useToast();
  const [copied, setCopied] = useState(false);
  const timer = useRef(null);
  useEffect(() => () => clearTimeout(timer.current), []);
  const copy = async () => {
    if (!(await copyText(id))) return;
    toast({ title: 'Copied', kind: 'success' });
    setCopied(true);
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setCopied(false), COPIED_MS);
  };
  return (
    <View style={{ flexDirection: 'row', alignItems: 'flex-start', gap: space.s2 }}>
      <View style={{ flex: 1, gap: space.s1 }}>
        <View style={{ flexDirection: 'row', alignItems: 'baseline', gap: space.s2, flexWrap: 'wrap' }}>
          <Text accessibilityRole="header" style={detailTitleStyle(theme)}>{title}</Text>
          {state ? (
            <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: stateTone === 'danger' ? colors.dangerText : colors.ink3 }}>{state}</Text>
          ) : null}
        </View>
        {id ? (
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.s1, marginVertical: -space.s4 }}>
            <Text selectable numberOfLines={1} style={{ flexShrink: 1, ...code(fonts, fontSizes.sm), color: colors.ink3 }}>{id}</Text>
            <Pressable
              accessibilityRole="button"
              accessibilityLabel={`Copy ${id}`}
              onPress={copy}
              style={{ width: mobile.tap, height: mobile.tap, alignItems: 'center', justifyContent: 'center' }}
            >
              <MorphIcon name={copied ? 'check' : 'copy'} size="xs" color={colors.ink3} />
            </Pressable>
          </View>
        ) : null}
      </View>
      {right}
    </View>
  );
}
