import { Fragment } from 'react';
import { Text, View, useWindowDimensions } from 'react-native';
import Animated, { withSpring } from 'react-native-reanimated';
import { Pressable } from '../../components/Pressable';
import { mobile, space } from '../../theme/tokens';

import { Eyebrow } from '../../components/Eyebrow';
import { Icon } from '../../components/Icon';
import { useProfileSummaries } from '../../hooks/useDaemonData';
import { useTheme } from '../../theme/ThemeContext';
import { SURFACE_SPRING } from '../../lib/springs';
import { useReduceMotion } from '../../lib/reduceMotion';
import { ActivityRow, failedJobRow, needsYouRow, rowOwner } from '../shell/ActivityList';
import { failedJobs } from '../../../../common/activityGroups.mjs';
import { NEEDS_YOU, TO_FIX } from '../../../../common/attention.mjs';

export const BAND_MAX = 3;

const SHORT_SCREEN = 520;
const LARGE_TEXT = 1.15;

export function bandMax({ height, fontScale }) {
  return height < SHORT_SCREEN || fontScale > LARGE_TEXT ? 1 : BAND_MAX;
}

export function growOpen(values) {
  'worklet';
  return {
    initialValues: { height: 0, opacity: 0 },
    animations: { height: withSpring(values.targetHeight, SURFACE_SPRING), opacity: withSpring(1, SURFACE_SPRING) },
  };
}

export function collapse(values) {
  'worklet';
  return {
    initialValues: { height: values.currentHeight, opacity: 1 },
    animations: { height: withSpring(0, SURFACE_SPRING), opacity: withSpring(0, SURFACE_SPRING) },
  };
}

export function bandOf(activity, nowSec = Date.now() / 1000, max = BAND_MAX) {
  const needs = activity.needsYou.map((item) => needsYouRow(item, nowSec));
  const fix = failedJobs(activity).map((job) => failedJobRow(job, nowSec));
  const asked = needs.slice(0, fix.length && max > 1 ? max - 1 : max);
  const groups = [
    { id: 'needs', label: NEEDS_YOU, total: needs.length, rows: asked },
    { id: 'fix', label: TO_FIX, total: fix.length, rows: fix.slice(0, max - asked.length) },
  ].filter((group) => group.total > 0);
  return groups.length ? groups : null;
}

export function NeedsYouBand({ activity, onOpen, onRun, onOpenActivity, nowSec }) {
  const { colors, fonts, fontSizes } = useTheme();
  const reduceMotion = useReduceMotion();
  const summaries = useProfileSummaries();
  const { height, fontScale } = useWindowDimensions();
  const band = activity ? bandOf(activity, nowSec, bandMax({ height, fontScale })) : null;
  if (!band) return null;
  const byName = Object.fromEntries((summaries.data?.profiles ?? []).map((p) => [p.name, p]));
  return (
    <Animated.View
      testID="needs-you-band"
      entering={reduceMotion ? undefined : growOpen}
      exiting={reduceMotion ? undefined : collapse}
      accessibilityRole="list"
      style={{ backgroundColor: colors.hover, overflow: 'hidden' }}
    >
      {band.map((group, index) => (
        <Fragment key={group.id}>
          <View style={{ flexDirection: 'row', alignItems: 'center', paddingLeft: space.s7, paddingTop: space.s3, paddingBottom: group.rows.length ? 0 : space.s3 }}>
            <Eyebrow color={group.id === 'needs' ? colors.warningText ?? colors.warning : colors.dangerText ?? colors.danger} style={{ flex: 1 }}>{`${group.label} · ${group.total}`}</Eyebrow>
            {onOpenActivity && index === 0 ? (
              <Pressable
                onPress={onOpenActivity}
                accessibilityRole="button"
                accessibilityLabel={['Activity', ...band.map((g) => `${g.total} ${g.id === 'needs' ? 'waiting' : 'to fix'}`)].join(', ')}
                style={{ minHeight: mobile.tap, flexDirection: 'row', alignItems: 'center', gap: space.s1, paddingHorizontal: space.s7, marginTop: -space.s3 }}
              >
                <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.xs, color: colors.ink3 }}>Activity</Text>
                <Icon name="chevron-right" size="xs" color={colors.ink4} />
              </Pressable>
            ) : null}
          </View>
          {group.rows.map((row) => <ActivityRow key={row.key} row={row} onPress={onOpen} onRun={onRun} who={rowOwner(row, byName)} />)}
        </Fragment>
      ))}
    </Animated.View>
  );
}
