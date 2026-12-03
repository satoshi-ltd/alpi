// wg.members is a count; roster from host.workgroup.members → [{pubkey, bio, voice, joined}]. pubkey → @name via hub.peers + local profiles, else truncated.

import { useLocalSearchParams, useRouter } from 'expo-router';
import { DeadEnd } from '../../../src/components/DeadEnd';
import { useEffect, useMemo, useState } from 'react';
import { ScrollView, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { radii, space, tracking } from '../../../src/theme/tokens';

import { toUsageDays } from '../../../../common/usage.mjs';
import { ActionSheet } from '../../../src/components/ActionSheet';
import { Button } from '../../../src/components/Button';
import { FALLBACK_ACCENT, WORKGROUP_SHAPE } from '../../../../common/shapes.mjs';
import { Fold } from '../../../src/components/Fold';
import { Icon } from '../../../src/components/Icon';
import { Toggle } from '../../../src/components/Toggle';
import { Pill } from '../../../src/components/Pill';
import { Row, RowGroup, RowSeparator, SectionHeader, SettingsBand } from '../../../src/components/Row';
import { ScreenHeader } from '../../../src/components/ScreenHeader';
import { SettingsSkeleton } from '../../../src/components/SettingsSkeleton';
import { UsageChart } from '../../../src/components/UsageChart';
import { useToast } from '../../../src/components/Toast';
import { Bold, Code, ConfirmDialog } from '../../../src/components/ConfirmDialog';
import { useBack } from '../../../src/hooks/useBack';
import { usePullRefresh } from '../../../src/hooks/usePullRefresh';
import { staleInbox, useProfileSummaries, useWorkgroupMembers, useWorkgroupTasks, useWorkgroupUsage } from '../../../src/hooks/useDaemonData';
import { MemberCard } from '../../../src/features/workgroups/MemberCard';
import { hasPhaseOwners, orderedPipelines, ownedPhases, sameName } from '../../../../common/pipelinePhases.mjs';
import { accentLookup, pipelineRunMark, workgroupMarkAccent } from '../../../../common/workgroupMarkState.mjs';
import { useProfile, useWorkgroup } from '../../../src/hooks/useSubject';
import { copyText } from '../../../src/lib/clipboard';
import { useEndpoint } from '../../../src/lib/EndpointContext';
import { EditBudgetSheet } from '../../../src/features/sheets/EditBudgetSheet';
import { PipelinesSection } from '../../../src/features/workgroups/PipelinesSection';
import { settingsContentStyle } from '../../../src/lib/panes';
import { usePane } from '../../../src/nav/PaneContext';
import { useTheme } from '../../../src/theme/ThemeContext';
import { AdminGuard } from '../../../src/components/AdminGuard';
import { EMPTY } from '../../../../common/emptyCopy.mjs';
import { workgroupWaitLabel } from '../../../../common/runLimits.mjs';
import { SubtitleSkeleton } from '../../../src/components/SubtitleSkeleton';
import { UsageSkeleton } from '../../../src/components/UsageSkeleton';
import { FadeIn } from '../../../src/components/FadeIn';
import { useSkeleton } from '../../../src/hooks/useSkeleton';
import { useReveal } from '../../../src/hooks/useReveal';
import { code } from '../../../src/theme/code';
import { toastFailed } from '../../../../common/toastSpec.mjs';
import { PullRefresh } from '../../../src/components/PullRefresh';


function shortPubkey(pk) {
  if (!pk) return '—';
  return `${pk.slice(0, 6)}…${pk.slice(-4)}`;
}

export function joinCommand(hubId, wgId) {
  return `alpi workgroup join ${hubId} ${wgId}`;
}

const WORKGROUP_DONE = { pause: 'Workgroup paused', resume: 'Workgroup resumed', leave: 'Left the workgroup' };
const WORKGROUP_VERB = { pause: 'pause the workgroup', resume: 'resume the workgroup', leave: 'leave the workgroup' };

export default function WorkgroupSettingsRoute() {
  return (
    <AdminGuard>
      <WorkgroupSettings />
    </AdminGuard>
  );
}

function WorkgroupSettings() {
  const { id, intent } = useLocalSearchParams();
  const router = useRouter();
  const goBack = useBack();
  const toast = useToast();
  const { call, endpoint } = useEndpoint();
  const { colors, fonts, fontSizes } = useTheme();
  const { twoPane } = usePane();
  const { workgroup: wg, loading, error: wgError, refresh } = useWorkgroup(id);
  const memberQuery = useWorkgroupMembers(wg?.profile, wg?.id);
  const usage = useWorkgroupUsage(wg?.profile, wg?.id);
  const hasPipelines = orderedPipelines(wg?.pipelines, wg?.launch_pipeline).length > 0;
  const tasks = useWorkgroupTasks(hasPipelines ? wg?.profile : null, wg?.id);
  const run = tasks.data?.pipeline_run ?? null;
  const pull = usePullRefresh(async () => {
    await Promise.all([refresh(), memberQuery.refresh?.(), usage.refresh?.(), tasks.refresh?.()]);
  });
  const summaries = useProfileSummaries();
  const { profile: hub } = useProfile(wg?.hub_id ?? null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [confirmLeave, setConfirmLeave] = useState(false);
  const [memberTarget, setMemberTarget] = useState(null);
  const [confirmKick, setConfirmKick] = useState(null);
  const [budgetOpen, setBudgetOpen] = useState(false);

  const peerByPubkey = useMemo(() => {
    const m = new Map();
    for (const p of (summaries.data?.profiles ?? [])) {
      if (p.pubkey_b64) m.set(p.pubkey_b64, { name: p.name, ownerKey: p.name, accent: p.accent, shape: p.shape, bio: p.bio, local: true });
    }
    for (const peer of (hub?.peers ?? [])) {
      if (peer.pubkey && !m.has(peer.pubkey)) {
        m.set(peer.pubkey, { name: peer.alias || peer.id, ownerKey: peer.id || null, accent: undefined, shape: undefined, bio: undefined });
      }
    }
    return m;
  }, [summaries.data, hub]);

  useEffect(() => { if (intent === 'delete' && wg?.is_hub) setConfirmDelete(true); }, [intent, wg?.is_hub]);

  const usagePending = usage.loading && !usage.data;
  const usageBones = useSkeleton(usagePending);
  const usageRevealed = useReveal(usageBones);

  if (loading && !wg) {
    return (
      <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: colors.bg }}>
        <ScreenHeader title={`#${id}`} subtitle={<SubtitleSkeleton />} onBack={goBack} />
        <SettingsSkeleton wide={twoPane} />
      </SafeAreaView>
    );
  }

  if (!wg) {
    return (
      <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: colors.bg }}>
        <ScreenHeader title={`#${id}`} subtitle="Workgroup · not found" onBack={goBack} />
        <DeadEnd copy="missingWorkgroup" error={wgError} onRetry={refresh} label="this workgroup" />
      </SafeAreaView>
    );
  }

  const accent = hub?.accent ?? FALLBACK_ACCENT;
  const cap = Number(wg.budget_usd ?? 0);
  const wait = workgroupWaitLabel(wg);
  const used = Number(wg.spent_usd ?? 0);
  const pct = cap > 0 ? (used / cap) * 100 : 0;
  const paused = !!wg.paused;
  const headerMark = pipelineRunMark({ workgroup: wg, pipelineRun: run });
  const isHub = !!wg.is_hub;

  const memberRows = memberQuery.data?.members ?? [];
  const joined = memberRows.filter((m) => m.joined);
  const invited = memberRows.filter((m) => !m.joined);
  const usageDays = toUsageDays(usage.data?.days);

  const resolveMember = (pk) => {
    const hit = peerByPubkey.get(pk);
    if (hit?.name) return { name: hit.name, ownerKey: hit.ownerKey ?? null, label: `@${hit.name}`, accent: hit.accent ?? FALLBACK_ACCENT, shape: hit.shape, bio: hit.bio, local: !!hit.local };
    return { name: null, ownerKey: null, label: shortPubkey(pk), accent: undefined, shape: undefined, bio: undefined, local: false };
  };
  const profileOf = (name) => {
    const p = (summaries.data?.profiles ?? []).find((x) => sameName(x.name, name));
    return p ? { shape: p.shape, accent: p.accent } : null;
  };

  // pause/resume = hub-only meta.yaml mutation; leave = subscriber ALP message to hub.
  const performAction = async (action) => {
    try {
      await call('host.workgroup.action', { profile: wg.profile, wg_id: wg.id, action });
      toast({ title: WORKGROUP_DONE[action] ?? `${action} done`, kind: 'success', subject: { kind: 'workgroup', name: wg.id, profile: wg.profile } });
      refresh();
      if (action === 'leave') router.replace('/');
    } catch (e) {
      toast(toastFailed(`Couldn’t ${WORKGROUP_VERB[action] ?? action}`, e, { subject: { kind: 'workgroup', name: wg.id, profile: wg.profile } }));
    }
  };

  const toggleAutoRead = async () => {
    try {
      await call('host.workgroup.update', { profile: wg.profile, wg_id: wg.id, auto_read: !wg.auto_read });
      refresh();
    } catch (e) {
      toast(toastFailed('Couldn’t change auto-read', e));
      throw e;
    }
  };

  const kickMember = async (pubkey, label) => {
    try {
      await call('host.workgroup.kick', { profile: wg.profile, wg_id: wg.id, member: pubkey });
      toast({ title: 'Member removed', hint: label || shortPubkey(pubkey), kind: 'success' });
      memberQuery.refresh?.();
      refresh();
    } catch (e) {
      toast(toastFailed('Couldn’t remove the member', e));
    }
  };

  const removeWorkgroup = async () => {
    try {
      await call('host.workgroup.remove', { profile: wg.profile, wg_id: wg.id });
      toast({ title: `${wg.id} deleted`, kind: 'success', subject: { kind: 'workgroup', name: wg.id, profile: wg.profile } });
      staleInbox(endpoint?.id);
      router.replace('/');
    } catch (e) {
      toast(toastFailed('Couldn’t delete the workgroup', e));
    }
  };

  const copyJoin = async () => {
    const ok = await copyText(joinCommand(wg.hub_id, wg.id));
    toast(ok ? { title: 'Join command copied', kind: 'success' } : { title: 'Couldn’t copy', kind: 'danger' });
  };

  const contentStyle = settingsContentStyle(twoPane);

  const renderMember = (m, i, { removable }) => {
    const pk = m.pubkey;
    const resolved = resolveMember(pk);
    const isHubMember = hub?.pubkey_b64 ? pk === hub.pubkey_b64 : sameName(resolved.ownerKey, wg.hub_id);
    const canRemove = removable && isHub && !isHubMember;
    return (
      <View key={pk ?? i}>
        {i > 0 ? <RowSeparator /> : null}
        <MemberCard
          label={resolved.label}
          accent={isHubMember ? accent : resolved.accent}
          shape={isHubMember ? hub?.shape : resolved.shape}
          isHub={isHubMember}
          invited={!m.joined}
          bio={m.bio || resolved.bio}
          owns={hasPhaseOwners(wg.phase_map) && (resolved.ownerKey || isHubMember)
            ? ownedPhases(wg.phase_map, wg.pipelines, wg.launch_pipeline, resolved.ownerKey ?? wg.hub_id)
            : null}
          onMore={() => setMemberTarget({ ...m, label: resolved.label, name: resolved.name, local: resolved.local, canRemove })}
        />
      </View>
    );
  };

  return (
    <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: colors.bg }}>
      <ScreenHeader
        title={wg.name ?? wg.id}
        subtitle={twoPane ? 'Settings' : `Workgroup · ${isHub ? 'hub' : 'member'}`}
        onBack={goBack}
        accent={accent}
        neutral
        muted={!!paused}
        leadingGlyph={<Fold shape={WORKGROUP_SHAPE} color={workgroupMarkAccent(headerMark, accent, accentLookup(summaries.data?.profiles))} size="md" state={headerMark.state} phase={headerMark.phase} seed={wg.id} />}
        meta={
          <>
            <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink2 }}>{`hub @${wg.hub_id}`}</Text>
            <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink2 }}>{`${joined.length} members`}</Text>
            <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: paused ? colors.warningText : colors.successText }}>
              {paused ? 'paused' : 'active'}
            </Text>
            <Text numberOfLines={1} style={{ ...code(fonts, fontSizes.sm), color: colors.ink3, flexShrink: 1 }}>{wg.id}</Text>
          </>
        }
      />
      <ScrollView
        contentContainerStyle={contentStyle}
        keyboardShouldPersistTaps="handled"
        refreshControl={<PullRefresh refreshing={pull.refreshing} onRefresh={pull.onRefresh} />}
      >
        <SectionHeader first>Overview</SectionHeader>
        <RowGroup>
          <Row
            label="Hub"
            value={
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.s2 }}>
                <Fold shape={hub?.shape} color={accent} />
                <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink2 }}>
                  @{wg.hub_id}
                </Text>
              </View>
            }
            chevron={false}
          />
          <RowSeparator />
          <Row
            label="Status"
            value={<Pill tone={paused ? 'warn' : 'on'}>{paused ? 'paused' : 'active'}</Pill>}
            chevron={false}
          />
          <RowSeparator />
          {isHub ? (
            <>
              <Row
                label="Auto-read messages"
                helper="reads agents' automatic messages aloud — never your directives"
                value={<Toggle on={!!wg.auto_read} label="Auto-read messages" color={accent} onChange={toggleAutoRead} />}
                chevron={false}
              />
              <RowSeparator />
            </>
          ) : null}
          {wait ? (
            <>
              <Row label="Waits for members" helper="then the round goes on" value={wait} chevron={false} />
              <RowSeparator />
            </>
          ) : null}
          <Row label="ID" value={`wg_${wg.id}`} chevron={false} />
          <RowSeparator />
          <Row
            label="Accent"
            value={
              <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.s2 }}>
                <View style={{ width: 14, height: 14, borderRadius: radii.xs, backgroundColor: accent }} />
                <Text style={{ ...code(fonts, fontSizes.sm), color: colors.ink3 }}>
                  {accent}
                </Text>
              </View>
            }
            chevron={false}
          />
        </RowGroup>

        {cap > 0 || isHub ? (
          <>
            <SectionHeader kicker="workgroup spend cap">Budget</SectionHeader>
            <RowGroup>
              <SettingsBand>
                <View style={{ gap: space.s4 }}>
                  <View style={{ flexDirection: 'row', alignItems: 'baseline', gap: space.s4, flexWrap: 'wrap' }}>
                    <Text
                      style={{
                        fontFamily: fonts.sans.semibold,
                        fontSize: fontSizes.display,
                        color: colors.ink,
                        letterSpacing: fontSizes.display * tracking.tight,
                      }}
                    >
                      ${used.toFixed(2)}
                    </Text>
                    <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.md, color: colors.ink3 }}>
                      of <Text style={{ color: colors.ink2 }}>{cap > 0 ? `$${cap.toFixed(2)}/wk` : 'no cap'}</Text>
                      {cap > 0 ? ` · ${Math.round(pct)}%` : ''}
                    </Text>
                    {isHub ? (
                      <>
                        <View style={{ flex: 1 }} />
                        <Button title={cap > 0 ? 'Edit' : 'Set cap'} variant="ghost" size="sm" onPress={() => setBudgetOpen(true)} />
                      </>
                    ) : null}
                  </View>
                  {cap > 0 ? (
                    <View style={{ height: 6, borderRadius: radii.pill, backgroundColor: colors.line, overflow: 'hidden' }}>
                      <View style={{ width: `${Math.min(100, pct)}%`, height: '100%', backgroundColor: accent }} />
                    </View>
                  ) : null}
                </View>
              </SettingsBand>
            </RowGroup>
          </>
        ) : null}

        <SectionHeader kicker="last 14 days">Usage</SectionHeader>
        <RowGroup>
          {usageBones ? (
            <SettingsBand><UsageSkeleton /></SettingsBand>
          ) : usagePending ? null : usageDays.length === 0 ? (
            <Row label={EMPTY.workgroupUsage.title} helper={EMPTY.workgroupUsage.hint} chevron={false} />
          ) : (
            <SettingsBand>
              <FadeIn animate={usageRevealed}><UsageChart days={usageDays} accent={accent} /></FadeIn>
            </SettingsBand>
          )}
        </RowGroup>

        <SectionHeader kicker="what this workgroup decides">Briefing</SectionHeader>
        <RowGroup>
          <Row
            label={wg.briefing && wg.briefing.length > 0 ? wg.briefing : EMPTY.briefing.title}
            labelLines={3}
            helper={isHub ? 'tap to edit' : undefined}
            onPress={isHub ? () => router.push(`/wg/${id}/briefing`) : undefined}
            chevron={isHub}
          />
        </RowGroup>
        <PipelinesSection workgroup={wg} run={run} profileOf={profileOf} />

        <SectionHeader kicker={`${joined.length || wg.members || 0} profiles`}>Members</SectionHeader>
        <RowGroup>
          {joined.map((m, i) => renderMember(m, i, { removable: true }))}
          {isHub ? (
            <>
              {joined.length > 0 ? <RowSeparator /> : null}
              <Row label="+ Add member" onPress={() => router.push(`/wg/${id}/member`)} chevron={false} />
            </>
          ) : null}
        </RowGroup>

        {invited.length > 0 ? (
          <>
            <SectionHeader kicker={`${invited.length} pending`}>Invitations</SectionHeader>
            <RowGroup>
              {isHub ? (
                <>
                  <Row
                    label="Join command"
                    helper={joinCommand(wg.hub_id, wg.id)}
                    value="Copy"
                    onPress={copyJoin}
                    chevron={false}
                  />
                  <RowSeparator />
                </>
              ) : null}
              {invited.map((m, i) => renderMember(m, i, { removable: true }))}
            </RowGroup>
          </>
        ) : null}

        <SectionHeader>Danger zone</SectionHeader>
        <RowGroup>
          <Row
            label={paused ? 'Resume workgroup' : 'Pause workgroup'}
            helper={isHub ? (paused ? 'lets the hub fire tasks again' : 'stops the hub from firing tasks') : 'only the hub can pause / resume'}
            onPress={isHub ? () => performAction(paused ? 'resume' : 'pause') : undefined}
            chevron={false}
          />
          {isHub ? (
            <>
              <RowSeparator />
              <Row
                label="Delete workgroup"
                helper="removes channel and all history. Cannot be undone."
                danger
                chevron={false}
                onPress={() => setConfirmDelete(true)}
              />
            </>
          ) : (
            <>
              <RowSeparator />
              <Row
                label="Leave workgroup"
                helper="unsubscribes this profile. The hub keeps the channel."
                danger
                chevron={false}
                onPress={() => setConfirmLeave(true)}
              />
            </>
          )}
        </RowGroup>
      </ScrollView>

      <ConfirmDialog
        open={confirmDelete}
        onClose={() => setConfirmDelete(false)}
        title={`Delete workgroup #${wg.id}`}
        body={
          <>
            Permanently removes <Code>#{wg.id}</Code> — task history, member assignments and all
            posted messages. Members keep their profiles; only this channel is wiped.{' '}
            <Bold>This action cannot be undone.</Bold>
          </>
        }
        expected={wg.id}
        confirmLabel="Delete workgroup"
        onConfirm={() => {
          setConfirmDelete(false);
          removeWorkgroup();
        }}
      />

      <ConfirmDialog
        open={confirmLeave}
        onClose={() => setConfirmLeave(false)}
        title={`Leave #${wg.id}`}
        body={
          <>
            Sends an ALP <Code>leave</Code> to <Code>@{wg.hub_id}</Code> and removes the local
            subscription. You'll lose access to <Code>#{wg.id}</Code> until re-invited.
          </>
        }
        expected={wg.id}
        confirmLabel="Leave workgroup"
        onConfirm={() => {
          setConfirmLeave(false);
          performAction('leave');
        }}
      />

      <ActionSheet
        open={!!memberTarget}
        onClose={() => setMemberTarget(null)}
        title={memberTarget?.label ?? shortPubkey(memberTarget?.pubkey)}
        subtitle={memberTarget?.joined ? 'joined' : 'invited'}
        actions={
          memberTarget
            ? [
                ...(memberTarget.local && memberTarget.name
                  ? [{
                      id: 'open',
                      label: `Open ${memberTarget.label}`,
                      icon: <Icon name="settings" size="md" color={colors.ink2} />,
                      onPress: () => {
                        const name = memberTarget.name;
                        setMemberTarget(null);
                        router.push(`/profile/${name}/settings`);
                      },
                    }]
                  : []),
                {
                  id: 'copy',
                  label: memberTarget.local ? 'Copy profile id' : 'Copy public key',
                  icon: <Icon name="copy" size="md" color={colors.ink2} />,
                  onPress: async () => {
                    const local = memberTarget.local;
                    const value = local ? memberTarget.name : memberTarget.pubkey;
                    setMemberTarget(null);
                    const ok = await copyText(value);
                    toast(ok ? { title: local ? 'Profile id copied' : 'Public key copied', kind: 'success' } : { title: 'Couldn’t copy', kind: 'danger' });
                  },
                },
                ...(memberTarget.canRemove
                  ? [{
                      id: 'kick',
                      label: 'Remove from workgroup…',
                      danger: true,
                      icon: <Icon name="x" size="md" color={colors.danger} />,
                      onPress: () => {
                        const m = memberTarget;
                        setMemberTarget(null);
                        setConfirmKick(m);
                      },
                    }]
                  : []),
              ]
            : []
        }
      />
      <ConfirmDialog
        open={!!confirmKick}
        onClose={() => setConfirmKick(null)}
        title="Kick member"
        body={
          <>
            Removes <Code>{confirmKick?.label ?? shortPubkey(confirmKick?.pubkey)}</Code> from <Code>#{wg?.name || wg?.id}</Code>. <Bold>They lose access to the transcript immediately; rotation of the workgroup key happens on the next post.</Bold>
          </>
        }
        expected={(confirmKick?.label ?? shortPubkey(confirmKick?.pubkey)) || ''}
        confirmLabel="Kick member"
        onConfirm={() => {
          const pk = confirmKick?.pubkey;
          const label = confirmKick?.label;
          setConfirmKick(null);
          if (pk) kickMember(pk, label);
        }}
      />

      <EditBudgetSheet
        open={budgetOpen}
        onClose={() => setBudgetOpen(false)}
        workgroup={wg}
        onSaved={refresh}
      />
    </SafeAreaView>
  );
}
