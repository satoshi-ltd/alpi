import { usePathname, useRouter } from 'expo-router';
import { useEffect, useMemo, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { Pressable } from '../../components/Pressable';
import { mobile, radii, space } from '../../theme/tokens';
import { recess } from '../../components/well';

import { FALLBACK_ACCENT } from '../../../../common/shapes.mjs';
import { CAP_CHOICES, DEFAULT_WAIT_SECONDS, WAIT_CHOICES, capLabel, runLimitParams, waitLabel } from '../../../../common/runLimits.mjs';
import { ActionSheet } from '../../components/ActionSheet';
import { Fold } from '../../components/Fold';
import { Field, FieldLabel } from '../../components/Field';
import { Icon } from '../../components/Icon';
import { Row, RowGroup, RowSeparator } from '../../components/Row';
import { Sheet } from '../../components/Sheet';
import { useToast } from '../../components/Toast';
import { useProfileSummaries, useWorkgroups } from '../../hooks/useDaemonData';
import { useProfile } from '../../hooks/useSubject';
import { useEndpoint } from '../../lib/EndpointContext';
import { openVerb } from '../../lib/panes';
import { usePane } from '../../nav/PaneContext';
import { useTheme } from '../../theme/ThemeContext';
import { code } from '../../theme/code';
import { profileLabel } from '../../lib/profileName';
import { toastFailed } from '../../../../common/toastSpec.mjs';

const CHIP_H = 32;
const CHIP_SLOP = (mobile.tap - CHIP_H) / 2;

export function CreateWorkgroupSheet({ open, onClose }) {
  const { colors, fonts, fontSizes } = useTheme();
  const router = useRouter();
  const pathname = usePathname();
  const { twoPane } = usePane();
  const toast = useToast();
  const { call } = useEndpoint();
  const summaries = useProfileSummaries();
  const wgs = useWorkgroups();

  const [hub, setHub] = useState(null);
  const [name, setName] = useState('');
  const [members, setMembers] = useState(() => new Set());
  const [briefing, setBriefing] = useState('');
  const [busy, setBusy] = useState(false);
  const [hubPickerOpen, setHubPickerOpen] = useState(false);
  const [waitSeconds, setWaitSeconds] = useState(null);
  const [budgetUsd, setBudgetUsd] = useState(null);
  const [limitPicker, setLimitPicker] = useState(null);

  const eligibleHubs = useMemo(
    () => (summaries.data?.profiles ?? []).filter((p) => (p.counts?.peers ?? p.peers?.length ?? 0) > 0),
    [summaries.data],
  );

  useEffect(() => {
    setHub(null);
    setName('');
    setBriefing('');
    setBusy(false);
    setHubPickerOpen(false);
    setWaitSeconds(null);
    setBudgetUsd(null);
    setLimitPicker(null);
  }, [open]);

  useEffect(() => {
    if (!open || hub || eligibleHubs.length === 0) return;
    setHub(eligibleHubs[0].name);
  }, [open, hub, eligibleHubs]);

  useEffect(() => { setMembers(new Set()); }, [hub]);

  const { profile: hubDetail } = useProfile(hub);
  const hubSummary = useMemo(
    () => eligibleHubs.find((p) => p.name === hub) ?? null,
    [eligibleHubs, hub],
  );
  const peers = hubDetail?.peers ?? [];

  const noHubs = !summaries.loading && eligibleHubs.length === 0;
  const ready = !!hub && name.trim().length > 0 && members.size > 0 && !busy;

  const toggleMember = (mid) => {
    const next = new Set(members);
    if (next.has(mid)) next.delete(mid);
    else next.add(mid);
    setMembers(next);
  };

  const create = async () => {
    if (!ready) return;
    setBusy(true);
    try {
      const result = await call('host.workgroup.create', {
        profile: hub,
        name: name.trim(),
        members: Array.from(members),
        briefing: briefing.trim() || undefined,
        ...runLimitParams({ waitSeconds, budgetUsd }),
      });
      const wgId = result?.wg_id ?? result?.id;
      // Refresh before navigating: /wg/<id> renders "not found" against a list that predates the create.
      await wgs.refresh?.()?.catch(() => {});
      toast({ title: `${name.trim()} created`, kind: 'success', subject: { kind: 'workgroup', name: name.trim(), profile: hub } });
      onClose?.();
      router[openVerb({ twoPane, pathname })](wgId ? `/wg/${wgId}` : '/');
    } catch (e) {
      toast(toastFailed('Couldn’t create the workgroup', e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="New workgroup"
      subtitle={noHubs ? undefined : 'Hub · name · members'}
      primaryAction={
        noHubs ? undefined : { label: 'Create', onPress: create, disabled: !ready, loading: busy }
      }
    >
      {noHubs ? (
        <View style={{ paddingHorizontal: space.s7, paddingVertical: space.s8, gap: space.s5 }}>
          <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.md, color: colors.ink2 }}>
            No profile has any ALP peers yet. A workgroup needs at least one peer to invite.
          </Text>
          <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink3 }}>
            Open a profile and add a peer from Settings · ALP, then come back here.
          </Text>
        </View>
      ) : (
        <ScrollView
          contentContainerStyle={{ paddingHorizontal: space.s7, paddingVertical: space.s8, gap: space.s9 }}
          keyboardShouldPersistTaps="handled"
        >
          <View style={{ gap: space.s3 }}>
            <FieldLabel>Hub</FieldLabel>
            <Pressable
              accessibilityLabel="Pick hub profile"
              onPress={() => setHubPickerOpen(true)}
              style={({ pressed }) => ({
                flexDirection: 'row',
                alignItems: 'center',
                gap: space.s4,
                backgroundColor: pressed ? colors.pressed : recess(colors),
                borderRadius: radii.pill,
                paddingHorizontal: space.s6,
                minHeight: mobile.tap,
              })}
            >
              {hubSummary ? (
                <>
                  <Fold shape={hubSummary.shape} color={hubSummary.accent ?? FALLBACK_ACCENT} />
                  <Text style={{ flex: 1, fontFamily: fonts.sans.regular, fontSize: fontSizes.md, color: colors.ink }}>
                    @{profileLabel(hubSummary.name)}
                  </Text>
                  {hubSummary.model ? (
                    <Text style={{ ...code(fonts, fontSizes.xs), color: colors.ink3 }}>
                      {hubSummary.model}
                    </Text>
                  ) : null}
                </>
              ) : (
                <Text style={{ flex: 1, fontFamily: fonts.sans.regular, fontSize: fontSizes.md, color: colors.ink3 }}>
                  Pick profile…
                </Text>
              )}
              <Icon name="chevron-down" size="md" color={colors.ink3} />
            </Pressable>
          </View>

          <Field
            label="Name"
            placeholder="team-alpha · roadmap · customers"
            value={name}
            onChangeText={(t) => setName(t.replace(/[^a-zA-Z0-9_-]/g, ''))}
            mono
            autoCapitalize="none"
            autoCorrect={false}
          />

          <View style={{ gap: space.s4 }}>
            <FieldLabel>Members — peers of @{hub ? profileLabel(hub) : '…'}</FieldLabel>
            {peers.length === 0 ? (
              <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink3 }}>
                @{profileLabel(hub)} has no peers yet. Add some in the profile's ALP settings first.
              </Text>
            ) : (
              <View style={{ flexDirection: 'row', flexWrap: 'wrap', gap: space.s3 }}>
                {peers.map((peer) => {
                  const on = members.has(peer.id);
                  const local = (summaries.data?.profiles ?? []).find((x) => x.pubkey_b64 === peer.pubkey);
                  const peerAccent = local?.accent ?? FALLBACK_ACCENT;
                  return (
                    <Pressable
                      key={peer.id}
                      accessibilityRole="checkbox"
                      accessibilityState={{ checked: on }}
                      accessibilityLabel={`@${peer.alias || peer.id}`}
                      onPress={() => toggleMember(peer.id)}
                      hitSlop={CHIP_SLOP}
                      style={{
                        flexDirection: 'row',
                        alignItems: 'center',
                        gap: space.s2,
                        paddingHorizontal: space.s5,
                        height: CHIP_H,
                        borderRadius: radii.pill,
                        backgroundColor: on ? `${peerAccent}33` : colors.hover,
                        borderWidth: on ? 1 : 0,
                        borderColor: on ? peerAccent : 'transparent',
                      }}
                    >
                      <Fold shape={local?.shape} color={peerAccent} />
                      <Text
                        style={{
                          fontFamily: fonts.sans.regular,
                          fontSize: fontSizes.sm,
                          color: on ? colors.ink : colors.ink2,
                        }}
                      >
                        @{peer.alias || peer.id}
                      </Text>
                    </Pressable>
                  );
                })}
              </View>
            )}
          </View>

          <View style={{ gap: space.s4 }}>
            <FieldLabel>Limits</FieldLabel>
            <RowGroup style={{ marginHorizontal: 0 }}>
              <Row
                label="Waits for members"
                helper="then the round goes on"
                value={waitLabel(waitSeconds ?? DEFAULT_WAIT_SECONDS)}
                onPress={() => setLimitPicker('wait')}
              />
              <RowSeparator />
              <Row
                label="Spend cap"
                helper="total the workgroup may spend"
                value={capLabel(budgetUsd)}
                onPress={() => setLimitPicker('cap')}
              />
            </RowGroup>
          </View>

          <Field
            label="Briefing (optional)"
            value={briefing}
            onChangeText={setBriefing}
            multiline
            rows={4}
            placeholder="what is this workgroup about? who does what?"
          />
        </ScrollView>
      )}

      <ActionSheet
        open={hubPickerOpen}
        onClose={() => setHubPickerOpen(false)}
        title="Pick hub profile"
        subtitle="workgroup hub"
        actions={eligibleHubs.map((p) => ({
          id: p.name,
          icon: <Fold shape={p.shape} color={p.accent ?? FALLBACK_ACCENT} size="md" />,
          label: `@${p.name}`,
          detail: p.model || undefined,
          selected: hub === p.name,
          onPress: () => setHub(p.name),
        }))}
      />

      <ActionSheet
        open={limitPicker !== null}
        onClose={() => setLimitPicker(null)}
        title={limitPicker === 'cap' ? 'Spend cap' : 'Waits for members'}
        subtitle={limitPicker === 'cap' ? 'total the workgroup may spend' : 'then the round goes on'}
        actions={
          limitPicker === 'cap'
            ? CAP_CHOICES.map((usd) => ({
                id: String(usd),
                label: capLabel(usd),
                selected: usd === budgetUsd,
                onPress: () => setBudgetUsd(usd),
              }))
            : WAIT_CHOICES.map((sec) => ({
                id: String(sec),
                label: waitLabel(sec),
                detail: sec === DEFAULT_WAIT_SECONDS ? 'default' : undefined,
                selected: sec === (waitSeconds ?? DEFAULT_WAIT_SECONDS),
                onPress: () => setWaitSeconds(sec),
              }))
        }
      />
    </Sheet>
  );
}
