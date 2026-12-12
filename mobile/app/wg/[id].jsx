import { useLocalSearchParams, useRouter } from 'expo-router';
import { forwardRef, memo, useCallback, useEffect, useImperativeHandle, useMemo, useRef, useState } from 'react';
import { DeadEnd } from '../../src/components/DeadEnd';
import { FlatList, StyleSheet, Text, View } from 'react-native';
import { Pressable } from '../../src/components/Pressable';
import { KeyboardPane } from '../../src/components/KeyboardPane';
import { SafeAreaView } from 'react-native-safe-area-context';
import { radii, space } from '../../src/theme/tokens';

import { ActionSheet } from '../../src/components/ActionSheet';
import { Banner } from '../../src/components/Banner';
import { DaemonBanner, isDaemonDown } from '../../src/components/DaemonBanner';
import { Fold } from '../../src/components/Fold';
import { Dot } from '../../src/components/Dot';
import { Meter } from '../../src/components/Meter';
import { useToast } from '../../src/components/Toast';
import { WorkgroupMessage } from '../../src/features/chat/Bubble';
import { ChatHeader, headerMenuActions } from '../../src/features/chat/ChatHeader';
import { workgroupHeaderFlag } from '../../src/features/chat/headerFlag';
import { SoundWave } from '../../src/features/chat/SoundWave';
import { useBack } from '../../src/hooks/useBack';
import { enqueueReadAloud } from '../../src/lib/readAloud';
import { useCanAdminEarly } from '../../src/hooks/useActiveRole';
import { ChatSkeleton } from '../../src/features/chat/ChatSkeleton';
import { Composer } from '../../src/features/chat/Composer';
import { FALLBACK_ACCENT, WORKGROUP_SHAPE } from '../../../common/shapes.mjs';
import { EmptyThread } from '../../src/features/chat/EmptyThread';
import { KeyboardDismissArea } from '../../src/components/KeyboardDismissArea';
import { useDismissKeyboard } from '../../src/hooks/useDismissKeyboard';
import { JumpToLatest, JUMP_THRESHOLD } from '../../src/features/chat/JumpToLatest';
import { LoadFailed } from '../../src/components/LoadFailed';
import { MarkerCard } from '../../src/features/chat/MarkerCard';
import { MessageActionsSheet } from '../../src/features/chat/MessageActionsSheet';
import { workgroupTarget } from '../../src/features/chat/messageActions';
import { wgPostSeconds } from '../../src/lib/messageExport';
import { EnterOnce, listDismissMode, ownConfirmation, useSeenIds } from '../../src/features/chat/chatMotion';
import { useReduceMotion } from '../../src/lib/reduceMotion';
import { postsOf, unlandedPosts } from '../../src/features/chat/optimisticPosts';
import { buildTasks, classifyMessage } from '../../src/features/chat/parseMarkers';
import { PipelineStrip } from '../../src/features/chat/PipelineStrip';
import { PhaseMark } from '../../src/features/workgroups/PhaseChip';
import { liveChip, runChips, runProgress, sameName } from '../../../common/pipelinePhases.mjs';
import { accentLookup, pipelineRunMark, workgroupMarkAccent, workgroupStatusLine } from '../../../common/workgroupMarkState.mjs';
import { TasksSheet } from '../../src/features/sheets/TasksSheet';
import {
  useProfileSummaries,
  useWorkgroupMembers,
  useWorkgroupTasks,
  useWorkgroupTranscript,
  useWorkgroups,
} from '../../src/hooks/useDaemonData';
import { useDebouncedCallback } from '../../src/hooks/useDebouncedCallback';
import { useEventEffect } from '../../src/hooks/useEvents';
import { STREAM_CONNECTED } from '../../src/lib/streamEvents';
import { useEndpoint } from '../../src/lib/EndpointContext';
import { describeError } from '../../src/lib/rpc';
import { isForeignConnection } from '../../src/features/aln/deeplink';
import { CONTENT_MAX_W, PANE_PAD_X } from '../../src/lib/panes';
import { usePane } from '../../src/nav/PaneContext';
import { resolveMembers } from '../../src/lib/workgroupMembers';
import { useTheme } from '../../src/theme/ThemeContext';
import { EMPTY, postsHint } from '../../../common/emptyCopy.mjs';
import { Busy } from '../../src/components/Busy';
import { useBusyVisible } from '../../src/hooks/useBusyVisible';
import { SubtitleSkeleton } from '../../src/components/SubtitleSkeleton';
import { profileLabel } from '../../src/lib/profileName';
import { toastFailed } from '../../../common/toastSpec.mjs';

const INITIAL_PAGE = 30;
const PAGE_STEP = 30;

const WG_STYLES = StyleSheet.create({
  pending: { opacity: 0.6 },
  ready: { opacity: 1 },
  listContent: { paddingTop: space.s5, paddingBottom: space.s5 },
  contentColumn: { alignSelf: 'center', width: '100%', maxWidth: CONTENT_MAX_W },
  error: { paddingHorizontal: PANE_PAD_X, marginTop: space.s1 },
  rowPad: { paddingTop: space.s6 },
  banner: {
    paddingHorizontal: space.s7,
    paddingVertical: space.s4,
    flexDirection: 'row',
    alignItems: 'center',
    gap: space.s3,
  },
  bannerText: {
    flex: 1,
  },
});

const APPENDING_EVENTS = new Set(['wg.post', 'wg.done', 'wg.blocked']);
const NO_SEQS = new Set();

export function supersededWorking(messages, hubPubkey) {
  const stale = new Set();
  let seenAuthor = new Set();
  let taskClosed = false;
  for (let i = messages.length - 1; i >= 0; i--) {
    const m = messages[i];
    const variant = classifyMessage(m.body).variant;
    const fromHub = hubPubkey == null || m.from_pubkey === hubPubkey;
    if (fromHub && variant === 'done') taskClosed = true;
    if (variant === 'working') {
      if (seenAuthor.has(m.from_pubkey) || taskClosed) stale.add(m.seq);
    }
    if (fromHub && variant === 'task') {
      seenAuthor = new Set();
      taskClosed = false;
    }
    seenAuthor.add(m.from_pubkey);
  }
  return stale;
}

// Always the same element shape: swapping View for bare children on a fold flip remounts the composer and drops its text.
function PaneColumn({ children }) {
  const { twoPane } = usePane();
  return <View style={twoPane ? WG_STYLES.contentColumn : undefined}>{children}</View>;
}

const WgItem = memo(function WgItem({ m, hubPubkey, ownPubkey, supersededWork, accent, accentFor, shapeFor, setActionTarget, colors, fonts, fontSizes, imageProfile }) {
  const speakerName = m.from?.startsWith('@') ? m.from.slice(1) : m.from || '';
  const speakerAccent = accentFor(speakerName, accent);
  const speakerShape = shapeFor(speakerName);
  const isFromHub = hubPubkey != null && m.from_pubkey === hubPubkey;
  const isOwn = ownPubkey != null && m.from_pubkey === ownPubkey;
  const c = classifyMessage(m.body);
  const isStaleWorking = c.variant === 'working' && supersededWork;
  const makeTarget = (text) => workgroupTarget({ isOwn, body: m.body, text, speakerName, speakerAccent, at: wgPostSeconds(m.at) });

  if (c.variant === 'task') {
    return (
      <MarkerCard
        variant="task"
        hubColor={speakerAccent}
        hubShape={speakerShape}
        speakerName={speakerName}
        isFromHub={isFromHub}
        seq={m.seq}
        cost={m.cost}
        onLongPress={() => setActionTarget(makeTarget(c.task?.content || m.body))}
      >
        {c.task?.content || ''}
      </MarkerCard>
    );
  }
  if (c.variant === 'working' || c.variant === 'done' || c.variant === 'skip') {
    return (
      <MarkerCard
        variant={c.variant}
        label={isStaleWorking ? 'Work' : undefined}
        stale={isStaleWorking}
        hubColor={speakerAccent}
        hubShape={speakerShape}
        speakerName={speakerName}
        isFromHub={isFromHub}
        seq={m.seq}
        cost={m.cost}
        onLongPress={() => setActionTarget(makeTarget(c.text))}
      >
        {c.text}
      </MarkerCard>
    );
  }
  return (
    <View style={m.pending ? WG_STYLES.pending : WG_STYLES.ready}>
      <WorkgroupMessage
        body={m.body}
        speakerName={speakerName}
        speakerAccent={speakerAccent}
        speakerShape={speakerShape}
        isFromHub={isFromHub}
        seq={m.seq > 0 ? m.seq : null}
        cost={m.cost}
        profile={imageProfile}
        onLongPress={() => setActionTarget(makeTarget())}
      />
      {m.error ? (
        <Text style={[WG_STYLES.error, { color: colors.dangerText, fontFamily: fonts.sans.regular, fontSize: fontSizes.sm }]}>
          {m.error}
        </Text>
      ) : null}
    </View>
  );
});

const WgList = forwardRef(function WgList(
  { messages, hubPubkey, ownPubkey, workingStale, accent, accentFor, shapeFor, setActionTarget, hubLabel, colors, fonts, fontSizes, hydrating, imageProfile, loadError = null, onRetryLoad, paused = false },
  ref,
) {
  const reduceMotion = useReduceMotion();
  const seqs = useMemo(() => messages.map((m) => m.seq), [messages]);
  const { isFresh, markSeen } = useSeenIds(seqs, !hydrating);
  const [farFromLatest, setFarFromLatest] = useState(false);
  const [pageSize, setPageSize] = useState(INITIAL_PAGE);
  const { twoPane } = usePane();
  const visible = useMemo(() => messages.slice(-pageSize).slice().reverse(), [messages, pageSize]);
  const hasMore = messages.length > pageSize;
  const listRef = useRef(null);

  useImperativeHandle(ref, () => ({
    scrollToSeq: (seq) => {
      if (seq == null) return;
      // Expand page window before scroll — inverted FlatList without getItemLayout throws on offscreen indices.
      const at = messages.findIndex((m) => m.seq === seq);
      if (at < 0) return;
      const idx = messages.length - 1 - at;
      if (idx >= pageSize) {
        setPageSize((n) => Math.max(n, idx + 5));
        setTimeout(() => listRef.current?.scrollToIndex?.({ index: idx, animated: false, viewPosition: 0.3 }), 0);
        return;
      }
      listRef.current?.scrollToIndex?.({ index: idx, animated: true, viewPosition: 0.3 });
    },
  }), [messages, pageSize]);

  const renderItem = useCallback(
    ({ item }) => (
      <EnterOnce
        id={item.seq}
        style={WG_STYLES.rowPad}
        fresh={!reduceMotion && !ownConfirmation(item, ownPubkey) && isFresh(item.seq, item.pending ? Infinity : item.seq)}
        onSeen={markSeen}
      >
        <WgItem
          m={item}
          hubPubkey={hubPubkey}
          ownPubkey={ownPubkey}
          supersededWork={workingStale.has(item.seq)}
          accent={accent}
          accentFor={accentFor}
          shapeFor={shapeFor}
          setActionTarget={setActionTarget}
          colors={colors}
          fonts={fonts}
          fontSizes={fontSizes}
          imageProfile={imageProfile}
        />
      </EnterOnce>
    ),
    [hubPubkey, ownPubkey, workingStale, accent, accentFor, shapeFor, setActionTarget, colors, fonts, fontSizes, imageProfile, reduceMotion, isFresh, markSeen],
  );

  if (hydrating && messages.length === 0) {
    return <KeyboardDismissArea><ChatSkeleton kind="workgroup" accent={accent} /></KeyboardDismissArea>;
  }
  if (messages.length === 0 && loadError) {
    return <KeyboardDismissArea><LoadFailed label="this workgroup" error={loadError} onRetry={onRetryLoad} /></KeyboardDismissArea>;
  }
  if (messages.length === 0) {
    return (
      <KeyboardDismissArea>
        <EmptyThread
          heading={EMPTY.posts.title}
          detail={postsHint(hubLabel)}
          accent={accent}
          shape={WORKGROUP_SHAPE}
          state={paused ? 'paused' : undefined}
        />
      </KeyboardDismissArea>
    );
  }

  return (
    <View style={{ flex: 1 }}>
    <FlatList
      ref={listRef}
      inverted
      data={visible}
      keyExtractor={(m, idx) => String(m.seq ?? `i-${idx}`)}
      renderItem={renderItem}
      onScroll={(e) => setFarFromLatest(e.nativeEvent.contentOffset.y > JUMP_THRESHOLD)}
      scrollEventThrottle={200}
      keyboardDismissMode={listDismissMode()}
      keyboardShouldPersistTaps="handled"
      contentContainerStyle={twoPane ? [WG_STYLES.listContent, WG_STYLES.contentColumn] : WG_STYLES.listContent}
      onEndReached={hasMore ? () => setPageSize((n) => n + PAGE_STEP) : undefined}
      onEndReachedThreshold={0.5}
      initialNumToRender={12}
      maxToRenderPerBatch={10}
      windowSize={9}
      removeClippedSubviews
      onScrollToIndexFailed={({ index, averageItemLength }) => {
        const offset = (averageItemLength || 80) * index;
        listRef.current?.scrollToOffset?.({ offset, animated: false });
        setTimeout(() => listRef.current?.scrollToIndex?.({ index, animated: false, viewPosition: 0.3 }), 80);
      }}
      ListFooterComponent={
        hasMore ? (
          <Busy size={18} label="Earlier messages" style={{ padding: space.s5, justifyContent: 'center' }} />
        ) : null
      }
    />
    <JumpToLatest visible={farFromLatest} onPress={() => listRef.current?.scrollToOffset?.({ offset: 0, animated: true })} />
    </View>
  );
});

function TasksHeaderButton({ tasks, accent, phase, profileOf, onPress }) {
  const { colors, fonts, fontSizes, chromeScale } = useTheme();
  const closed = tasks.filter((t) => t.status === 'done' || t.status === 'skip').length;
  const total = tasks.length;
  const last = tasks[tasks.length - 1];
  const worker = phase?.chip ? phase.chip.assignee ?? phase.chip.owner : null;
  const dotColor =
    last?.status === 'done' ? colors.ink
    : last?.status === 'working' ? accent
    : colors.ink3;
  return (
    <Pressable
      onPress={onPress}
      accessibilityRole="button"
      accessibilityLabel={phase
        ? [phase.chip ? `#${phase.chip.slug}` : 'pipeline', worker ? `@${worker}` : null, phase.count].filter(Boolean).join(' · ')
        : `${closed} of ${total} tasks`}
      style={({ pressed }) => ({
        flexDirection: 'row',
        alignItems: 'center',
        gap: space.s2,
        paddingHorizontal: space.s4,
        minHeight: 44,
        flexShrink: 1,
        minWidth: 0,
        backgroundColor: pressed ? colors.pressed : colors.field,
        borderRadius: radii.pill,
      })}
    >
      {phase?.chip ? (
        <PhaseMark name={worker} profileOf={profileOf} pulse={phase.chip.state === 'current'} size={14} />
      ) : phase ? (
        <Dot color={colors.ink} />
      ) : (
        <Dot color={dotColor} pulse={last?.status === 'working'} />
      )}
      <Text numberOfLines={1} maxFontSizeMultiplier={chromeScale} style={{ flexShrink: 1, fontFamily: fonts.sans.semibold, fontSize: fontSizes.xs, color: colors.ink }}>
        {phase ? phase.count : `${closed}/${total}`}
      </Text>
    </Pressable>
  );
}

export default function WorkgroupChat() {
  const { id, connectionId } = useLocalSearchParams();
  const goBack = useBack();
  const { colors } = useTheme();
  const { activeId } = useEndpoint();
  if (isForeignConnection(activeId, connectionId)) {
    return (
      <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: colors.bg }}>
        <ChatHeader kind="workgroup" accent={colors.ink3} title={id} meta="other connection" onBack={goBack} />
        <DeadEnd copy="foreignConnection" action="connection" />
      </SafeAreaView>
    );
  }
  return <WorkgroupChatInner key={`${activeId ?? ''}:${id}`} />;
}

function WorkgroupChatInner() {
  const { id } = useLocalSearchParams();
  const router = useRouter();
  const goBack = useBack();
  const { colors, fonts, fontSizes } = useTheme();
  const { twoPane } = usePane();
  const canAdmin = useCanAdminEarly();
  const { endpoint, call, probeState } = useEndpoint();
  const summaries = useProfileSummaries();
  const wgs = useWorkgroups();

  const daemonStatus = endpoint ? probeState?.get(endpoint.id) ?? 'unknown' : 'offline';
  const daemonDown = !!endpoint && isDaemonDown(daemonStatus);

  const wg = useMemo(
    () => wgs.data?.workgroups?.find((w) => w.id === id) ?? null,
    [wgs.data, id],
  );

  const profile = wg?.profile ?? null;
  const opening = wgs.loading && !wg;
  const holding = useBusyVisible(opening);
  const transcript = useWorkgroupTranscript(profile, id);
  const taskState = useWorkgroupTasks(profile, id);
  const memberList = useWorkgroupMembers(profile, id);

  const hub = useMemo(() => {
    if (!wg) return null;
    return summaries.data?.profiles?.find((p) => p.name === wg.hub_id) ?? null;
  }, [wg, summaries.data]);
  const hubPubkey = hub?.pubkey_b64 ?? wg?.hub_pubkey_b64 ?? null;
  const ownPubkey = profile
    ? summaries.data?.profiles?.find((p) => p.name === profile)?.pubkey_b64 ?? `local:${profile}`
    : 'local';

  const persisted = postsOf(transcript.data);
  const members = resolveMembers(memberList.data);

  const toast = useToast();
  const [actionTarget, setActionTarget] = useState(null);
  const [composerSeed, setComposerSeed] = useState(null);
  const [sending, setSending] = useState(false);
  const [optimistic, setOptimistic] = useState([]);

  const messages = useMemo(
    () => [...persisted, ...unlandedPosts(optimistic, transcript.data)],
    [persisted, optimistic, transcript.data],
  );

  const pruneOptimistic = useCallback((fetched) => {
    setOptimistic((cur) => unlandedPosts(cur, fetched));
  }, []);

  // session_changed excluded — fires on every profile chat turn, would cause wasted wg transcript fetch+decrypt over Tailscale.
  // Coalesced: a burst of posts collapses into one read of what follows the last known post.
  const wholeTailDueRef = useRef(false);
  const refreshTranscript = useDebouncedCallback(() => {
    const wholeTail = wholeTailDueRef.current;
    wholeTailDueRef.current = false;
    const read = (wholeTail ? transcript.reload : null) ?? transcript.invalidate ?? transcript.refresh;
    read().then(pruneOptimistic).catch(() => {});
    (taskState.invalidate ?? taskState.refresh)();
  }, 400);
  useEventEffect(['wg.post', 'wg.done', 'wg.blocked', 'workgroup_members', 'workgroup_changed', STREAM_CONNECTED], (ev) => {
    // A reconnect may have dropped events past the replay window, so it re-reads whatever workgroup is open.
    if (ev.event !== STREAM_CONNECTED && ev.data?.wg_id !== id) return;
    // Only these three mean "posts were appended"; anything else may have changed what is already loaded.
    if (!APPENDING_EVENTS.has(ev.event)) wholeTailDueRef.current = true;
    refreshTranscript();
  });

  // A #working is stale once superseded — by a later post from the same author, or by the hub's #done that closes the task. A member #skip is a per-peer pass, not a close, so it never marks others' #working stale. Scope resets when crossing a #task boundary going backwards.
  const knownStaleRef = useRef(NO_SEQS);
  const workingStale = useMemo(() => {
    const stale = supersededWorking(messages, hubPubkey);
    const known = knownStaleRef.current;
    if (stale.size === known.size && [...stale].every((seq) => known.has(seq))) return known;
    knownStaleRef.current = stale;
    return stale;
  }, [messages, hubPubkey]);

  const tasks = useMemo(() => buildTasks(messages, hubPubkey), [messages, hubPubkey]);
  const loadedSeqs = useMemo(() => new Set(messages.map((m) => m.seq)), [messages]);
  const pipelineRun = taskState.data?.pipeline_run ?? null;
  const activeTask = taskState.data?.active ?? null;
  const blocked = taskState.data?.blocked ?? null;

  const autoRead = !!wg?.auto_read;
  const voiceMap = useMemo(() => {
    const out = {};
    for (const m of members) if (m.pubkey && m.voice) out[m.pubkey] = m.voice;
    return out;
  }, [members]);
  const lastReadSeqRef = useRef(-1);
  const armedWgRef = useRef(null);
  // baseline on the first LOADED transcript so existing history is never auto-read
  useEffect(() => {
    if (!transcript.data) return;
    const maxSeq = messages.reduce((a, m) => Math.max(a, m.seq ?? -1), -1);
    if (armedWgRef.current !== id) {
      armedWgRef.current = id;
      lastReadSeqRef.current = maxSeq;
      return;
    }
    if (!autoRead) {
      lastReadSeqRef.current = maxSeq;
      return;
    }
    const fresh = messages
      .filter((m) => (m.seq ?? -1) > lastReadSeqRef.current && m.from_pubkey !== ownPubkey && m.body)
      .sort((a, b) => a.seq - b.seq);
    if (fresh.length) {
      lastReadSeqRef.current = maxSeq;
      for (const m of fresh) {
        const speakerName = m.from?.startsWith('@') ? m.from.slice(1) : m.from || '';
        const speakerAccent = summaries.data?.profiles?.find((x) => x.name === speakerName)?.accent ?? null;
        enqueueReadAloud({
          call,
          key: `wg:${id}:${m.seq}`,
          voiceId: voiceMap[m.from_pubkey] || 'en-US-AriaNeural',
          text: m.body,
          accent: speakerAccent,
          // scripting resolves a LOCAL profile home on the daemon — speaker names can be remote peers or collide
          profile: profile || null,
        });
      }
    }
  }, [messages, autoRead, id, ownPubkey, voiceMap, call, transcript.data, summaries.data, profile]);
  const blockedReason = useMemo(() => {
    if (!blocked) return '';
    const slug = blocked.slug || '';
    return (blocked.reason || '')
      .replace(/^\s*blocked\b/i, '')
      .replace(new RegExp(`^\\s*${slug}\\b`, 'i'), '')
      .replace(/^[\s·:—-]+/, '')
      .trim();
  }, [blocked]);

  // Workgroups borrow hub profile's accent — daemon shape has no wg.accent.
  const accent = hub?.accent ?? FALLBACK_ACCENT;
  const paused = wg?.paused;
  const [tasksOpen, setTasksOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [menuAnchor, setMenuAnchor] = useState(null);
  useDismissKeyboard(menuOpen || tasksOpen || !!actionTarget);
  const listApiRef = useRef(null);

  const accentFor = useCallback(
    (name, fallback) => {
      const p = summaries.data?.profiles?.find((x) => x.name === name);
      return p?.accent ?? fallback;
    },
    [summaries.data],
  );
  const shapeFor = useCallback(
    (name) => summaries.data?.profiles?.find((x) => x.name === name)?.shape,
    [summaries.data],
  );
  const profileOf = useCallback(
    (name) => {
      const p = summaries.data?.profiles?.find((x) => sameName(x.name, name));
      return p ? { shape: p.shape, accent: p.accent } : null;
    },
    [summaries.data],
  );
  const livePhase = useMemo(() => {
    const chip = liveChip(runChips(pipelineRun, wg?.phase_map, activeTask));
    const progress = runProgress(pipelineRun);
    return progress ? { chip, count: progress.label, run: [progress.done, progress.total] } : null;
  }, [pipelineRun, wg?.phase_map, activeTask]);

  const sendMessage = async (text) => {
    const trimmed = text.trim();
    if (!trimmed || sending || paused || daemonDown) return;
    const tempSeq = -Date.now();
    const optimisticMsg = {
      seq: tempSeq,
      from: `@${profile}`,
      from_pubkey: ownPubkey,
      body: trimmed,
      pending: true,
    };
    setOptimistic((cur) => [...cur, optimisticMsg]);
    setSending(true);
    try {
      await call('host.workgroup.post', { profile, wg_id: id, text: trimmed });
      const fetched = await transcript.refresh().catch(() => null);
      taskState.refresh();
      pruneOptimistic(fetched);
    } catch (e) {
      setOptimistic((cur) =>
        cur.map((m) => (m.seq === tempSeq ? { ...m, pending: false, error: describeError(e) } : m)),
      );
    } finally {
      setSending(false);
    }
  };

  if (!endpoint) {
    return (
      <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: colors.bg }}>
        <ChatHeader kind="workgroup" accent={colors.ink3} title={id} meta="not paired" onBack={goBack} />
        <DeadEnd copy="unpaired" action="pair" />
      </SafeAreaView>
    );
  }

  if (opening || holding) {
    return (
      <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: colors.bg }}>
        <ChatHeader kind="workgroup" accent={colors.ink3} title={id} meta={<SubtitleSkeleton />} onBack={goBack} />
        <Busy fill visible={holding} label={`Opening #${id}`} />
      </SafeAreaView>
    );
  }

  if (!wg) {
    return (
      <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: colors.bg }}>
        <ChatHeader kind="workgroup" accent={colors.ink3} title={id} meta="workgroup · not found" onBack={goBack} />
        <DeadEnd copy="missingWorkgroup" error={wgs.error} onRetry={wgs.refresh} label="this workgroup" />
      </SafeAreaView>
    );
  }

  const headerMark = pipelineRunMark({ workgroup: wg, pipelineRun, offline: daemonDown });
  const statusLine = paused ? null : workgroupStatusLine(headerMark);
  const memberCount = members.length || wg.members || 0;
  const budgetCap = Number(wg.budget_usd ?? 0);
  const budgetUsed = Number(wg.spent_usd ?? 0);
  const metaTextStyle = {
    fontFamily: fonts.sans.regular,
    fontSize: fontSizes.xs,
    color: colors.ink3,
  };
  const meta = (
    <>
      <Text style={metaTextStyle}>hub</Text>
      <Fold shape={hub?.shape} color={accent} />
      <Text style={metaTextStyle}>
        {`@${profileLabel(wg.hub_id)} · ${memberCount} members`}
      </Text>
      {statusLine ? <Text style={metaTextStyle}>{`· ${statusLine}`}</Text> : null}
      {budgetCap > 0 ? (
        <Meter
          label="Workgroup budget"
          value={`$${budgetUsed.toFixed(2)}`}
          tail={`/$${budgetCap.toFixed(2)}`}
          pct={budgetUsed / budgetCap}
          color={accent}
          showPercent
        />
      ) : null}
    </>
  );

  const headerDetails = {
    hub: profileLabel(wg.hub_id),
    hubMark: <Fold shape={hub?.shape} color={accent} />,
    members: memberCount,
    status: statusLine || null,
    budget: budgetCap > 0 ? { value: `$${budgetUsed.toFixed(2)}`, tail: `/$${budgetCap.toFixed(2)}`, pct: budgetUsed / budgetCap } : null,
  };

  const togglePause = canAdmin && wg.is_hub
    ? () =>
        call('host.workgroup.action', { profile: wg.profile, wg_id: wg.id, action: paused ? 'resume' : 'pause' })
          .then(() => wgs.refresh().catch(() => {}))
          .catch((e) => toast(toastFailed(paused ? 'Couldn’t resume the workgroup' : 'Couldn’t pause the workgroup', e, { subject: { kind: 'workgroup', name: wg.id, profile: wg.profile } })))
    : null;

  const menuActions = headerMenuActions({
    noun: 'workgroup',
    paused: !!paused,
    autoRead,
    onOpenSettings: canAdmin ? () => router.push(`/wg/${wg.id}/settings`) : null,
    onTogglePause: togglePause,
    onToggleAutoRead: canAdmin
      ? () =>
          call('host.workgroup.update', { profile: wg.profile, wg_id: wg.id, auto_read: !autoRead })
            .then(() => wgs.refresh().catch(() => {}))
            .catch((e) => toast(toastFailed('Couldn’t change auto-read', e)))
      : null,
    onRefresh: () => {
      (transcript.reload ?? transcript.refresh)();
      taskState.refresh();
    },
  });

  const mentionSource = (needle) => {
    const n = needle.toLowerCase();
    return members
      .map((m) => (typeof m === 'string' ? m : m.name ?? m.handle))
      .filter((m) => m && (!n || m.toLowerCase().includes(n)))
      .map((m) => ({ id: m, role: m === wg.hub_id ? 'hub' : 'member' }));
  };

  return (
    <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: colors.bg }}>
      <ChatHeader
        kind="workgroup"
        accent={accent}
        named
        paused={!!paused}
        mark={headerMark}
        markColor={workgroupMarkAccent(headerMark, accent, accentLookup(summaries.data?.profiles))}
        flag={workgroupHeaderFlag({ mark: headerMark, status: statusLine, paused })}
        title={wg.name || wg.id}
        meta={meta}
        details={headerDetails}
        onBack={goBack}
        onMore={(anchor) => {
          setMenuAnchor(anchor ?? null);
          setMenuOpen(true);
        }}
        right={<SoundWave accent={accent} />}
        tasks={tasks.length || livePhase ? <TasksHeaderButton tasks={tasks} accent={accent} phase={livePhase} profileOf={profileOf} onPress={() => setTasksOpen(true)} /> : null}
      />
      <DaemonBanner status={daemonStatus} paired={!!endpoint} onRetry={() => transcript.refresh()} />
      {taskState.error ? (
        <Banner kind="warning">
          <Text style={{ fontFamily: fonts.sans.semibold ?? fonts.sans.medium, color: colors.ink }}>
            Workgroup state unavailable.
          </Text>
          {' '}The daemon did not answer, so the phase strip and the blocked banner may be out of date.
        </Banner>
      ) : null}
      {blocked ? (
        <View style={[WG_STYLES.banner, { backgroundColor: `${colors.danger}1f` }]}>
          <Dot color={colors.danger} pulse />
          <Text numberOfLines={2} style={[WG_STYLES.bannerText, { fontFamily: fonts.sans.medium, fontSize: fontSizes.sm, lineHeight: fontSizes.sm * 1.4, color: colors.ink2 }]}>
            <Text style={{ fontFamily: fonts.sans.semibold ?? fonts.sans.medium, color: colors.ink }}>Blocked at #{blocked.slug}.</Text>
            {blockedReason ? ` ${blockedReason}` : ''}
          </Text>
        </View>
      ) : null}
      {paused ? (
        <Banner kind="warning" action={togglePause ? 'Resume' : null} onAction={togglePause}>
          <Text style={{ fontFamily: fonts.sans.semibold ?? fonts.sans.medium, color: colors.ink }}>This workgroup is paused.</Text>
          {' '}New messages won't fire.
        </Banner>
      ) : null}
      <PipelineStrip
        run={pipelineRun}
        pending={!taskState.data && !taskState.error}
        mode={!!wg?.pipeline_mode}
        status={wg?.pipeline_status ?? null}
        pipelines={wg?.pipelines}
        launch={wg?.launch_pipeline}
        phaseMap={wg?.phase_map}
        active={activeTask}
        profileOf={profileOf}
        loadedSeqs={loadedSeqs}
        onPickSeq={(seq) => listApiRef.current?.scrollToSeq?.(seq)}
      />
      <KeyboardPane>
        <WgList
          ref={listApiRef}
          messages={messages}
          hubPubkey={hubPubkey}
          ownPubkey={ownPubkey}
          workingStale={workingStale}
          accent={accent}
          accentFor={accentFor}
          shapeFor={shapeFor}
          setActionTarget={setActionTarget}
          hubLabel={wg.hub_id}
          colors={colors}
          fonts={fonts}
          fontSizes={fontSizes}
          hydrating={transcript.loading && !transcript.data}
          imageProfile={profile}
          loadError={transcript.error && !transcript.data ? transcript.error : null}
          onRetryLoad={() => transcript.refresh()}
          paused={!!paused}
        />
        <PaneColumn>
          <Composer
            placeholder={`Direct @${profileLabel(wg.hub_id)} — your input becomes a #task`}
            accent={accent}
            disabled={!!paused || daemonDown}
            offline={daemonDown}
            onSend={sendMessage}
            mentionSource={mentionSource}
            seedText={composerSeed?.text}
            seedKey={composerSeed?.key}
          />
        </PaneColumn>
      </KeyboardPane>
      <ActionSheet
        open={menuOpen}
        anchor={menuAnchor}
        onClose={() => setMenuOpen(false)}
        title={wg.name || wg.id}
        subtitle="Workgroup"
        actions={menuActions}
      />
      <MessageActionsSheet
        target={actionTarget}
        onClose={() => setActionTarget(null)}
        onEdit={(t) => {
          setComposerSeed({ text: t.text ?? '', key: Date.now() });
          setActionTarget(null);
        }}
        onRetry={(t) => {
          setActionTarget(null);
          if (t?.text) sendMessage(t.text);
        }}
      />
      <TasksSheet
        open={tasksOpen}
        onClose={() => setTasksOpen(false)}
        tasks={tasks}
        workgroupId={wg.name || wg.id}
        accent={accent}
        onPick={(seq) => listApiRef.current?.scrollToSeq?.(seq)}
      />
    </SafeAreaView>
  );
}
