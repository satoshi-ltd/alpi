import { StyleSheet, Text, View } from 'react-native';
import { Pressable } from '../../components/Pressable';
import { radii, space } from '../../theme/tokens';

import { Fold } from '../../components/Fold';
import { Icon } from '../../components/Icon';
import { PHASE_RING, phaseGround } from '../../../../common/pipelinePhases.mjs';
import { useTheme } from '../../theme/ThemeContext';

const STATE_WORD = { current: 'running', skipped: 'skipped', blocked: 'blocked' };

const STYLES = StyleSheet.create({
  chip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: space.s2,
    paddingHorizontal: space.s4,
    borderRadius: radii.pill,
  },
  ring: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    borderRadius: radii.pill,
  },
});

export function PhaseChevron() {
  const { colors } = useTheme();
  return (
    <View accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
      <Icon name="chevron-right" size="xs" color={colors.ink3} />
    </View>
  );
}

export function phaseLabel(chip) {
  const word = STATE_WORD[chip.state] ?? chip.state;
  return [`#${chip.slug}`, chip.owner ? `@${chip.owner}` : null, chip.assignee ? `→ @${chip.assignee}` : null, word].filter(Boolean).join(' · ');
}

export function PhaseMark({ name, profileOf, pulse = false, size = 12 }) {
  if (!name) return null;
  const profile = profileOf?.(name);
  if (!profile) return <Fold shape="round" size={size} unfolded />;
  return <Fold shape={profile.shape} color={profile.accent} size={size} pulse={pulse} />;
}

export function PhaseChip({ chip, profileOf, height = 28, onPress, hint, testID }) {
  const { colors, fonts, fontSizes } = useTheme();
  const blocked = chip.state === 'blocked';
  const working = chip.state === 'current';
  const ground = phaseGround(chip.state, colors) ?? (working ? colors.selected : chip.state === 'pending' ? 'transparent' : colors.hover);
  const [ringToken, ringWidth] = PHASE_RING.blocked;
  const Wrapper = onPress ? Pressable : View;
  return (
    <Wrapper
      testID={testID ?? `phase-${chip.slug}`}
      accessible
      accessibilityRole={onPress ? 'button' : undefined}
      accessibilityLabel={phaseLabel(chip)}
      accessibilityHint={hint}
      onPress={onPress}
      style={[STYLES.chip, { minHeight: height, backgroundColor: ground }]}
    >
      {blocked ? <View pointerEvents="none" testID="phase-ring" style={[STYLES.ring, { borderWidth: ringWidth, borderColor: colors[ringToken] }]} /> : null}
      <PhaseMark name={chip.owner} profileOf={profileOf} pulse={working && !chip.assignee} />
      <Text
        style={{
          fontFamily: working || blocked ? fonts.sans.semibold : fonts.sans.regular,
          fontSize: fontSizes.sm,
          color: chip.state === 'pending' || chip.state === 'skipped' ? colors.ink3 : colors.ink,
          textDecorationLine: chip.state === 'skipped' ? 'line-through' : 'none',
        }}
      >
        #{chip.slug}
      </Text>
      {chip.assignee ? (
        <>
          <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.xs, color: colors.ink3 }}>→</Text>
          <PhaseMark name={chip.assignee} profileOf={profileOf} pulse={working} />
          <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink }}>@{chip.assignee}</Text>
        </>
      ) : null}
    </Wrapper>
  );
}
