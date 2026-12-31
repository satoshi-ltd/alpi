import { useLocalSearchParams, useRouter } from 'expo-router';
import { memo, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { DeadEnd } from '../../src/components/DeadEnd';
import { FlatList, StyleSheet, Text, View } from 'react-native';
import { KeyboardPane } from '../../src/components/KeyboardPane';
import { SafeAreaView } from 'react-native-safe-area-context';
import { mobile, radii, space, typeLeading, typography } from '../../src/theme/tokens';

import { ActionSheet } from '../../src/components/ActionSheet';
import { MARK_SIZES } from '../../../common/agentMarks.mjs';
import { Button } from '../../src/components/Button';
import { Banner } from '../../src/components/Banner';
import { bannerTones } from '../../src/components/bannerTones';
import { DaemonBanner, isDaemonDown } from '../../src/components/DaemonBanner';
import { Icon } from '../../src/components/Icon';
import { Meter } from '../../src/components/Meter';
import { Pressable } from '../../src/components/Pressable';
import { useToast } from '../../src/components/Toast';
import { copyText } from '../../src/lib/clipboard';
import { ProfileAssistantMessage, ProfileUserMessage } from '../../src/features/chat/Bubble';
import { ProcessBlock } from '../../src/features/chat/ProcessBlock';
import { TURN_GAP } from '../../src/features/chat/processRow';
import { turnParts } from '../../../common/reasoningSteps.mjs';
import { ChatHeader, headerMenuActions } from '../../src/features/chat/ChatHeader';
import { profileHeaderFlag } from '../../src/features/chat/headerFlag';
import { SoundWave } from '../../src/features/chat/SoundWave';
import { useBack } from '../../src/hooks/useBack';
import { enqueueReadAloud } from '../../src/lib/readAloud';
import { Composer } from '../../src/features/chat/Composer';
import { stripProducedImageMarkdown } from '../../../common/producedAttachments.mjs';
import { MessageActionsSheet } from '../../src/features/chat/MessageActionsSheet';
import { ModelEffortSheets } from '../../src/features/chat/ModelEffortSheets';
import { modelChipLabel, modelChipParts } from '../../src/features/chat/modelChip';
import { EnterOnce, listDismissMode, useSeenIds } from '../../src/features/chat/chatMotion';
import { useReduceMotion } from '../../src/lib/reduceMotion';
import { agentTurnTarget, retryTextFor, showsMoreButton } from '../../src/features/chat/messageActions';
import { visibleWindow } from '../../src/lib/chatWindow';
import { compactProducedTool } from '../../../common/producedAttachments.mjs';
import { modelLabel, modelProvider } from '../../src/lib/modelLabel';
import { isBorn } from '../../../common/bornProfiles.mjs';
import { profileLabel } from '../../src/lib/profileName';
import { mergeStreamingTurn, isInterruptedTurn, isUnfinishedStub, followableStub, liveTurnFor, consumeAutoRead, routedModelFor, baselineModelFor, turnFrontier, turnLandedSince, reasoningStreams } from '../../src/features/chat/chatTurns';
import { ChatSkeleton } from '../../src/features/chat/ChatSkeleton';
import { EmptyThread } from '../../src/features/chat/EmptyThread';
import { introBio, introSession } from '../../../common/threadIntro.mjs';
import { KeyboardDismissArea } from '../../src/components/KeyboardDismissArea';
import { useDismissKeyboard } from '../../src/hooks/useDismissKeyboard';
import { JumpToLatest, useHistoryScroll } from '../../src/features/chat/JumpToLatest';
import { LoadFailed } from '../../src/components/LoadFailed';
import { askUserNoAnswerTag } from '../../src/features/chat/askUserAnswer';
import { Fold } from '../../src/components/Fold';
import { HandoffScreen, useHandoffScreen } from '../../src/features/handoff/transitionMotion';
import { useDictation } from '../../src/features/chat/useDictation';
import { SessionsSheet } from '../../src/features/sheets/SessionsSheet';
import { useChatSend } from '../../src/hooks/useChatSend';
import { profileKey, useActivity } from '../../src/hooks/useActivity';
import { composerLightMode } from '../../../common/composerLight.mjs';
import { sessionMarkKey, useSessionMark } from '../../src/lib/sessionMark';
import { oversizeError, resolveAttachmentMime, stageAttachment } from '../../src/lib/attachments';
import { useProfileSummaries, useSessionsList } from '../../src/hooks/useDaemonData';
import { isMissingSession, useSessionTranscript } from '../../src/hooks/useSessionTranscript';
import { useSessionRefresh } from '../../src/features/chat/useSessionRefresh';
import { useEventEffect } from '../../src/hooks/useEvents';
import { useTurnFollow } from '../../src/hooks/useTurnFollow';
import { useEndpoint } from '../../src/lib/EndpointContext';
import { isForeignConnection } from '../../src/features/aln/deeplink';
import { CONTENT_MAX_W, PANE_PAD_X } from '../../src/lib/panes';
import { profileEmptyState } from '../../src/lib/profileReady';
import { markProfileRead } from '../../src/lib/readState';
import { usePane } from '../../src/nav/PaneContext';
import { useTheme } from '../../src/theme/ThemeContext';
import { useCanAdminEarly } from '../../src/hooks/useActiveRole';
import { useAttention } from '../../src/hooks/useAttention';
import { flagCount } from '../../../common/attention.mjs';
import { Busy } from '../../src/components/Busy';
import { useBusyVisible } from '../../src/hooks/useBusyVisible';
import { SubtitleSkeleton } from '../../src/components/SubtitleSkeleton';
import { code } from '../../src/theme/code';
import { toastFailed } from '../../../common/toastSpec.mjs';

function relativeTime(ms) {
  if (!ms) return '';
  const diff = Date.now() - ms;
  if (diff < 60_000) return 'now';
  if (diff < 3_600_000) return `${Math.round(diff / 60_000)}m`;
  if (diff < 86_400_000) return `${Math.round(diff / 3_600_000)}h`;
  return `${Math.round(diff / 86_400_000)}d`;
}

const INITIAL_PAGE = 30;
const PAGE_STEP = 30;

const TURN_STYLES = StyleSheet.create({
  block: { gap: TURN_GAP, paddingTop: space.s8 },
  listContent: { paddingTop: space.s5, paddingBottom: space.s5 },
  contentColumn: { alignSelf: 'center', width: '100%', maxWidth: CONTENT_MAX_W },
  error: { paddingHorizontal: PANE_PAD_X },
  unfinished: { paddingHorizontal: PANE_PAD_X },
  routedModel: { paddingHorizontal: PANE_PAD_X },
});

// Always the same element shape: swapping View for bare children on a fold flip remounts the composer and drops its text.
function PaneColumn({ children }) {
  const { twoPane } = usePane();
  return <View style={twoPane ? TURN_STYLES.contentColumn : undefined}>{children}</View>;
}

function AnswerWarning({ error, answer }) {
  const { colors, fonts, fontSizes, mode } = useTheme();
  const toast = useToast();
  const { surface, lead } = bannerTones('danger', colors, mode);
  const copy = async () => {
    const ok = await copyText(answer);
    toast(ok ? { title: 'Copied', kind: 'success' } : { title: 'Couldn’t copy', kind: 'danger' });
  };
  return (
    <View style={{ backgroundColor: surface, paddingHorizontal: PANE_PAD_X, paddingTop: space.s4, paddingBottom: space.s1 }}>
      <View style={{ flexDirection: 'row', gap: space.s2 }}>
        <Icon name="triangle-alert" size="xs" color={lead} />
        <Text
          accessibilityRole="alert"
          style={{ flex: 1, color: colors.ink2, fontFamily: fonts.sans.medium, fontSize: fontSizes.sm, lineHeight: Math.round(fontSizes.sm * typeLeading.small) }}
        >
          {error}
        </Text>
      </View>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel="Copy answer"
        onPress={copy}
        style={{ flexDirection: 'row', alignItems: 'center', alignSelf: 'stretch', gap: space.s2, marginLeft: space.s8, minHeight: mobile.tap }}
      >
        <Icon name="copy" size="xs" color={colors.ink} />
        <Text style={{ flexShrink: 1, color: colors.ink, fontFamily: fonts.sans.semibold, fontSize: fontSizes.sm }}>Copy answer</Text>
      </Pressable>
    </View>
  );
}

const TurnBlock = memo(function TurnBlock({ turn, turnIndex, profileName, profileModel, accent, shape, colors, fonts, fontSizes, onActionTarget, last = false }) {
  const ts = turn.at ? relativeTime(turn.at * 1000) : '';
  const answeredTs = turn.ended_at ? relativeTime(turn.ended_at * 1000) : ts;
  const parts = turnParts(turn);
  const lastAnswer = parts.askUsers[parts.askUsers.length - 1]?.result;
  // Suppress only on exact echo; useful commentary after cancel/timeout/no-handler stays visible.
  const assistantEchoesAsk = lastAnswer && turn.assistant?.trim() === lastAnswer;
  const showAssistant = (!!turn.assistant || turn.output_attachments?.length > 0) && !assistantEchoesAsk;
  const copyable = turn.error && !turn.pending && showAssistant
    ? stripProducedImageMarkdown(turn.assistant, turn.output_attachments)
    : null;
  const routedModel = routedModelFor(turn, profileModel);
  const active = turn.pending && !showAssistant;
  const reasoningLive = reasoningStreams(turn, parts.reasoning, showAssistant);
  const openAgentActions = () => onActionTarget(agentTurnTarget(turn, {
    profileName,
    accent,
    turnIndex,
    exportBody: stripProducedImageMarkdown(turn.assistant, turn.output_attachments),
  }));
  return (
    <View style={TURN_STYLES.block}>
      {turn.user ? (
        <ProfileUserMessage
          text={turn.user}
          ts={ts}
          attachments={turn.attachments}
          profile={profileName}
          onLongPress={() => onActionTarget({ kind: 'user', text: turn.user, turnIndex })}
        />
      ) : null}
      <ProcessBlock
        turn={turn}
        tools={parts.tools.map((t) => compactProducedTool(t, turn.output_attachments))}
        reasoning={parts.reasoning}
        seconds={parts.reasonedSeconds}
        reasoningLive={reasoningLive}
        answered={showAssistant}
        showReasoning={!!parts.reasoning || active}
        running={!!turn.pending}
        accent={accent}
        shape={shape}
      />
      {parts.askUsers.map((a, i) => (
        <AskUserAnswer
          key={`a-${a.tool_id ?? i}`}
          result={a.result}
          question={a.question}
          accent={accent}
          shape={shape}
          colors={colors}
          fonts={fonts}
          fontSizes={fontSizes}
        />
      ))}
      {showAssistant ? (
        <ProfileAssistantMessage
          text={turn.assistant}
          ts={turn.pending ? '' : answeredTs}
          live={!!turn.pending}
          attachments={turn.output_attachments}
          profile={profileName}
          accent={accent}
          onLongPress={openAgentActions}
          onMore={showsMoreButton({ last, turn }) ? openAgentActions : undefined}
        />
      ) : null}
      {showAssistant && routedModel ? (
        <Text style={[TURN_STYLES.routedModel, { color: colors.ink3, ...code(fonts, fontSizes.sm) }]}>
          ⇢ {routedModel}
        </Text>
      ) : null}
      {isInterruptedTurn(turn) ? (
        <Text style={[TURN_STYLES.unfinished, { color: colors.ink3, fontFamily: fonts.sans.regular, fontSize: fontSizes.sm }]}>
          Interrupted before final reply
        </Text>
      ) : null}
      {copyable?.trim() ? (
        <AnswerWarning error={turn.error} answer={copyable} />
      ) : turn.error ? (
        <Text style={[TURN_STYLES.error, { color: colors.dangerText, fontFamily: fonts.sans.regular, fontSize: fontSizes.sm }]}>
          {turn.error}
        </Text>
      ) : null}
    </View>
  );
});

function AskUserAnswer({ result, question, accent, shape, colors, fonts, fontSizes }) {
  const noAnswerTag = askUserNoAnswerTag(result);
  if (noAnswerTag) {
    return (
      <View style={{ paddingHorizontal: PANE_PAD_X }}>
        <View
          style={{
            borderRadius: radii.surface,
            paddingHorizontal: space.s5,
            paddingVertical: space.s4,
            gap: space.s2,
          }}
        >
          <Text style={{ fontFamily: fonts.sans.medium, fontSize: fontSizes[typography.chat.size], color: colors.ink3 }}>
            {question || result}
          </Text>
          <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.s2 }}>
            <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink3 }}>∅</Text>
            <Text style={{ fontFamily: fonts.sans.regular, fontSize: fontSizes.sm, color: colors.ink3 }}>
              {noAnswerTag}
            </Text>
          </View>
        </View>
      </View>
    );
  }
  return (
    <View style={{ flexDirection: 'row', alignItems: 'center', gap: space.s3, paddingHorizontal: PANE_PAD_X }}>
      <Fold shape={shape} color={accent} />
      <Text
        style={{
          flex: 1,
          fontFamily: fonts.sans.regular,
          fontSize: fontSizes[typography.chat.size],
          color: colors.ink,
        }}
      >
        {result}
      </Text>
    </View>
  );
}

function ChatList({ inset, reading, onReading, turns, pendingTurn, hydrating, profileName, model, accent, shape, markState, intro = null, onContinue = null, onActionTarget, colors, fonts, fontSizes, turnsBase = 0, hasMoreRemote = false, onLoadOlder, loadError = null, onRetryLoad }) {
  const [pageSize, setPageSize] = useState(INITIAL_PAGE);
  const history = useHistoryScroll(onReading, reading && inset ? mobile.tap + space.s1 : inset);
  const listRef = useRef(null);
  const { twoPane } = usePane();
  const reduceMotion = useReduceMotion();

  const full = useMemo(
    () => mergeStreamingTurn(turns, pendingTurn),
    [turns, pendingTurn],
  );
  const lastTurnIndex = turnsBase + full.length - 1;
  const turnIds = useMemo(() => full.map((_, i) => turnsBase + i), [full, turnsBase]);
  const { isFresh, markSeen } = useSeenIds(turnIds, !hydrating);

  const visible = useMemo(
    () => visibleWindow(full, pageSize, turnsBase),
    [full, pageSize, turnsBase],
  );
  const hasMore = full.length > pageSize || hasMoreRemote;

  const renderItem = useCallback(
    ({ item }) => (
      <EnterOnce id={item.turnIndex} fresh={!reduceMotion && isFresh(item.turnIndex)} onSeen={markSeen}>
        <TurnBlock
          turn={item.turn}
          turnIndex={item.turnIndex}
          profileName={profileName}
          profileModel={model}
          accent={accent}
          shape={shape}
          colors={colors}
          fonts={fonts}
          fontSizes={fontSizes}
          onActionTarget={onActionTarget}
          last={item.turnIndex === lastTurnIndex}
        />
      </EnterOnce>
    ),
    [profileName, model, accent, shape, colors, fonts, fontSizes, onActionTarget, lastTurnIndex, reduceMotion, isFresh, markSeen],
  );

  if (hydrating && full.length === 0) {
    return <KeyboardDismissArea><ChatSkeleton kind="profile" accent={accent} /></KeyboardDismissArea>;
  }
  if (full.length === 0 && loadError) {
    return <KeyboardDismissArea><LoadFailed label="this conversation" error={loadError} onRetry={onRetryLoad} /></KeyboardDismissArea>;
  }
  if (full.length === 0) {
    return (
      <KeyboardDismissArea>
        <EmptyThread
          heading="Start a new thread"
          detail={modelLabel(model)}
          accent={accent}
          shape={shape}
          state={markState}
          bio={intro?.bio}
          session={intro?.session}
          onContinue={onContinue}
          wake={isBorn(profileName)}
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
      keyExtractor={(item) => String(item.turnIndex)}
      renderItem={renderItem}
      {...history.events}
      keyboardDismissMode={listDismissMode()}
      keyboardShouldPersistTaps="handled"
      contentContainerStyle={twoPane ? [TURN_STYLES.listContent, TURN_STYLES.contentColumn] : [TURN_STYLES.listContent, inset ? { paddingBottom: inset + space.s6 } : null]}
      onEndReached={hasMore ? () => {
        if (full.length <= pageSize && hasMoreRemote) onLoadOlder?.();
        setPageSize((n) => n + PAGE_STEP);
      } : undefined}
      onEndReachedThreshold={0.5}
      initialNumToRender={12}
      maxToRenderPerBatch={10}
      windowSize={9}
      removeClippedSubviews={!reading}
      ListFooterComponent={
        hasMore ? (
          <Busy size={18} label="Earlier messages" style={{ padding: space.s5, justifyContent: 'center' }} />
        ) : <View style={{ height: space.s1 }} />
      }
    />
    <JumpToLatest visible={history.visible} onPress={() => listRef.current?.scrollToOffset?.({ offset: 0, animated: !reduceMotion })} />
    </View>
  );
}

function NeedsSetup({ name, accent, shape, state, paused = false, onSetupProvider, onPickModel }) {
  const { colors, fonts, fontSizes, lineHeights } = useTheme();
  const isModel = state === 'needs-model';
  const action = isModel ? onPickModel : onSetupProvider;
  return (
    <View style={{ flex: 1, alignItems: 'center', justifyContent: 'center', padding: space.s10, gap: space.s6 }}>
      <Fold shape={shape} color={accent} size={MARK_SIZES.hero} state={paused ? 'paused' : 'needs'} />
      <Text style={{ fontFamily: fonts.sans.semibold, fontSize: fontSizes.xl, color: colors.ink, marginTop: space.s3 }}>
        @{profileLabel(name)} needs {isModel ? 'a model' : 'a provider'}
      </Text>
      <Text
        style={{
          fontFamily: fonts.sans.regular,
          fontSize: fontSizes.md,
          color: colors.ink2,
          textAlign: 'center',
          lineHeight: fontSizes.md * lineHeights.normal,
        }}
      >
        {action
          ? isModel
            ? "Pick from one of the providers you've already connected."
            : 'Add an LLM provider (cloud or local Ollama) to start chatting.'
          : 'Ask the host admin to finish setting up this profile.'}
      </Text>
      {action ? (
        <View style={{ marginTop: space.s4 }}>
          <Button
            title={isModel ? 'Pick a model' : 'Set up provider'}
            size="lg"
            onPress={action}
          />
        </View>
      ) : null}
    </View>
  );
}

export default function ProfileChat() {
  const { id, connectionId, sid, fresh } = useLocalSearchParams();
  const goBack = useBack();
  const { colors } = useTheme();
  const { activeId } = useEndpoint();
  const { twoPane } = usePane();
  const reduceMotion = useReduceMotion();
  const handoff = useHandoffScreen(id, !twoPane && !reduceMotion);
  if (isForeignConnection(activeId, connectionId)) {
    return (
      <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: colors.bg }}>
        <ChatHeader kind="profile" accent={colors.ink3} title={`@${profileLabel(id)}`} meta="other connection" onBack={goBack} />
        <DeadEnd copy="foreignConnection" action="connection" />
      </SafeAreaView>
    );
  }
  return (
    <HandoffScreen.Provider value={handoff}>
      <ProfileChatInner key={`${activeId ?? ''}:${id}:${sid ?? ''}:${fresh ?? ''}`} />
    </HandoffScreen.Provider>
  );
}

const SPENT_REPLIES = new Set();

function ProfileChatInner() {
  const { id, sid, fresh, draft } = useLocalSearchParams();
  const replyPending = !!fresh && !SPENT_REPLIES.has(fresh);
  const startFresh = !sid && replyPending;
  const router = useRouter();
  const goBack = useBack();
  const { colors, fonts, fontSizes } = useTheme();
  const { twoPane } = usePane();
  const canAdmin = useCanAdminEarly();
  const { att } = useAttention(canAdmin ? id : null);
  const failedJobs = canAdmin ? flagCount(att, 'schedule') : 0;
  const { endpoint, call, probeState } = useEndpoint();
  const summaries = useProfileSummaries();
  const sessionsList = useSessionsList(id);

  const daemonStatus = endpoint ? probeState?.get(endpoint.id) ?? 'unknown' : 'offline';
  const daemonDown = !!endpoint && isDaemonDown(daemonStatus);

  const profile = useMemo(
    () => summaries.data?.profiles?.find((p) => p.name === id) ?? null,
    [summaries.data, id],
  );
  const opening = summaries.loading && !profile;
  const holding = useBusyVisible(opening);

  const intro = useMemo(() => ({ bio: introBio(profile), session: introSession(profile) }), [profile]);
  const latestChatId =
    profile?.latest_session?.kind === 'chat' ? profile.latest_session.id : null;
  const seedSessionId = useMemo(() => {
    if (latestChatId) return latestChatId;
    const sessions = sessionsList.data?.sessions ?? [];
    return sessions.find((s) => (s.kind ?? 'chat') === 'chat')?.id ?? null;
  }, [latestChatId, sessionsList.data]);

  const [sessionId, setSessionId] = useState(startFresh ? null : sid || latestChatId);
  const [sessionPicked, setSessionPicked] = useState(startFresh);
  // Seed-only — once sessionId is set we stop watching latestChatId so a later session_changed can't yank the user into a different chat mid-conversation.
  useEffect(() => {
    if (sessionPicked || sessionId || !seedSessionId) return;
    setSessionId(seedSessionId);
  }, [sessionPicked, sessionId, seedSessionId]);
  const session = useSessionTranscript(id, sessionId);
  // latest_session in host.profile.summaries is connection-agnostic, so it can seed a session this connection may neither read nor post to.
  useEffect(() => {
    if (!sessionId || !isMissingSession(session.error)) return;
    setSessionPicked(true);
    setSessionId(null);
  }, [sessionId, session.error]);
  const sessionData = session.data;
  const turnsBase = session.turnsOffset;
  const totalTurns = session.totalTurns;
  const sessionInFlight = session.inFlight;
  const hasMoreRemote = session.hasMore;
  const loadOlder = session.loadOlder;

  const latestSessionTs =
    profile?.latest_session?.updated_at ??
    profile?.latest_session?.mtime ??
    profile?.latest_session?.started_at ??
    0;
  useEffect(() => {
    if (!profile?.name || !latestSessionTs) return;
    markProfileRead(endpoint?.id, profile.name, latestSessionTs);
  }, [endpoint?.id, profile?.name, latestSessionTs]);

  const [ctxWindow, setCtxWindow] = useState(null);
  useEffect(() => {
    if (!endpoint || !profile?.name || !profile?.model) {
      setCtxWindow(null);
      return undefined;
    }
    let cancelled = false;
    call('host.model.ctx_window', { profile: profile.name, model: profile.model })
      .then((r) => {
        if (cancelled) return;
        setCtxWindow(Number(r?.ctx_window) || null);
      })
      .catch(() => {
        if (!cancelled) setCtxWindow(null);
      });
    return () => {
      cancelled = true;
    };
  }, [endpoint, profile?.name, profile?.model, call]);

  const hydrating = sessionId
    ? !session.settled
    : !sessionPicked && (!!seedSessionId || (sessionsList.loading && !sessionsList.data));

  const toast = useToast();
  const dictation = useDictation({
    profile: id,
    onError: (e) => toast(typeof e === 'string' ? { title: e, kind: 'info' } : toastFailed('Couldn’t transcribe', e?.message || e)),
    onWarning: (e) => toast(toastFailed('Couldn’t switch language', e?.message || e)),
  });
  const [actionTarget, setActionTarget] = useState(null);
  const [sessionsOpen, setSessionsOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [menuAnchor, setMenuAnchor] = useState(null);

  const accent = profile?.accent ?? colors.ink3;

  const sessionRefresh = useSessionRefresh({ sessionId, refreshList: sessionsList.refresh, refreshSession: session.refresh });
  const refreshSession = sessionRefresh.refresh;

  const { send: streamSend, cancel: streamCancel, isSending, leaveSession, pendingTurn: sentTurn, isStreaming } = useChatSend({
    profile: id,
    sessionId,
    onCompleted: async ({ ok, sessionId: streamSid, baseline } = {}) => {
      if (streamSid && streamSid !== sessionId) {
        setSessionPicked(true);
        setSessionId(streamSid);
      }
      sessionRefresh.turnFinished(ok ? streamSid || sessionId : null);
      (sessionsList.invalidate ?? sessionsList.refresh)();
      const snap = await session.refresh(streamSid || sessionId);
      if (turnLandedSince(snap, baseline)) return true;
      if (ok) toast({ title: 'Answer saved, not shown', hint: 'The transcript didn’t load: refresh from the ··· menu', kind: 'warning' });
      return false;
    },
  });
  const pendingTurn = sentTurn?.error && (sentTurn.sessionId ?? null) !== (sessionId ?? null) ? null : sentTurn;

  const { states: activityStates } = useActivity();
  const headerMark = useSessionMark({
    key: sessionMarkKey(id),
    scope: `${endpoint?.id ?? ''}:${id}`,
    session: sessionId,
    paused: !!profile?.paused,
    offline: daemonDown,
    working: isStreaming || sessionInFlight,
    needs: activityStates?.get(profileKey(id))?.state === 'needs-you',
    error: !!pendingTurn?.error && !pendingTurn?.pending,
    cancelled: !!pendingTurn?.cancelled,
  });

  useEventEffect('session_changed', (ev) => {
    if (ev.data?.profile === id) sessionRefresh.onSessionChanged(ev);
  });

  const followStub = useMemo(
    () => (sessionId && !daemonDown ? followableStub(sessionData?.turns, { pendingTurn, sessionInFlight }) : null),
    [pendingTurn, sessionId, sessionData, sessionInFlight, daemonDown],
  );
  const last = sessionData?.turns?.at(-1);
  const follow = useTurnFollow({
    profile: id, sessionId, active: !!followStub, onDone: refreshSession,
    stub: !pendingTurn?.pending && isUnfinishedStub(last) ? last : null,
  });
  const liveTurn = liveTurnFor({ pendingTurn, followTurn: follow.turn, snap: { data: sessionData, turnsOffset: turnsBase, totalTurns } });

  const [voiceCfg, setVoiceCfg] = useState({ voiceId: null, autoRead: false });
  const [detail, setDetail] = useState(null);
  const [modelSheetOpen, setModelSheetOpen] = useState(false);
  useDismissKeyboard(menuOpen || sessionsOpen || modelSheetOpen || !!actionTarget);
  const loadVoiceCfg = useCallback(() => {
    if (!id) return;
    call('host.profile.detail', { profile: id })
      .then((d) => {
        setDetail(d ?? null);
        setVoiceCfg({ voiceId: d?.voice_id ?? null, autoRead: !!d?.voice_auto_read });
      })
      .catch(() => {});
  }, [id, call]);
  useEffect(() => { loadVoiceCfg(); }, [loadVoiceCfg]);
  useEventEffect('config_changed', (ev) => {
    if (ev?.data?.profile && ev.data.profile !== id) return;
    loadVoiceCfg();
  });

  const prevPendingRef = useRef(false);
  const lastPreviewRef = useRef('');
  // fire only on the pendingTurn truthy→null edge, never on history load
  useEffect(() => {
    if (pendingTurn?.error) {
      prevPendingRef.current = false;
      lastPreviewRef.current = '';
      return;
    }
    if (pendingTurn?.assistant) lastPreviewRef.current = pendingTurn.assistant;
    const was = prevPendingRef.current;
    const now = !!pendingTurn;
    prevPendingRef.current = now;
    if (!(was && !now)) return;
    const ts = sessionData?.turns ?? [];
    const { speak, nextStreamed } = consumeAutoRead(lastPreviewRef.current, voiceCfg.autoRead, ts);
    lastPreviewRef.current = nextStreamed;
    if (speak) {
      const idx = turnsBase + ts.length - 1;
      enqueueReadAloud({
        call,
        key: `chat:${id}:${idx}`,
        voiceId: voiceCfg.voiceId || 'en-US-AriaNeural',
        text: speak,
        accent,
        profile: id,
      });
    }
  }, [pendingTurn, voiceCfg, sessionData, turnsBase, call, id, accent]);

  const [reading, setReading] = useState(false);
  const [headerInset, setHeaderInset] = useState(0);
  const [listKey, setListKey] = useState(0);
  const pickSession = (sid) => {
    if (sid !== sessionId || !sid) {
      setReading(false);
      setListKey((n) => n + 1);
    }
    if (sentTurn && (!sid || sid !== (sentTurn.sessionId ?? sessionId))) {
      prevPendingRef.current = false;
      lastPreviewRef.current = '';
      leaveSession();
    }
    setSessionPicked(true);
    setSessionId(sid);
  };

  const sendMessage = (text, options) => {
    if (profile?.paused || daemonDown || isSending()) return;
    streamSend(text, {
      ...options,
      baseline: turnFrontier({ data: sessionData, turnsOffset: turnsBase, totalTurns }),
    });
  };
  const [composerSeed, setComposerSeed] = useState(null);
  const [pendingRewriteIndex, setPendingRewriteIndex] = useState(null);
  const onEditTarget = (target) => {
    setComposerSeed({ text: target.text ?? '', key: Date.now() });
    setPendingRewriteIndex(Number.isInteger(target.turnIndex) ? target.turnIndex : null);
    setActionTarget(null);
  };
  const onRetryTarget = (target) => {
    setActionTarget(null);
    const text = retryTextFor(target);
    if (!text) return;
    const opts = Number.isInteger(target.turnIndex) ? { rewriteFromTurn: target.turnIndex } : undefined;
    sendMessage(text, opts);
  };
  const [attachments, setAttachments] = useState([]);
  const [draftText, setDraftText] = useState(() => (typeof draft === 'string' && (replyPending || !fresh) ? draft : ''));
  const pickAttachment = async () => {
    if (!profile?.name || !endpoint) return;
    try {
      const DocumentPicker = await import('expo-document-picker');
      const res = await DocumentPicker.getDocumentAsync({
        type: '*/*',
        multiple: false,
        copyToCacheDirectory: true,
      });
      if (res.canceled) return;
      const asset = res.assets?.[0];
      if (!asset) return;
      if (Number.isFinite(asset.size) && asset.size > 0) {
        const err = oversizeError(asset.name, resolveAttachmentMime(asset.name, asset.mimeType), asset.size);
        if (err) throw new Error(err);
      }
      const { readAsStringAsync } = await import('expo-file-system/legacy').catch(() => import('expo-file-system'));
      const base64 = await readAsStringAsync(asset.uri, { encoding: 'base64' });
      const staged = await stageAttachment(call, {
        profile: profile.name, name: asset.name, mime: asset.mimeType, base64,
        size: asset.size,
      });
      setAttachments((prev) => [...prev, { ...staged, localUri: asset.uri }]);
    } catch (e) {
      toast(toastFailed('Couldn’t attach the file', e?.message || e));
    }
  };
  const onComposerSend = (text, atts) => {
    const opts = Number.isInteger(pendingRewriteIndex) ? { rewriteFromTurn: pendingRewriteIndex } : {};
    if (atts?.length) opts.attachments = atts;
    setPendingRewriteIndex(null);
    setAttachments([]);
    setDraftText('');
    if (fresh) SPENT_REPLIES.add(fresh);
    sendMessage(text, opts);
  };

  if (!endpoint) {
    return (
      <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: colors.bg }}>
        <ChatHeader kind="profile" accent={colors.ink3} title={`@${profileLabel(id)}`} meta="not paired" onBack={goBack} />
        <DeadEnd copy="unpaired" action="pair" />
      </SafeAreaView>
    );
  }

  if (opening || holding) {
    return (
      <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: colors.bg }}>
        <ChatHeader kind="profile" accent={colors.ink3} title={`@${profileLabel(id)}`} meta={<SubtitleSkeleton />} onBack={goBack} />
        <Busy fill visible={holding} label={`Opening @${profileLabel(id)}`} />
      </SafeAreaView>
    );
  }

  if (!profile) {
    return (
      <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: colors.bg }}>
        <ChatHeader kind="profile" accent={colors.ink3} title={`@${profileLabel(id)}`} meta="profile · not found" onBack={goBack} />
        <DeadEnd copy="missingProfile" error={summaries.error} onRetry={summaries.refresh} label="this profile" />
      </SafeAreaView>
    );
  }

  const emptyState = profileEmptyState(profile); // 'ready' | 'needs-model' | 'needs-provider'
  const blocked = emptyState !== 'ready';
  // Format helpers — fmtTokens compacts to K / M like desktop ProfileChatHeader fmtCount.
  const fmtTokens = (n) => {
    if (!n) return '0';
    if (n < 1000) return `${n}`;
    if (n < 1_000_000) return `${(n / 1000).toFixed(n < 10_000 ? 1 : 0)}K`;
    return `${(n / 1_000_000).toFixed(1)}M`;
  };
  const ctxUsed = sessionData?.last_ctx_tokens ?? 0;
  const budgetCap = Number(profile.budget_daily_usd ?? 0);
  const budgetUsed = Number(profile.budget_used_usd ?? 0);
  const shownModel = modelLabel(profile.model);
  const headerMeta =
    emptyState === 'needs-provider'
      ? 'profile · no provider'
      : emptyState === 'needs-model'
        ? 'profile · pick a model'
        : (
            <>
              {shownModel ? (
                <Text
                  numberOfLines={1}
                  style={{ ...code(fonts, fontSizes.sm), color: colors.ink2 }}
                >
                  {shownModel}
                </Text>
              ) : null}
              {ctxWindow && ctxWindow > 0 ? (
                <Meter
                  label="Context window"
                  value={fmtTokens(ctxUsed)}
                  tail={`/${fmtTokens(ctxWindow)}`}
                  pct={ctxUsed / ctxWindow}
                  color={accent}
                  showPercent={twoPane}
                  compactText={twoPane ? null : `· ${Math.round(Math.min(1, Math.max(0, ctxUsed / ctxWindow)) * 100)}% ctx`}
                />
              ) : null}
              {budgetCap > 0 ? (
                <Meter
                  label="Daily budget"
                  value={`$${budgetUsed.toFixed(2)}`}
                  tail={`/$${budgetCap.toFixed(2)}`}
                  pct={budgetUsed / budgetCap}
                  color={accent}
                  showPercent={twoPane}
                  compactText={twoPane ? null : `· $${budgetUsed.toFixed(2)} today`}
                />
              ) : null}
            </>
          );

  const hasDetails = !!shownModel || (ctxWindow && ctxWindow > 0) || budgetCap > 0;
  const headerDetails = !hasDetails ? null : {
    model: shownModel,
    provider: modelProvider(profile.model) || null,
    context: ctxWindow && ctxWindow > 0 ? { value: fmtTokens(ctxUsed), tail: `/${fmtTokens(ctxWindow)}`, pct: ctxUsed / ctxWindow } : null,
    cost: budgetCap > 0 ? { value: `$${budgetUsed.toFixed(2)}`, tail: `/$${budgetCap.toFixed(2)}`, pct: budgetUsed / budgetCap } : null,
  };

  const headerFlag = profileHeaderFlag({
    ctxPct: ctxWindow && ctxWindow > 0 ? ctxUsed / ctxWindow : 0,
    budgetPct: budgetCap > 0 ? budgetUsed / budgetCap : 0,
    paused: !!profile.paused,
  });
  const menuSubtitle = [
    profile.model || 'Profile',
    ctxWindow && ctxWindow > 0 ? `${Math.round(Math.min(1, Math.max(0, ctxUsed / ctxWindow)) * 100)}% context` : null,
    budgetCap > 0 ? `$${budgetUsed.toFixed(2)} of $${budgetCap.toFixed(2)} today` : null,
  ].filter(Boolean).join(' · ');
  const turns = sessionData?.turns ?? [];
  const floating = !twoPane && !profile.paused && !daemonDown && emptyState === 'ready' && !!(turns.length || liveTurn);
  const paused = !!profile.paused;
  const chipLabel = canAdmin ? modelChipLabel(profile.model, detail?.model_reasoning_effort) : '';
  const chipParts = canAdmin ? modelChipParts(profile.model, detail?.model_reasoning_effort) : null;
  const togglePause = canAdmin
    ? () =>
        call('host.config.set_field', { profile: id, key: 'paused', value: paused ? 'false' : 'true' })
          .then(() => summaries.refresh().catch(() => {}))
          .catch((e) => toast(toastFailed(`Couldn’t ${paused ? 'resume' : 'pause'} ${profileLabel(id)}`, e, { subject: id })))
    : null;
  const saveProfileField = (key, value) =>
    call('host.config.set_field', { profile: id, key, value }).then(() => {
      summaries.refresh();
      loadVoiceCfg();
    });

  const menuActions = headerMenuActions({
    noun: 'profile',
    paused,
    autoRead: voiceCfg.autoRead,
    onOpenSettings: canAdmin ? () => router.push(`/profile/${profile.name}/settings`) : null,
    onTogglePause: togglePause,
    onToggleAutoRead: canAdmin
      ? () =>
          call('host.voice.set_auto_read', { profile: id, enabled: !voiceCfg.autoRead })
            .then(loadVoiceCfg)
            .catch((e) => toast(toastFailed('Couldn’t change auto-read', e, { subject: id })))
      : null,
    onOpenSkills: canAdmin ? () => router.push(`/profile/${profile.name}/brain/skills`) : null,
    onOpenMemory: canAdmin ? () => router.push(`/profile/${profile.name}/brain/memory`) : null,
    onOpenTools: canAdmin ? () => router.push(`/profile/${profile.name}/brain/tools`) : null,
    onOpenSchedule: canAdmin ? () => router.push(`/profile/${profile.name}/schedule`) : null,
    failedJobs,
    onRefresh: () => {
      sessionsList.refresh();
      session.refresh();
    },
  });

  return (
    <SafeAreaView edges={['top', 'left', 'right']} style={{ flex: 1, backgroundColor: colors.bg }}>
      <ChatHeader
        kind="profile"
        accent={accent}
        named
        floating={floating}
        reading={reading}
        onInset={setHeaderInset}
        paused={!!paused}
        mark={{ state: headerMark }}
        shape={profile.shape}
        title={profileLabel(profile.name)}
        meta={headerMeta}
        details={emptyState === 'ready' ? headerDetails : null}
        flag={headerFlag}
        onBack={goBack}
        onMore={(anchor) => {
          setMenuAnchor(anchor ?? null);
          setMenuOpen(true);
        }}
        onPickSession={() => setSessionsOpen(true)}
        failedJobs={failedJobs}
        right={<SoundWave accent={accent} floating={floating && !!headerInset} />}
      />
      <DaemonBanner status={daemonStatus} paired={!!endpoint} onRetry={() => session.refresh()} />
      {paused ? (
        <Banner kind="warning" action={togglePause ? 'Resume' : null} onAction={togglePause}>
          <Text style={{ fontFamily: fonts.sans.semibold ?? fonts.sans.medium, color: colors.ink }}>This profile is paused.</Text>
          {' '}You can read the history.
        </Banner>
      ) : null}
      {blocked ? (
        <NeedsSetup
          name={profile.name}
          accent={accent}
          shape={profile.shape}
          state={emptyState}
          paused={!!paused}
          onSetupProvider={canAdmin ? () => router.push(`/profile/${profile.name}/providers`) : null}
          onPickModel={canAdmin ? () => router.push(`/profile/${profile.name}/settings`) : null}
        />
      ) : (
        <KeyboardPane>
          <ChatList
            key={listKey}
            inset={floating ? headerInset : 0}
            reading={reading}
            onReading={setReading}
            turns={turns}
            pendingTurn={liveTurn}
            hydrating={hydrating}
            profileName={profile.name}
            model={baselineModelFor(sessionData, profile.model)}
            accent={accent}
            shape={profile.shape}
            markState={headerMark}
            intro={intro}
            onContinue={pickSession}
            onActionTarget={setActionTarget}
            colors={colors}
            fonts={fonts}
            fontSizes={fontSizes}
            turnsBase={turnsBase}
            hasMoreRemote={hasMoreRemote}
            onLoadOlder={loadOlder}
            loadError={sessionId && session.settled && session.error && !isMissingSession(session.error) ? session.error : null}
            onRetryLoad={() => session.refresh(sessionId)}
          />
          <PaneColumn>
            <Composer
              placeholder={`Message @${profileLabel(profile.name)}…`}
              accent={accent}
              disabled={paused || daemonDown}
              offline={daemonDown}
              busy={isStreaming || !!follow.turn?.pending}
              onStop={isStreaming ? streamCancel : follow.cancel}
              onSend={onComposerSend}
              dictation={dictation}
              light={composerLightMode({ markState: headerMark, listening: dictation?.state === 'listening', disabled: paused || daemonDown })}
              seedText={composerSeed?.text}
              seedKey={composerSeed?.key}
              initialText={draftText}
              attachments={attachments}
              onPickAttachment={pickAttachment}
              onRemoveAttachment={(i) => setAttachments((p) => p.filter((_, j) => j !== i))}
              modelChip={chipLabel ? { label: chipLabel, model: chipParts.model, effort: chipParts.effort, onPress: () => setModelSheetOpen(true) } : null}
            />
          </PaneColumn>
        </KeyboardPane>
      )}
      <ActionSheet
        open={menuOpen}
        anchor={menuAnchor}
        onClose={() => setMenuOpen(false)}
        title={`@${profileLabel(profile.name)}`}
        subtitle={menuSubtitle}
        actions={menuActions}
      />
      {canAdmin ? (
        <ModelEffortSheets
          open={modelSheetOpen}
          onClose={() => setModelSheetOpen(false)}
          profile={{ ...profile, ...(detail ?? {}) }}
          accent={accent}
          onSave={saveProfileField}
        />
      ) : null}
      <MessageActionsSheet
        target={actionTarget}
        onClose={() => setActionTarget(null)}
        onEdit={paused ? null : onEditTarget}
        onRetry={paused ? null : onRetryTarget}
      />
      <SessionsSheet
        open={sessionsOpen}
        onClose={() => setSessionsOpen(false)}
        profile={profile.name}
        accent={accent}
        activeSessionId={sessionId}
        onPick={pickSession}
        onNew={() => pickSession(null)}
      />
    </SafeAreaView>
  );
}
