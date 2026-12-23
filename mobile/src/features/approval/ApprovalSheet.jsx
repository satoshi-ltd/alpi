import { useEffect, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { Button } from '../../components/Button';
import { Pressable } from '../../components/Pressable';

import { Sheet } from '../../components/Sheet';
import { useToast } from '../../components/Toast';
import { success, warning } from '../../lib/haptics';
import { alpha, lineHeights, mobile, radii, space } from '../../theme/tokens';
import { recess } from '../../components/well';
import { useTheme } from '../../theme/ThemeContext';
import { useJustShown } from '../../hooks/useAnswering';
import { useApprovalQueue } from './useApprovalQueue';
import { AskHead } from './AskHead';
import { useProfileSummaries } from '../../hooks/useDaemonData';
import { useCanAdminEarly } from '../../hooks/useActiveRole';
import { profileLabel } from '../../lib/profileName';
import { code } from '../../theme/code';
import { useScreenInterval } from '../../lib/appActive';
import { askReason, parkedNote, standingAnswers, standingCopy, stopAsking } from '../../../../common/approval.mjs';
import { toastFailed } from '../../../../common/toastSpec.mjs';

export function ApprovalSheet() {
  const { colors, fonts, fontSizes } = useTheme();
  const manages = useCanAdminEarly();
  const toast = useToast();
  const { current, busy, error, respond, later } = useApprovalQueue({
    onRejected: (reason, request) => toast(toastFailed('That answer came too late', reason, { subject: request.profile })),
  });
  const summaries = useProfileSummaries();
  const asker = summaries.data?.profiles?.find((p) => p.name === current?.profile);
  const [now, setNow] = useState(() => Date.now());
  const [outcome, setOutcome] = useState(null);
  const parked = !!current?.parked;
  const justShown = useJustShown(current?.request_id ?? null);

  useEffect(() => {
    setOutcome(null);
    if (current?.request_id && !current.parked) warning();
  }, [current?.request_id]); // eslint-disable-line react-hooks/exhaustive-deps

  useScreenInterval(() => setNow(Date.now()), 1000, !!current?.deadline && !parked);

  const remaining = current?.deadline
    ? Math.max(0, Math.round((current.deadline - now) / 1000))
    : null;

  const choose = async (choice) => {
    if (busy || justShown()) return;
    const approve = choice !== 'deny';
    const id = current.request_id;
    setOutcome({ id, state: approve ? 'done' : 'idle' });
    if (approve) success();
    if (!(await respond(choice))) setOutcome((shown) => (shown?.id === id ? null : shown));
  };
  const deny = () => choose('deny');
  // A parked request keeps waiting, so leaving it answers nothing; leaving a live one denies it.
  const dismiss = parked ? () => { if (!busy) later(); } : deny;

  const profile = profileLabel(current?.profile ?? '') || 'this profile';
  const standing = standingAnswers(current).map((answer) =>
    standingCopy(answer, { profile, manages, listed: Array.isArray(current?.grants) }));
  const reason = askReason(current?.pattern);
  const aside = { fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, lineHeight: fontSizes.sm * lineHeights.normal, color: colors.ink2 };

  return (
    <Sheet open={!!current} itemKey={current?.request_id} onClose={dismiss} maxHeight="78%" hideHeader dismissible={parked && !busy}>
      {current ? (
        <ScrollView contentContainerStyle={{ paddingHorizontal: space.s7, paddingTop: space.s1, paddingBottom: space.s8, gap: space.s6 }}>
          <AskHead
            request={current}
            asker={asker}
            state={outcome?.id === current.request_id ? outcome.state : 'needs'}
            timing={remaining === null ? null : `denied in ${remaining} s`}
          />

          <View style={{ gap: space.s1 }}>
            <ScrollView
              nestedScrollEnabled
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

          {reason ? <Text style={aside}>{reason}</Text> : null}
          {parked ? <Text style={aside}>{parkedNote(current)}</Text> : null}

          <View style={{ flexDirection: 'row', gap: space.s5 }}>
            <View style={{ flex: 1 }}>
              <Button title="Deny" variant="secondary" size="lg" fullWidth disabled={busy} onPress={deny} />
            </View>
            <View style={{ flex: 1 }}>
              <Button title={parked ? 'Allow and run' : 'Allow once'} variant="primary" size="lg" fullWidth disabled={busy} onPress={() => choose('once')} />
            </View>
          </View>
          {parked ? <Button title="Decide later" variant="ghost" size="lg" fullWidth disabled={busy} onPress={later} /> : null}

          {standing.length ? (
            <View style={{ gap: space.s3 }}>
              <Text style={{ fontFamily: fonts.sans.medium, fontSize: fontSizes.sm, lineHeight: fontSizes.sm * lineHeights.normal, color: colors.ink2 }}>
                {stopAsking(current.pattern, profile)}
              </Text>
              <View style={{ borderRadius: radii.surface, backgroundColor: recess(colors), overflow: 'hidden' }}>
                {standing.map((option) => (
                  <Pressable
                    key={option.value}
                    disabled={busy}
                    accessibilityRole="button"
                    accessibilityLabel={`${stopAsking(current.pattern, profile)}, ${option.label}, ${option.hint}`}
                    accessibilityState={{ disabled: busy }}
                    onPress={() => choose(option.value)}
                    style={({ pressed }) => ({
                      minHeight: mobile.tap,
                      justifyContent: 'center',
                      gap: space.s1,
                      paddingVertical: space.s4,
                      paddingHorizontal: space.s6,
                      backgroundColor: pressed ? colors.pressed : 'transparent',
                      opacity: busy ? alpha.disabled : 1,
                    })}
                  >
                    <Text style={{ fontFamily: fonts.sans.medium, fontSize: fontSizes.md, lineHeight: fontSizes.md * lineHeights.normal, color: colors.ink }}>
                      {option.label}
                    </Text>
                    <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink3 }}>
                      {option.hint}
                    </Text>
                  </Pressable>
                ))}
              </View>
            </View>
          ) : null}

          {error ? (
            <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.danger }}>
              {error}
            </Text>
          ) : null}
        </ScrollView>
      ) : null}
    </Sheet>
  );
}
