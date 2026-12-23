import { useEffect, useRef, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { Pressable } from '../../components/Pressable';
import { mobile, radii, space } from '../../theme/tokens';

import { EdgeFade } from '../../components/EdgeFade';
import { Eyebrow } from '../../components/Eyebrow';
import { Icon } from '../../components/Icon';
import { scrollEdges } from '../../lib/scrollEdges';
import { dotShape } from '../../components/dotShape';
import { useTheme } from '../../theme/ThemeContext';
import { TO_FIX } from '../../../../common/attention.mjs';
import { SETTINGS_SECTIONS } from '../../../../common/settingsMap.mjs';
import { summaryRows } from './jumpSections';

export const STRIP_PAD = space.s3;
export const CHIP_PAD = 10;
export const CHIP_GAP = 0;

export function chipScrollX(box, viewWidth) {
  if (!box || !(viewWidth > 0)) return null;
  return Math.max(0, Math.round(box.x - (viewWidth - box.width) / 2));
}

export function JumpChips({ current, onJump }) {
  const { colors, fonts, fontSizes } = useTheme();
  const strip = useRef(null);
  const boxes = useRef({});
  const viewWidth = useRef(0);
  const [edges, setEdges] = useState({ left: false, right: false });
  const frame = useRef({ x: 0, content: 0 });
  const refresh = () => setEdges(scrollEdges({
    contentOffset: { x: frame.current.x },
    contentSize: { width: frame.current.content },
    layoutMeasurement: { width: viewWidth.current },
  }));
  useEffect(() => {
    const x = chipScrollX(boxes.current[current], viewWidth.current);
    if (x !== null) strip.current?.scrollTo({ x, animated: true });
  }, [current]);
  return (
    <View style={{ backgroundColor: colors.bg }}>
      <ScrollView
        ref={strip}
        horizontal
        showsHorizontalScrollIndicator={false}
        scrollEventThrottle={16}
        onScroll={(e) => { frame.current.x = e.nativeEvent.contentOffset.x; refresh(); }}
        onContentSizeChange={(w) => { frame.current.content = w; refresh(); }}
        onLayout={(e) => { viewWidth.current = e.nativeEvent.layout.width; refresh(); }}
        contentContainerStyle={{ paddingHorizontal: STRIP_PAD, gap: CHIP_GAP }}
      >
        {SETTINGS_SECTIONS.map((section) => {
          const on = section.id === current;
          return (
            <Pressable
              key={section.id}
              onLayout={(e) => { boxes.current[section.id] = e.nativeEvent.layout; }}
              onPress={() => onJump(section.id)}
              accessibilityRole="button"
              accessibilityLabel={`Go to ${section.label}`}
              accessibilityState={{ selected: on }}
              style={{ minHeight: mobile.tap, paddingHorizontal: CHIP_PAD, justifyContent: 'center', borderRadius: radii.pill, backgroundColor: on ? colors.selected : 'transparent' }}
            >
              <Text style={{ fontFamily: on ? fonts.sans.semibold : fonts.sans.regular, fontSize: fontSizes.md, color: on ? colors.ink : colors.ink2 }}>{section.label}</Text>
            </Pressable>
          );
        })}
      </ScrollView>
      {edges.left ? <EdgeFade side="left" color={colors.bg} /> : null}
      {edges.right ? <EdgeFade side="right" color={colors.bg} /> : null}
    </View>
  );
}

export function AttentionSummary({ att, onJump }) {
  const { colors, fonts, fontSizes } = useTheme();
  const rows = summaryRows(att);
  if (!rows.length) return null;
  return (
    <View accessibilityRole="summary" style={{ marginHorizontal: space.s7, marginTop: space.s6, paddingTop: space.s5, paddingHorizontal: space.s7, borderRadius: radii.surface, backgroundColor: colors.hover }}>
      <Eyebrow color={colors.dangerText ?? colors.danger}>{`${TO_FIX} · ${rows.length}`}</Eyebrow>
      {rows.map((row) => (
        <Pressable
          key={row.id}
          onPress={() => onJump(row.section)}
          accessibilityRole="button"
          accessibilityLabel={`${row.text}, ${row.label}`}
          style={{ minHeight: mobile.tap, flexDirection: 'row', alignItems: 'center', gap: space.s4 }}
        >
          <View style={{ ...dotShape('sm'), backgroundColor: colors.danger }} />
          <Text style={{ flex: 1, fontFamily: fonts.sans.regular, fontSize: fontSizes.md, color: colors.ink }}>{row.text}</Text>
          <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.xs, color: colors.ink3 }}>{row.label}</Text>
          <Icon name="chevron-right" size="xs" color={colors.ink4} />
        </Pressable>
      ))}
    </View>
  );
}
