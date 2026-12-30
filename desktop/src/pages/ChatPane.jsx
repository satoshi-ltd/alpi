import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import MorphIcon from "../primitives/MorphIcon.jsx";
import useFadeOnChange from "../hooks/useFadeOnChange.js";
import { invoke } from "@tauri-apps/api/core";
import ChatComposer from "../features/ChatComposer.jsx";
import AttachmentChips from "../primitives/AttachmentChips.jsx";
import { useProfileDetail } from "../hooks/useProfileDetail.js";
import { useSidecarTail } from "../hooks/useSidecarTail.js";
import Button from "../primitives/Button.jsx";
import Message from "../primitives/Message.jsx";
import { followKey, useStickyScroll } from "../lib/useStickyScroll.js";
import { useScrollProgress } from "../lib/useScrollProgress.js";
import { useScrollAnchor } from "../lib/useScrollAnchor.js";
import { useDelayedFlag } from "../lib/useDelayedFlag.js";
import RelativeTime from "../primitives/RelativeTime.jsx";
import { turnParts } from "../../../common/reasoningSteps.mjs";
import { fmtDuration } from "../../../common/reasoningLabel.mjs";
import { ProcessBlock } from "../features/ToolSteps.jsx";
import StreamingMarkdown from "../features/StreamingMarkdown.jsx";
import { InlineApproval, InlineClarification } from "../features/InlineRequest.jsx";
import { processTimeline } from "../lib/reasoningTimeline.js";
import { useFreshTurns } from "../lib/useFreshTurns.js";
import { profileLabel } from "../lib/profile-display.js";
import { ChatLoadSkeleton } from "./ChatSkeletons.jsx";
import SearchBar from "../primitives/SearchBar.jsx";
import { useTranscriptSearch } from "../hooks/useTranscriptSearch.js";
import { useContextWindow } from "../hooks/useContextWindow.js";
import { useNotify } from "../primitives/Notification.jsx";
import Markdown from "../primitives/Markdown.jsx";
import { ACCENT_HEXES } from "../../../common/accents.mjs";
import ExportMenu from "../features/ExportMenu.jsx";
import { MARK_SIZES } from "../../../common/agentMarks.mjs";
import { isBorn } from "../../../common/bornProfiles.mjs";
import { CONTINUE_LABEL, introBio, introSession } from "../../../common/threadIntro.mjs";
import { displaySessionTitle, subscribeSessionTitles } from "../lib/session-titles.js";
import { relativeTime } from "../lib/time.js";
import { useNow } from "../hooks/useNow.js";
import Icon from "../primitives/Icon.jsx";
import ProducedImages from "../primitives/ProducedImages.jsx";
import { setImageRoots } from "../lib/imageRoots.js";
import { Banner, JumpToLatest, LoadFailed, MessageBubble, ProfileChatHeader } from "../primitives/index.js";
import { ProfileMessage } from "../primitives/index.js";
import {
  EditIcon,
  Fold,
  IconBtn,
  Kbd,
  RefreshBar,
  RefreshIcon,
  Tip,
} from "../primitives/index.js";
import { clearTtsQueue, currentlyPlayingKey, playTts, stopTts, enqueueTts, VOICE_POOL } from "../lib/tts.js";
import { useTtsKind } from "../hooks/useTtsKind.js";
import { usePendingTurn } from "../hooks/usePendingTurn.js";
import { consumeAutoRead } from "../lib/autoRead.js";
import { useOnline } from "../lib/useOnline.js";
import styles from "./ChatPane.module.css";
import {
  compactProducedTool,
  imageProduced,
  nonImageProduced,
  stripProducedImageMarkdown,
} from "../lib/producedAttachments.js";
import { rewriteCut } from "../lib/rewriteCut.js";
import { dropInflightStub, isEmptyStubTurn, isLastTurnInFlight } from "../lib/transcriptTurns.js";
import { useCopyFeedback } from "../hooks/useCopyFeedback.js";
import { pickEffectiveModel } from "../lib/effectiveModel.js";
import { toastFailed } from "../../../common/toastSpec.mjs";

const STOP_GIVE_UP_MS = 8000;

const NO_MODELS = [];
const LOAD_EARLIER_PX = 1200;

export default function ChatPane({
  view,
  profiles,
  activeProfile,
  connectionId,
  connectionName = null,
  sessionData,
  sessionSync = null,
  pendingTurn: givenTurn = null,
  turnsStore = null,
  markState = null,
  onSend,
  onCancel,
  onConfigureProfile,
  onProfileSaved,
  onTogglePauseProfile,
  onRewriteMessage,
  onRetryMessage,
  rewriteDraft,
  onRewriteDraftApplied,
  pendingAttachment,
  onPendingAttachmentApplied,
  onOpenSkills,
  onOpenMemory,
  onOpenTools,
  onOpenSchedule,
  canManageProfileSurfaces = true,
  onNewSession,
  onChangeSession,
  sessionsOpenTick = 0,
  readAloudTick = 0,
  onRefreshSession,
  onLoadEarlierTurns = null,
  daemonOffline = false,
  searchOpen = false,
  onCloseSearch,
  loadError = null,
  onRetryLoad,
  inlineApprovals = null,
  managesApprovals = true,
  inlineClarifications = null,
  onApprovalResolved,
  onClarificationResolved,
}) {
  const inline = useMemo(() => ({
    approvals: inlineApprovals ?? [],
    clarifications: inlineClarifications ?? [],
    onApprovalResolved,
    onClarificationResolved,
    asker: activeProfile ?? null,
    manages: managesApprovals,
  }), [inlineApprovals, inlineClarifications, onApprovalResolved, onClarificationResolved, activeProfile, managesApprovals]);
  const storedTurn = usePendingTurn(turnsStore, {
    view,
    activeProfileName: activeProfile?.name,
    activeConnectionId: connectionId,
  });
  const pendingTurn = turnsStore ? storedTurn : givenTurn;
  const inProfile = view.kind === "profile";
  const sessionKey = `${view.profile}:${view.sessionId ?? "new"}`;
  const [modelOverride, setModelOverride] = useState(null);
  const [refreshBeat, setRefreshBeat] = useState(0);
  const [stopping, setStopping] = useState(false);
  const readAloudMountedRef = useRef(false);
  const readAloudStateRef = useRef(null);

  useEffect(() => {
    setModelOverride(null);
  }, [connectionId, sessionKey, activeProfile?.model, canManageProfileSurfaces]);

  useEffect(() => {
    setStopping(false);
  }, [pendingTurn?.requestId, pendingTurn?.ended]);

  const [followRequestId, setFollowRequestId] = useState(null);
  const stopTimerRef = useRef(null);
  useEffect(() => {
    setStopping(false);
    return () => clearTimeout(stopTimerRef.current);
  }, [followRequestId]);
  const followedTurn = !pendingTurn && !!followRequestId && !!activeProfile?.name;
  const handleCancel = useCallback(() => {
    setStopping(true);
    if (followedTurn) {
      Promise.resolve(invoke("chat_cancel", { profile: activeProfile.name, requestId: followRequestId, connectionId: connectionId ?? null }))
        .catch(() => setStopping(false));
      clearTimeout(stopTimerRef.current);
      stopTimerRef.current = setTimeout(() => setStopping(false), STOP_GIVE_UP_MS);
      return;
    }
    onCancel?.();
  }, [onCancel, followedTurn, followRequestId, activeProfile?.name, connectionId]);
  const cancellableTurn = followedTurn || (!!pendingTurn && !pendingTurn.settling && !pendingTurn.ended);

  // Lazy heavy fields — voice_id / models / mcps. Scoped per connection so two daemons with the same profile name never share state.
  const { detail: activeDetail, refresh: refreshActiveDetail } = useProfileDetail(connectionId ?? null, activeProfile?.name ?? null);
  const activeModels = activeProfile?.models ?? activeDetail?.models ?? NO_MODELS;
  const composerProfile = useMemo(
    () => (activeProfile ? { ...(activeDetail ?? {}), ...activeProfile } : activeProfile),
    [activeProfile, activeDetail],
  );
  const composerProfileSaved = useCallback((...args) => {
    refreshActiveDetail?.();
    return onProfileSaved?.(...args);
  }, [refreshActiveDetail, onProfileSaved]);

  // Let chat images resolve from the active profile's workspace (project assets), not just ~/.alpi.
  useEffect(() => {
    setImageRoots([activeDetail?.workspace]);
  }, [activeDetail?.workspace]);

  const serverAutoRead = !!activeDetail?.voice_auto_read;
  // members can't set the profile-global flag, so their toggle is a per-device pref keyed by connection+profile.
  const autoReadKey = `alpi:autoread:${connectionId ?? "local"}:${activeProfile?.name ?? ""}`;
  const [memberAutoRead, setMemberAutoRead] = useState(false);
  useEffect(() => {
    try { setMemberAutoRead(localStorage.getItem(autoReadKey) === "1"); } catch { setMemberAutoRead(false); }
  }, [autoReadKey]);
  const autoRead = canManageProfileSurfaces ? serverAutoRead : memberAutoRead;
  const ttsVoiceId = activeProfile?.voice_id ?? activeDetail?.voice_id ?? null;
  readAloudStateRef.current = {
    view,
    turns: sessionData?.turns ?? [],
    turnsOffset: sessionData?.turnsOffset,
    name: activeProfile?.name,
    voice: ttsVoiceId,
  };
  useEffect(() => {
    if (!readAloudMountedRef.current) {
      readAloudMountedRef.current = true;
      return;
    }
    if (readAloudTick <= 0) return;
    const { view, turns, turnsOffset, name, voice } = readAloudStateRef.current;
    if (view.kind !== "profile") return;
    const turnBase = Number.isInteger(turnsOffset) ? turnsOffset : 0;
    if (currentlyPlayingKey()) {
      stopTts();
      return;
    }
    for (let i = turns.length - 1; i >= 0; i--) {
      const text = turns[i]?.assistant;
      if (!text) continue;
      const key = `chat:${name}:${view.sessionId ?? "new"}:${turnBase + i}`;
      playTts({
        key,
        profile: name,
        voice: voice || VOICE_POOL[0],
        text,
      });
      break;
    }
  }, [readAloudTick]);
  const prevPendingRef = useRef(false);
  const lastPreviewRef = useRef("");
  // fire only on the pendingTurn truthy→null edge, never on history load
  useEffect(() => {
    if (pendingTurn?.assistantPreview) lastPreviewRef.current = pendingTurn.assistantPreview;
    const was = prevPendingRef.current;
    const now = !!pendingTurn;
    prevPendingRef.current = now;
    if (!(was && !now)) return;
    const turns = sessionData?.turns ?? [];
    const { speak, nextStreamed } = consumeAutoRead(lastPreviewRef.current, autoRead, turns);
    lastPreviewRef.current = nextStreamed;
    if (speak) {
      const idx = (sessionData?.turnsOffset ?? 0) + turns.length - 1;
      enqueueTts({
        key: `chat:${activeProfile?.name}:${view.sessionId ?? "new"}:${idx}`,
        profile: activeProfile?.name,
        voice: ttsVoiceId || VOICE_POOL[0],
        text: speak,
        accent: activeProfile?.accent,
      });
    }
  }, [pendingTurn, autoRead, sessionData, ttsVoiceId, activeProfile?.name, view.sessionId]);

  const noModel = !!activeProfile && !activeProfile.model;
  // Pre-split: needed full provider lists from summary to decide "is the profile chat-ready?". Post-split: the daemon precomputes `has_any_provider` so we don't drag the heavy detail down the hot poll.
  const hasProviders =
    !!activeProfile &&
    (typeof activeProfile.has_any_provider === "boolean"
      ? activeProfile.has_any_provider
      : (activeProfile.models?.length ?? 0) > 0
        || (activeProfile.provider_ollama?.length ?? 0) > 0);

  const paused = !!activeProfile?.paused;
  const heroState = paused ? "paused" : markState || "idle";
  const syncVisible = useDelayedFlag(!!sessionSync);
  const notify = useNotify();
  const onTogglePause =
    onTogglePauseProfile && activeProfile ? () => onTogglePauseProfile(activeProfile) : null;
  const sessionModelOverride = canManageProfileSurfaces ? modelOverride : null;
  const effectiveModel = pickEffectiveModel(sessionModelOverride, activeProfile?.model);
  const [titlesSeen, setTitlesSeen] = useState(0);
  useEffect(() => subscribeSessionTitles(() => setTitlesSeen((n) => n + 1)), []);
  const latest = activeProfile?.latest_session;
  const latestKey = latest ? [latest.id, latest.kind, latest.first_user, latest.updated_at, latest.mtime, latest.started_at].join("\u0000") : "";
  const profileBio = introBio(activeProfile);
  const continueSession = useMemo(() => {
    const session = introSession(activeProfile);
    if (!session) return null;
    const title = displaySessionTitle({ id: session.id, first_user: session.title }, { connectionId, profile: activeProfile?.name });
    return { ...session, title };
  }, [latestKey, connectionId, activeProfile?.name, titlesSeen]);
  const contextWindow = useContextWindow(activeProfile?.name, effectiveModel, connectionId);
  const bodyRef = useFadeOnChange(`${connectionId}/${activeProfile?.name ?? ""}`);
  const liveCtxTokens = pendingTurn?.ctxTokens ?? null;

  if (noModel) {
    return (
      <>
        {inProfile && activeProfile && (
          <ProfileChatHeader
            profile={activeProfile}
            markState={markState}
            sessionData={sessionData}
            model={effectiveModel}
            contextWindow={contextWindow}
            activeSessionId={view.sessionId}
            connectionId={connectionId}
            onOpenSettings={onConfigureProfile ? () => onConfigureProfile(activeProfile) : null}
            onRefresh={() => {
              setRefreshBeat((b) => b + 1);
              onRefreshSession?.();
            }}
            onOpenSkills={onOpenSkills}
            onOpenMemory={onOpenMemory}
            onOpenTools={onOpenTools}
            onOpenSchedule={onOpenSchedule}
            onNewSession={onNewSession}
            onChangeSession={onChangeSession}
            sessionsOpenTick={sessionsOpenTick}
          />
        )}
        <div className={styles.emptyShell}>
          <div className={styles.emptyContent}>
            <div className={styles.emptyMark}>
              <Fold shape={activeProfile?.shape} color={activeProfile?.accent || "var(--ink-3)"} size={MARK_SIZES.hero} state={heroState} watch wake={isBorn(activeProfile?.name)} />
            </div>
            <div className={styles.titleGroup}>
              <h1 className={styles.emptyHeading}>
                {hasProviders
                  ? `@${profileLabel(activeProfile.name)} needs a model`
                  : `@${profileLabel(activeProfile.name)} needs a provider`}
              </h1>
              <p className={styles.emptyHint}>
                {onConfigureProfile
                  ? hasProviders
                    ? "Pick from one of the providers you've already connected."
                    : "Add an LLM provider (cloud or local Ollama) to start chatting."
                  : "Ask the host admin to finish setting up this profile."}
              </p>
            </div>
            {onConfigureProfile && (
              <Button
                variant="primary"
                size="hero"
                onClick={() => onConfigureProfile(activeProfile)}
              >
                {hasProviders ? "Pick a model" : "Set up provider"}
              </Button>
            )}
            <InlineRequests inline={inline} />
          </div>
        </div>
      </>
    );
  }

  return (
    <>
      {inProfile && activeProfile && (
        <ProfileChatHeader
          profile={activeProfile}
          markState={markState}
          sessionData={sessionData}
          model={effectiveModel}
          contextWindow={contextWindow}
          liveCtxTokens={liveCtxTokens}
          activeSessionId={view.sessionId}
          connectionId={connectionId}
          onOpenSettings={onConfigureProfile ? () => onConfigureProfile(activeProfile) : null}
          onRefresh={() => {
            setRefreshBeat((b) => b + 1);
            onRefreshSession?.();
          }}
          onOpenSkills={onOpenSkills}
          onOpenMemory={onOpenMemory}
          onOpenTools={onOpenTools}
          onOpenSchedule={onOpenSchedule}
          onNewSession={onNewSession}
          onChangeSession={onChangeSession}
          sessionsOpenTick={sessionsOpenTick}
          paused={paused}
          onTogglePause={onTogglePause}
          autoRead={autoRead}
          onToggleAutoRead={activeProfile ? () => {
            if (autoRead) clearTtsQueue();
            if (canManageProfileSurfaces) {
              invoke("voice_set_auto_read", { profile: activeProfile.name, enabled: !autoRead })
                .then(() => refreshActiveDetail())
                .catch((e) => notify(toastFailed("Couldn’t change auto-read", e)));
            } else {
              const next = !memberAutoRead;
              setMemberAutoRead(next);
              try { localStorage.setItem(autoReadKey, next ? "1" : "0"); } catch { /* */ }
            }
          } : null}
        />
      )}
      {paused && (
        <Banner kind="warning" action={onTogglePause ? "Resume" : undefined} onAction={onTogglePause ?? undefined}>
          <strong>This profile is paused.</strong> You can read the history; resume to chat.
        </Banner>
      )}
      <div ref={bodyRef} className={styles.body}>
        <RefreshBar
          key={syncVisible ? "sync" : refreshBeat}
          active={refreshBeat > 0 || syncVisible}
          controlled={syncVisible}
          label={syncVisible ? "syncing conversation" : null}
          color={activeProfile?.accent ?? null}
        />
        <SessionView
          data={sessionData}
          connectionId={connectionId}
          connectionName={connectionName}
          profiles={profiles}
          pendingTurn={pendingTurn}
          accent={activeProfile?.accent ?? null}
          shape={activeProfile?.shape}
          showEmptyHint={inProfile && view.sessionId == null && !pendingTurn}
          heroState={heroState}
          profileName={activeProfile?.name ?? null}
          profileModel={activeProfile?.model ?? null}
          profileBio={profileBio}
          latestSession={continueSession}
          onContinueSession={onChangeSession}
          voiceId={activeProfile?.voice_id ?? activeDetail?.voice_id ?? null}
          onRewriteMessage={paused ? null : onRewriteMessage}
          onRetryMessage={paused ? null : onRetryMessage}
          onRefreshSession={onRefreshSession}
          onLoadEarlierTurns={onLoadEarlierTurns}
          sessionId={view.sessionId ?? null}
          rewriteDraft={rewriteDraft}
          searchOpen={searchOpen}
          onCloseSearch={onCloseSearch}
          loadError={loadError}
          onRetryLoad={onRetryLoad}
          inline={inline}
          onFollowTurn={setFollowRequestId}
        />
      </div>
      <ChatComposer
        profiles={profiles}
        activeProfile={composerProfile}
        connectionId={connectionId}
        availableModels={activeModels}
        onConfigureProfile={onConfigureProfile}
        onProfileSaved={composerProfileSaved}
        onSend={onSend}
        onCancel={cancellableTurn ? handleCancel : null}
        stopping={stopping}
        disabled={daemonOffline || paused}
        daemonOffline={daemonOffline}
        paused={paused}
        modelOverride={sessionModelOverride}
        onModelChange={setModelOverride}
        canManageProfileSurfaces={canManageProfileSurfaces}
        markState={markState}
        rewriteDraft={rewriteDraft}
        onRewriteDraftApplied={onRewriteDraftApplied}
        pendingAttachment={pendingAttachment}
        onPendingAttachmentApplied={onPendingAttachmentApplied}
        minHeight={40}
      />
    </>
  );
}

function SessionView({
  data,
  connectionId,
  connectionName,
  profiles,
  pendingTurn,
  accent,
  shape,
  showEmptyHint,
  heroState,
  profileName,
  profileModel,
  profileBio,
  latestSession,
  onContinueSession,
  voiceId,
  onRewriteMessage,
  onRetryMessage,
  onRefreshSession,
  onLoadEarlierTurns = null,
  sessionId,
  rewriteDraft,
  searchOpen,
  onCloseSearch,
  loadError,
  onRetryLoad,
  inline,
  onFollowTurn,
}) {
  return (
    <>
      <Transcript
        data={data}
        connectionId={connectionId}
        connectionName={connectionName}
        profiles={profiles}
        pendingTurn={pendingTurn}
        accent={accent}
        shape={shape}
        showEmptyHint={showEmptyHint}
        heroState={heroState}
        profileName={profileName}
        profileModel={profileModel}
        profileBio={profileBio}
        latestSession={latestSession}
        onContinueSession={onContinueSession}
        voiceId={voiceId}
        onRewriteMessage={onRewriteMessage}
        onRetryMessage={onRetryMessage}
        onRefreshSession={onRefreshSession}
        onLoadEarlierTurns={onLoadEarlierTurns}
        sessionId={sessionId}
        rewriteDraft={rewriteDraft}
        searchOpen={searchOpen}
        onCloseSearch={onCloseSearch}
        loadError={loadError}
        onRetryLoad={onRetryLoad}
        inline={inline}
        onFollowTurn={onFollowTurn}
      />
    </>
  );
}

function ContinueButton({ session, onOpen }) {
  const age = relativeTime(session.ts, useNow());
  return (
    <Button
      variant="secondary"
      size="sm"
      icon={<Icon name="history" />}
      className={styles.emptyContinue}
      onClick={() => onOpen(session.id)}
      aria-label={[`${CONTINUE_LABEL} “${session.title}”`, age].filter(Boolean).join(", ")}
    >
      <span className={styles.emptyContinueTitle}>{CONTINUE_LABEL} “<bdi>{session.title}</bdi>”</span>
      {age ? <span className={styles.emptyContinueTime}>{age}</span> : null}
    </Button>
  );
}

const Transcript = memo(function Transcript({
  data,
  connectionId,
  connectionName,
  profiles,
  pendingTurn,
  accent,
  shape,
  showEmptyHint,
  heroState,
  profileName,
  profileModel,
  profileBio,
  latestSession,
  onContinueSession,
  voiceId,
  onRewriteMessage,
  onRetryMessage,
  onRefreshSession,
  sessionId,
  rewriteDraft,
  searchOpen,
  onCloseSearch,
  loadError = null,
  onRetryLoad,
  inline = null,
  onFollowTurn = null,
  onLoadEarlierTurns = null,
}) {
  const allTurns = data?.turns ?? [];
  // session model, not current profile default: a model swap must not repaint history as routed
  const baseModel = data?.model || profileModel || null;
  const turnBase = Number.isInteger(data?.turnsOffset) ? data.turnsOffset : 0;
  const cut = rewriteCut({ pendingTurn, rewriteDraft, profileName, sessionId });
  const cutTurns = cut != null ? allTurns.slice(0, Math.max(0, cut - turnBase)) : allTurns;
  const turns = dropInflightStub(cutTurns, pendingTurn);
  const last = turns[turns.length - 1];
  const lastTurnInFlight = isLastTurnInFlight(turns, data?.in_flight) && !last.unfinished;
  const candidate = !pendingTurn && !last?.ended_at && isEmptyStubTurn(last) ? last : null;
  const liveTail = useSidecarTail({
    profile: profileName,
    sessionId,
    connectionId,
    stub: candidate,
    active: lastTurnInFlight && !!candidate,
    onDone: onRefreshSession,
  });
  const stub = lastTurnInFlight || (liveTail?.sawDone && liveTail.error) ? candidate : null;
  const tailTurn = useMemo(() => (stub
    ? {
        requestId: `follow:${sessionId}`,
        user: stub.user,
        at: stub.at,
        attachments: stub.attachments,
        tools: liveTail?.tools ?? [],
        assistantPreview: liveTail?.assistant ?? "",
        interimNote: liveTail?.note ?? "",
        reasoningPreview: liveTail?.reasoning ?? "",
        reasoned_s: liveTail?.reasonedSeconds ?? undefined,
        reasoningDone: liveTail?.reasoningDone ?? false,
        error: liveTail?.error ?? null,
        ended: liveTail?.sawDone ?? false,
      }
    : null), [stub, liveTail, sessionId]);
  const followRequestId = stub && !liveTail?.sawDone ? liveTail?.requestId ?? null : null;
  useEffect(() => {
    onFollowTurn?.(followRequestId);
    return () => onFollowTurn?.(null);
  }, [followRequestId, onFollowTurn]);
  const renderTurns = tailTurn ? turns.slice(0, -1) : turns;
  const streamingTurn = pendingTurn ?? tailTurn;
  const fresh = useFreshTurns(
    `${connectionId ?? "local"}:${profileName}:${sessionId ?? "new"}`,
    renderTurns.map((t, i) => t.at ?? turnBase + i),
    { ready: data != null || showEmptyHint, streamKey: pendingTurn?.requestId ?? null },
  );
  const inlineBlock = <InlineRequests inline={inline} />;

  const followRef = useRef(null);
  followRef.current = followKey(followRef.current, {
    scope: `${connectionId ?? "local"}:${profileName}`, sessionId, pendingTurn, lastTurnInFlight,
  });
  const scrollRef = useStickyScroll([data, pendingTurn, tailTurn, inline], followRef.current.key, followRef.current.transcript);
  const { farFromBottom, scrollToBottom } = useScrollProgress(scrollRef);
  const search = useTranscriptSearch(scrollRef, searchOpen, turnBase);
  const closeSearch = () => {
    search.reset();
    onCloseSearch?.();
  };
  useScrollAnchor(scrollRef, turnBase, `${profileName}:${sessionId ?? "new"}`);
  const hasData = data != null;
  useEffect(() => {
    const el = scrollRef.current;
    if (!el || !onLoadEarlierTurns || turnBase <= 0) return undefined;
    const check = () => {
      if (el.scrollTop < LOAD_EARLIER_PX) onLoadEarlierTurns();
    };
    if (el.scrollHeight <= el.clientHeight + LOAD_EARLIER_PX) onLoadEarlierTurns();
    el.addEventListener("scroll", check, { passive: true });
    return () => el.removeEventListener("scroll", check);
  }, [scrollRef, onLoadEarlierTurns, turnBase, hasData]);

  const [showSkeleton, setShowSkeleton] = useState(false);
  useEffect(() => {
    setShowSkeleton(false);
    const t = setTimeout(() => setShowSkeleton(true), 450);
    return () => clearTimeout(t);
  }, [profileName, sessionId]);

  if (showEmptyHint) {
    return (
      <div className={styles.empty}>
        <Fold shape={shape} color={accent || "var(--accent)"} size={MARK_SIZES.hero} state={heroState} watch wake={isBorn(profileName)} />
        <div className={styles.emptyHeading}>Start a new thread</div>
        {profileBio && <p className={styles.emptyBio} title={profileBio}>{profileBio}</p>}
        {profileModel && (
          <div className={styles.emptyModel}>{profileModel}</div>
        )}
        {latestSession && onContinueSession && <ContinueButton session={latestSession} onOpen={onContinueSession} />}
        {inlineBlock}
      </div>
    );
  }

  if (turns.length === 0 && !data && !pendingTurn) {
    if (loadError) {
      return (
        <div className={styles.loading}>
          <LoadFailed label="this conversation" error={loadError} onRetry={onRetryLoad} />
          {inlineBlock}
        </div>
      );
    }
    if (!showSkeleton) return <div className={styles.loading}>{inlineBlock}</div>;
    return (
      <div className={styles.loading}>
        <ChatLoadSkeleton />
        {inlineBlock}
      </div>
    );
  }

  return (
    <>
      {searchOpen && (
        <SearchBar
          query={search.query}
          setQuery={search.setQuery}
          total={search.total}
          currentIndex={search.currentIndex}
          onNext={search.next}
          onPrev={search.prev}
          onClose={closeSearch}
        />
      )}
      <div className={styles.transcriptWrap}>
        <div ref={scrollRef} className={styles.transcript}>
          <div className={styles.timeline}>
            <HistoryTurns
              turns={renderTurns}
              turnBase={turnBase}
              connectionId={connectionId}
              connectionName={connectionName}
              baseModel={baseModel}
              profiles={profiles}
              accent={accent}
              shape={shape}
              profileName={profileName}
              voiceId={voiceId}
              onRewriteMessage={onRewriteMessage}
              onRetryMessage={onRetryMessage}
              sessionId={sessionId}
              freshKeys={fresh.freshKeys}
              restLast={!streamingTurn}
            />
            {streamingTurn ? (
              <PendingTurn
                key={streamingTurn.requestId}
                turn={streamingTurn}
                memoryScope={{ connectionId, profileName, sessionId, turnIndex: turnBase + renderTurns.length }}
                accent={accent}
                shape={shape}
                profiles={profiles}
                fresh={fresh.streamFresh}
                inline={inlineBlock}
              />
            ) : inlineBlock}
          </div>
        </div>
        <JumpToLatest show={farFromBottom} onClick={scrollToBottom} />
      </div>
    </>
  );
});

const HistoryTurns = memo(function HistoryTurns({
  turns,
  turnBase = 0,
  connectionId,
  connectionName,
  baseModel,
  profiles,
  accent,
  shape,
  profileName,
  voiceId,
  onRewriteMessage,
  onRetryMessage,
  sessionId,
  freshKeys,
  restLast = false,
}) {
  return (
    <>
      {turns.map((t, i) => (
        <Turn
          key={t.at ?? turnBase + i}
          fresh={freshKeys?.get(t.at ?? turnBase + i) === true}
          turn={t}
          connectionId={connectionId}
          connectionName={connectionName}
          baseModel={baseModel}
          profiles={profiles}
          accent={accent}
          shape={shape}
          profileName={profileName}
          voiceId={voiceId}
          sessionId={sessionId}
          turnIndex={turnBase + i}
          onRewriteMessage={onRewriteMessage}
          onRetryMessage={onRetryMessage}
          actionsAtRest={restLast && i === turns.length - 1}
        />
      ))}
    </>
  );
});

export function textHash(text) {
  let h = 5381;
  for (const ch of String(text ?? "")) h = ((h * 33) ^ ch.codePointAt(0)) >>> 0;
  return h.toString(36);
}

export function workLineKeys(connectionId, profileName, sessionId, turnIndex, user) {
  const at = (session) => `${connectionId ?? ""}|${profileName ?? ""}|${session}|${turnIndex ?? ""}|${textHash(user)}`;
  return sessionId ? [at(sessionId), at("new")] : [at("new")];
}

const Turn = memo(function Turn({
  turn,
  connectionId,
  connectionName,
  baseModel,
  profiles,
  accent,
  shape,
  profileName,
  voiceId,
  sessionId,
  turnIndex,
  onRewriteMessage,
  onRetryMessage,
  fresh = false,
  actionsAtRest = false,
}) {
  const notify = useNotify();
  const allTools = turn.tools ?? [];
  const parts = turnParts(turn);
  const process = useMemo(
    () => processTimeline(
      (turn.tools ?? []).map((t) => compactProducedTool(t, turn.output_attachments)),
      turn.reasoning,
      parts.reasonedSeconds,
      turn.reasoning_spans,
      { mergeUnattributed: true },
    ),
    [turn.tools, turn.output_attachments, turn.reasoning, parts.reasonedSeconds, turn.reasoning_spans],
  );
  const peerTool = peerReplyFrom(allTools, turn.assistant, turn.user);
  const lastAskUserAnswer = parts.askUsers[parts.askUsers.length - 1]?.result;
  // Only suppress the assistant message when it is the *exact* echo of the
  // ask_user result. If the model adds genuine commentary after a cancel /
  // timeout / no-handler (e.g. "no problem, defaulting to X"), keep it.
  const hideAssistant = lastAskUserAnswer && turn.assistant?.trim() === lastAskUserAnswer;
  const online = useOnline();
  const ttsKey = `chat:${profileName}:${sessionId ?? "new"}:${turnIndex}`;
  const ttsKind = useTtsKind(ttsKey);
  const isLoading = ttsKind === "loading";
  const isPlaying = ttsKind === "playing";
  const ttsDisabled = !online && !isPlaying;
  const speakTip = !online && !isPlaying
    ? "Offline — TTS unavailable"
    : isPlaying ? "Stop" : "Read aloud";
  const speakName = isLoading ? "Read aloud, preparing audio" : speakTip;
  const onSpeak = () => {
    if (!turn.assistant) return;
    playTts({
      key: ttsKey,
      profile: profileName,
      voice: voiceId || VOICE_POOL[0],
      text: turn.assistant,
    });
  };
  const [copiedKey, copyMessage] = useCopyFeedback(() => notify({ title: "Couldn’t copy", kind: "danger" }));
  return (
    <div className={`${styles.turn} ${fresh ? styles.turnEnter : ""}`} data-enter={fresh ? "" : undefined}>
      {turn.user && (
        <ProfileMessage
          role="user"
          footer={
            <TurnFooter ts={turn.at} side="right" rest={actionsAtRest}>
              {onRewriteMessage && (
                <Tip text="Edit message" side="up">
                  <IconBtn
                    aria-label="Edit message"
                    onClick={() =>
                      onRewriteMessage(profileName, sessionId, turnIndex, turn.user)
                    }
                    className={styles.userActionBtn}
                  >
                    <EditIcon size="sm" />
                  </IconBtn>
                </Tip>
              )}
              <Tip text={copiedKey === "user" ? "Copied" : "Copy"} side="up">
                <IconBtn
                  aria-label={copiedKey === "user" ? "Copied" : "Copy message"}
                  onClick={() => copyMessage("user", turn.user)}
                  className={styles.userActionBtn}
                >
                  <MorphIcon name={copiedKey === "user" ? "check" : "copy"} size="sm" />
                </IconBtn>
              </Tip>
            </TurnFooter>
          }
        >
          {turn.attachments?.length > 0 && (
            <AttachmentChips items={turn.attachments} variant="message" />
          )}
          <Markdown as="div" source={turn.user} className="alpi-md" />
        </ProfileMessage>
      )}
      {(process.length > 0 || parts.askUsers.length > 0) && (
        <div className={styles.steps}>
          {process.length > 0 && <ProcessBlock entries={process} accent={accent} shape={shape} memoryKey={workLineKeys(connectionId, profileName, sessionId, turnIndex, turn.user)} />}
          {parts.askUsers.map((a, i) => (
            <AskUserAnswer key={`a-${a.tool_id ?? i}`} result={a.result} question={a.question} accent={accent} shape={shape} />
          ))}
        </div>
      )}
      {turn.assistant && !hideAssistant && peerTool && (
        <PeerReplyCard
          peerId={peerTool.args?.peer_id || "peer"}
          reply={turn.assistant}
          accent={accentForPeer(peerTool.args?.peer_id, profiles)}
          shape={(profiles || []).find((p) => p.name === peerTool.args?.peer_id)?.shape}
        />
      )}
      {(turn.assistant || turn.output_attachments?.length > 0) && !hideAssistant && !peerTool && (
        <ProfileMessage
          role="assistant"
          footer={
            <TurnFooter ts={turn.ended_at || turn.at} meta={turnMeta(turn, baseModel)} side="left" rest={actionsAtRest}>
              <Tip text={copiedKey === "assistant" ? "Copied" : "Copy response"} side="up">
                <IconBtn
                  aria-label={copiedKey === "assistant" ? "Copied" : "Copy response"}
                  onClick={() => copyMessage("assistant", turn.assistant)}
                  className={styles.agentActionBtn}
                >
                  <MorphIcon name={copiedKey === "assistant" ? "check" : "copy"} size="sm" />
                </IconBtn>
              </Tip>
              {onRetryMessage && turn.user && (
                <Tip text="Retry from here" side="up">
                  <IconBtn
                    aria-label="Retry from here"
                    onClick={() =>
                      onRetryMessage(profileName, sessionId, turnIndex, turn.user)
                    }
                    className={styles.agentActionBtn}
                  >
                    <RefreshIcon size="sm" />
                  </IconBtn>
                </Tip>
              )}
              <Tip text={speakTip} side="up">
                <IconBtn
                  aria-label={speakName}
                  disabled={ttsDisabled}
                  onClick={onSpeak}
                  className={styles.agentActionBtn}
                >
                  <MorphIcon name={isLoading ? "spinner" : isPlaying ? "stop" : "volume"} size="sm" />
                </IconBtn>
              </Tip>
              <ExportMenu
                message={{ profile: profileLabel(profileName), server: connectionName, at: turn.ended_at || turn.at, body: stripProducedImageMarkdown(turn.assistant, turn.output_attachments) }}
                accent={accent}
                className={styles.agentActionBtn}
              />
            </TurnFooter>
          }
        >
          <Markdown
            as="div"
            source={stripProducedImageMarkdown(turn.assistant, turn.output_attachments)}
            className="alpi-md"
            accent={accent}
          />
          {imageProduced(turn.output_attachments).length > 0 && (
            <ProducedImages images={imageProduced(turn.output_attachments)} />
          )}
          {nonImageProduced(turn.output_attachments).length > 0 && (
            <AttachmentChips
              items={nonImageProduced(turn.output_attachments)}
              variant="message"
              profile={profileName}
              connectionId={connectionId}
            />
          )}
        </ProfileMessage>
      )}
      {turn.unfinished && (
        <div className={styles.unfinished}>Interrupted before final reply</div>
      )}
    </div>
  );
});

const ASK_USER_NO_ANSWER_TAGS = [
  ["User cancelled clarification.", "CANCELLED"],
  ["No response received", "EXPIRED"],
  ["This run has no live user", "NO ANSWER"],
  ["No user-facing surface accepted", "NO ANSWER"],
  ["Clarification handler failed", "FAILED"],
];

function askUserNoAnswerTag(result) {
  if (!result) return null;
  for (const [prefix, tag] of ASK_USER_NO_ANSWER_TAGS) {
    if (result.startsWith(prefix)) return tag;
  }
  return null;
}

function AskUserAnswer({ result, question, accent, shape }) {
  const noAnswerTag = askUserNoAnswerTag(result);
  if (noAnswerTag) {
    return (
      <div className={styles.askUserBanner}>
        <div className={styles.askUserBannerQuestion}>{question || result}</div>
        <div className={styles.askUserBannerTag}>
          <span aria-hidden>∅</span>
          <span>{noAnswerTag}</span>
        </div>
      </div>
    );
  }
  return (
    <div className={styles.askUserAnswer}>
      <Fold shape={shape} color={accent || undefined} className={styles.askUserFold} />
      <span className={styles.askUserAnswerLabel}>{result}</span>
    </div>
  );
}

function accentForPeer(peerId, profiles) {
  const known = (profiles || []).find((p) => p.name === peerId);
  if (known?.accent) return known.accent;
  let h = 0;
  const s = peerId || "";
  for (let i = 0; i < s.length; i += 1) h = (h * 31 + s.charCodeAt(i)) | 0;
  return ACCENT_HEXES[Math.abs(h) % ACCENT_HEXES.length];
}

const PEER_USAGE_MARKER = "\n\n---\ntokens:";
const PEER_CLIPPED_MIN = 1000;

function peerRawText(tool) {
  return typeof tool.output === "string" && tool.output ? tool.output : typeof tool.result === "string" ? tool.result : "";
}

function peerReplyText(tool) {
  const raw = peerRawText(tool);
  const cut = raw.lastIndexOf(PEER_USAGE_MARKER);
  if (cut !== -1) return raw.slice(0, cut).trim();
  if (!raw.endsWith("…")) return raw.trim();
  const body = raw.slice(0, -1);
  for (let n = PEER_USAGE_MARKER.length - 1; n > 0; n -= 1) {
    if (body.endsWith(PEER_USAGE_MARKER.slice(0, n))) return `${body.slice(0, -n).trim()}…`;
  }
  return raw.trim();
}

function sentToPeer(tool, user) {
  const id = tool.args?.peer_id;
  const text = typeof user === "string" ? user.trimStart() : "";
  if (!id || !text.startsWith(`@${id}`)) return false;
  return /^[,:;]?\s+\S/.test(text.slice(id.length + 1));
}

function isPeerVerbatim(tool, answer, user) {
  if (sentToPeer(tool, user)) return true;
  const shown = typeof answer === "string" ? answer.trim() : "";
  const reply = peerReplyText(tool);
  if (!shown || !reply) return false;
  if (shown === reply || shown === peerRawText(tool).trim()) return true;
  if (!reply.endsWith("…")) return false;
  const head = reply.slice(0, -1).trimEnd();
  return head.length >= PEER_CLIPPED_MIN && shown.startsWith(head);
}

function peerReplyFrom(tools, answer, user) {
  const list = Array.isArray(tools) ? tools : [];
  for (let i = list.length - 1; i >= 0; i -= 1) {
    const t = list[i];
    if (t.ok === false) continue;
    if (t.ok == null) return null;
    return t.name === "peer" && isPeerVerbatim(t, answer, user) ? t : null;
  }
  return null;
}

function PeerReplyCard({ peerId, reply, accent, shape }) {
  const tint = accent || "var(--accent)";
  const meta = (
    <span className={styles.peerMeta}>
      <Fold shape={shape} color={tint} />
      <span className={styles.peerName}>@{peerId}</span>
    </span>
  );
  return (
    <MessageBubble side="left" tint={tint} meta={meta}>
      <Markdown as="div" source={reply} className="alpi-md" accent={accent} />
    </MessageBubble>
  );
}

function InlineRequests({ inline }) {
  const approval = inline?.approvals?.[0] ?? null;
  const clarification = inline?.clarifications?.[0] ?? null;
  if (!approval && !clarification) return null;
  return (
    <div className={styles.inline}>
      {approval && <InlineApproval request={approval} onResolved={inline.onApprovalResolved} asker={inline.asker} manages={inline.manages} />}
      {clarification && <InlineClarification request={clarification} onResolved={inline.onClarificationResolved} />}
    </div>
  );
}

function TurnFooter({ ts, meta = null, side = "left", rest = false, children }) {
  const time = (
    <span className={`tnum ${styles.footTime}`}>
      <RelativeTime ts={ts} />
    </span>
  );
  const timeNode = meta ? <Tip text={meta} side={side === "right" ? "up-r" : "up-l"}>{time}</Tip> : time;
  return (
    <div className={styles.foot} data-side={side}>
      {side === "right" ? null : timeNode}
      <span className={`${styles.footActions} ${rest ? styles.footActionsRest : ""}`.trim()}>{children}</span>
      {side === "right" ? timeNode : null}
    </div>
  );
}

function turnMeta(turn, baseModel) {
  const usage = [
    turn.tokens != null ? `${(turn.tokens / 1000).toFixed(1)}K tokens` : null,
    turn.cost != null ? `$${turn.cost.toFixed(4)}` : null,
  ].filter(Boolean).join(" · ");
  const model = turn.model || baseModel || null;
  const routed = turn.model && baseModel && turn.model !== baseModel ? turn.model : null;
  const took = turn.ended_at && turn.at && turn.ended_at > turn.at ? fmtDuration(turn.ended_at - turn.at) : "";
  if (!usage && !model && !took) return null;
  return (
    <span className={styles.meta}>
      {usage && <span>{usage}</span>}
      {(model || took) && (
        <span className={styles.metaModel}>
          {model && <span title={routed ? `Ran on ${routed}` : undefined}>{model.split("/").pop()}</span>}
          {model && took && " · "}
          {took}
        </span>
      )}
    </span>
  );
}

function AnswerWarning({ error, answer }) {
  const notify = useNotify();
  const [copied, copy] = useCopyFeedback(() => notify({ title: "Couldn’t copy", kind: "danger" }));
  return (
    <div className={`banner is-danger ${styles.answerWarning}`}>
      <div role="alert" className={styles.warningText}>
        <Icon name="triangle-alert" size="sm" color="var(--c-danger-text)" />
        <span>{error}</span>
      </div>
      <Button
        variant="ghost"
        size="sm"
        icon={<MorphIcon name={copied ? "check" : "copy"} size="sm" />}
        aria-label={copied ? "Copied" : undefined}
        onClick={() => copy("answer", answer)}
      >
        Copy answer
      </Button>
    </div>
  );
}

function PendingTurn({ turn, accent, shape, profiles, fresh = false, inline = null, memoryScope = {} }) {
  const allTools = turn.tools ?? [];
  const parts = turnParts({
    tools: allTools,
    reasoning: turn.reasoningPreview,
    reasoned_s: turn.reasoned_s,
  });
  const answered = !!turn.assistantPreview;
  const note = turn.interimNote ?? "";
  const runningTool = allTools.some((t) => t.ok == null);
  const closed = !!turn.error || !!turn.ended || !!turn.settling || !!turn.interrupted;
  const thinking = !answered && !runningTool && !closed && (!turn.reasoningDone || !!note);
  const process = processTimeline(
    allTools.map((t) => compactProducedTool(t, turn.output_attachments)),
    turn.reasoningPreview,
    parts.reasonedSeconds,
  );
  const peerTool = peerReplyFrom(allTools, turn.assistantPreview, turn.user);
  return (
    <div className={`${styles.turn} ${fresh ? styles.turnEnter : ""}`} data-enter={fresh ? "" : undefined}>
      {turn.user && (
        <ProfileMessage role="user">
          {turn.attachments?.length > 0 && (
            <AttachmentChips items={turn.attachments} variant="message" />
          )}
          <Markdown as="div" source={turn.user} className="alpi-md" />
        </ProfileMessage>
      )}
      {(process.length > 0 || parts.askUsers.length > 0 || thinking) && (
        <div className={styles.steps}>
          {(process.length > 0 || thinking) && (
            <ProcessBlock entries={process} accent={accent} shape={shape} thinking={thinking} answered={answered} running={!closed && !turn.interrupted} writing={answered} note={runningTool ? "" : note} memoryKey={workLineKeys(memoryScope.connectionId, memoryScope.profileName, memoryScope.sessionId, memoryScope.turnIndex, turn.user)} />
          )}
          {parts.askUsers.map((a, i) => (
            <AskUserAnswer key={`a-${a.tool_id ?? i}`} result={a.result} question={a.question} accent={accent} shape={shape} />
          ))}
        </div>
      )}
      {turn.assistantPreview && peerTool && (
        <PeerReplyCard
          peerId={peerTool.args?.peer_id || "peer"}
          reply={turn.assistantPreview}
          accent={accentForPeer(peerTool.args?.peer_id, profiles)}
          shape={(profiles || []).find((p) => p.name === peerTool.args?.peer_id)?.shape}
        />
      )}
      {turn.assistantPreview && !peerTool && (
        <ProfileMessage role="assistant">
          <StreamingMarkdown source={turn.assistantPreview} />
        </ProfileMessage>
      )}
      {turn.error && (
        (turn.ended || turn.settling) && turn.assistantPreview?.trim()
          ? <AnswerWarning error={turn.error} answer={turn.assistantPreview} />
          : <div className={styles.toolError}>{turn.error}</div>
      )}
      {inline}
    </div>
  );
}
