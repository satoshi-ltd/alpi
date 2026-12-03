import { mixHex } from "../../../../common/color.mjs";
import { useEffect, useMemo, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { Pressable } from '../../components/Pressable';

import { Icon } from '../../components/Icon';
import { Sheet } from '../../components/Sheet';
import { success, warning } from '../../lib/haptics';
import { lineHeights, radii, space, alpha } from '../../theme/tokens';
import { recess } from '../../components/well';
import { useTheme } from '../../theme/ThemeContext';
import { useApprovalQueue } from './useApprovalQueue';
import { Fold } from '../../components/Fold';
import { useProfileSummaries } from '../../hooks/useDaemonData';
import { profileLabel } from '../../lib/profileName';
import { code } from '../../theme/code';
import { useScreenInterval } from '../../lib/appActive';

const ALLOW_CHOICES = [
  { value: 'once',    label: 'Allow once',        hint: 'just this invocation' },
  { value: 'session', label: 'Allow this session', hint: 'remember until daemon restarts' },
  { value: 'always',  label: 'Always allow',       hint: 'add to allowlist' },
];

export function ApprovalSheet() {
  const { colors, fonts, fontSizes } = useTheme();
  const { current, busy, error, respond } = useApprovalQueue();
  const summaries = useProfileSummaries();
  const asker = summaries.data?.profiles?.find((p) => p.name === current?.profile);
  const [now, setNow] = useState(() => Date.now());
  const [outcome, setOutcome] = useState(null);

  useEffect(() => {
    setOutcome(null);
    if (current?.request_id) warning();
  }, [current?.request_id]);

  useScreenInterval(() => setNow(Date.now()), 1000, !!current?.deadline);

  const remaining = current?.deadline
    ? Math.max(0, Math.round((current.deadline - now) / 1000))
    : null;

  const severity = (current?.severity || 'caution').toLowerCase();
  const severityColor = severity === 'dangerous'
    ? colors.danger
    : severity === 'caution'
      ? colors.warning
      : colors.ink3;

  const eyebrow = useMemo(() => {
    if (!current) return null;
    return {
      sev: severity,
      tail: remaining !== null ? `auto-deny in ${remaining}s` : null,
    };
  }, [current, remaining, severity]);

  const choose = async (choice) => {
    if (busy) return;
    const approve = choice !== 'deny';
    setOutcome({ id: current.request_id, state: approve ? 'done' : 'idle' });
    if (approve) success();
    if (!(await respond(choice))) setOutcome(null);
  };
  const deny = () => choose('deny');

  return (
    <Sheet open={!!current} onClose={deny} maxHeight="78%" hideHeader dismissible={false}>
      {current ? (
        <View style={{ paddingHorizontal: space.s7, paddingTop: space.s1, paddingBottom: space.s8, gap: space.s6 }}>
          <View style={{ flexDirection: 'row', alignItems: 'flex-start', gap: space.s5 }}>
            <View style={{ flex: 1, gap: space.s2 }}>
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.s3 }}>
                {current.profile ? (
                  <>
                    <Fold shape={asker?.shape} color={asker?.accent ?? undefined} state={outcome?.id === current.request_id ? outcome.state : 'needs'} seed={current.profile} />
                    <Text style={{ fontFamily: fonts.sans.semibold, fontSize: fontSizes.md, color: colors.ink }}>
                      {profileLabel(current.profile)}
                    </Text>
                  </>
                ) : null}
                <Text numberOfLines={1} style={{ flexShrink: 1, fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink3 }}>
                  wants to run a command
                </Text>
                <View accessible accessibilityRole="image" accessibilityLabel="needs your approval">
                  <Icon name="triangle-alert" size="xs" color={colors.danger} />
                </View>
              </View>
              {eyebrow.tail ? (
                <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink3 }}>{eyebrow.tail.toLowerCase()}</Text>
              ) : null}
              <Text
                style={{
                  fontFamily: fonts.sans.bold,
                  fontSize: fontSizes.lg,
                  lineHeight: fontSizes.lg * lineHeights.normal,
                  color: colors.ink,
                }}
              >
                Allow this command?
              </Text>
            </View>
          </View>

          <View style={{ gap: space.s1 }}>
            <ScrollView
              style={{
                maxHeight: 160,
                backgroundColor: recess(colors),
                borderRadius: radii.surface,
              }}
              contentContainerStyle={{ paddingVertical: space.s5, paddingHorizontal: space.s6 }}
            >
              <Text style={{ ...code(fonts, fontSizes.lg), color: colors.ink }}>
                {current.command}
              </Text>
            </ScrollView>

            {current.cwd ? (
              <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.xs, color: colors.ink3 }}>
                cwd <Text style={{ color: colors.ink2 }}>{current.cwd}</Text>
              </Text>
            ) : null}
          </View>

          <View>
            {ALLOW_CHOICES.map((c) => (
              <Pressable
                key={c.value}
                disabled={busy}
                accessibilityRole="button"
                accessibilityLabel={`${c.label}, ${c.hint}`}
                accessibilityState={{ disabled: busy }}
                onPress={() => choose(c.value)}
                style={({ pressed }) => ({
                  paddingVertical: space.s5,
                  paddingHorizontal: space.s5,
                  borderRadius: radii.pill,
                  backgroundColor: pressed ? colors.pressed : 'transparent',
                  opacity: busy ? alpha.disabled : 1,
                })}
              >
                <Text
                  style={{
                    fontFamily: fonts.sans.semibold,
                    fontSize: fontSizes.lg,
                    lineHeight: fontSizes.lg * lineHeights.normal,
                    color: colors.ink,
                  }}
                >
                  {c.label}
                </Text>
                <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink3 }}>
                  {c.hint}
                </Text>
              </Pressable>
            ))}
          </View>

          <Pressable
            disabled={busy}
            accessibilityRole="button"
            accessibilityLabel="Deny"
            accessibilityState={{ disabled: busy }}
            onPress={deny}
            style={({ pressed }) => ({
              alignSelf: 'stretch',
              paddingVertical: space.s6,
              borderRadius: radii.pill,
              backgroundColor: pressed && !busy ? mixHex(colors.danger, 0.82, '#000000') : colors.danger,
              alignItems: 'center',
              opacity: busy ? alpha.disabled : 1,
            })}
          >
            <Text style={{ fontFamily: fonts.sans.semibold, fontSize: fontSizes.lg, color: colors.bgPane }}>
              Deny
            </Text>
          </Pressable>

          {error ? (
            <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.danger }}>
              {error}
            </Text>
          ) : null}
        </View>
      ) : null}
    </Sheet>
  );
}
