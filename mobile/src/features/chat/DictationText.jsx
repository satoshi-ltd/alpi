import { useRef } from 'react';
import { ScrollView, Text } from 'react-native';

import { useTheme } from '../../theme/ThemeContext';

export function DictationText({ draft = '', live, size, lineHeight, maxHeight }) {
  const { colors, fonts } = useTheme();
  const scroll = useRef(null);
  const said = [draft.replace(/\s+$/, ''), live.final].filter(Boolean).join(' ');
  return (
    <ScrollView
      ref={scroll}
      testID="dictation-text"
      style={{ maxHeight, flexGrow: 0 }}
      showsVerticalScrollIndicator={false}
      onContentSizeChange={() => scroll.current?.scrollToEnd({ animated: false })}
    >
      <Text style={{ fontFamily: fonts.sans.regular, fontSize: size, lineHeight, color: colors.ink, includeFontPadding: false }}>
        {said}
        {said && live.open ? ' ' : ''}
        {live.open ? <Text style={{ color: colors.ink3 }}>{live.open}</Text> : null}
      </Text>
    </ScrollView>
  );
}
