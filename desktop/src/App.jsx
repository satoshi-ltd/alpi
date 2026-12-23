import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { RATE_LIMITED, RATE_LIMITED_MESSAGE, connectionEnded } from "./lib/connection-status.js";
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { safeUnlisten } from "./lib/tauri-listen.js";
import Sidebar from "./features/Sidebar.jsx";
import ChatPane from "./pages/ChatPane.jsx";
import WorkgroupView from "./pages/WorkgroupView.jsx";
import WorkgroupsView from "./pages/WorkgroupsView.jsx";
import Settings from "./pages/Settings.jsx";
import { Banner, Button, EmptyState } from "./primitives/index.js";
import { EMPTY } from "../../common/emptyCopy.mjs";
import { useNotify, useToastSubjects } from "./primitives/Notification.jsx";
import { useScheduleToast } from "./hooks/useScheduleToast.js";
import CommandPalette from "./features/CommandPalette.jsx";
import ActivityPanel from "./features/ActivityPanel.jsx";
import ShortcutsSheet from "./features/ShortcutsSheet.jsx";
import ApprovalModal from "./features/ApprovalModal.jsx";
import ClarificationModal from "./features/ClarificationModal.jsx";
import { modalRequests, splitInline } from "./lib/inlineRequests.js";
import CreateProfileModal from "./features/CreateProfileModal.jsx";
import CreateWorkgroupModal from "./features/CreateWorkgroupModal.jsx";
import NotificationsModal from "./features/NotificationsModal.jsx";
import ProfilePanels from "./features/ProfilePanels.jsx";
import { useCommands } from "./hooks/useCommands.js";
import useExit from "./hooks/useExit.js";
import { orderedJumpTargets } from "./lib/profile-order.js";
import LoadFailed from "./primitives/LoadFailed.jsx";
import { LANDING_VIEW, firstRosterProfile, newSessionProfile, profileLandingView, swapPreviousView, viewLeavingSettings } from "./lib/landing.js";
import { profileLabel } from "./lib/profile-display.js";
import { installUpdater } from "./lib/updater.js";
import { cycleTheme } from "./lib/theme.js";
import { findLatestTask } from "./lib/workgroup-tasks.js";
import { saveCachedMessages } from "./lib/workgroup-cache.js";
import { fetchWorkgroupTranscript, invalidateTranscriptCache } from "./lib/workgroup-fetch.js";
import { invalidateSessionCache } from "./lib/session-cache.js";
import { createSessionOpener } from "./lib/session-open.js";
import { watchAcceptance } from "./lib/chat-acceptance.js";
import { connectionCanManage } from "./lib/connection-access.js";
import { describeConnectionError } from "./lib/connection-status.js";
import { createSessionRefresher } from "./lib/session-refresh.js";
import { invalidateConnectionCaches } from "./lib/swr-cache.js";
import { invalidateSessionsButtonCache } from "./primitives/SessionsButton.jsx";
import {
  classifyDaemonPayload,
  fromDaemonFrame,
  replayNeeds,
  isActiveWorkgroupView,
} from "./lib/daemon-frame.js";
import { subscribeDaemonEvent } from "./lib/daemon-bus.js";
import { useForegroundTurn, usePendingProfiles } from "./hooks/usePendingTurn.js";
import { enqueueRequest as enqueueApprovalRequest } from "./lib/approval-queue.js";
import { enqueueRequest as enqueueClarificationRequest } from "./lib/clarification-queue.js";
import { invalidateProfileDetailCache } from "./hooks/useProfileDetail.js";
import { useCoalescedCallback } from "./hooks/useCoalescedCallback.js";
import { usePendingQueue } from "./hooks/usePendingQueue.js";
import { rosterStates, useActivity } from "./hooks/useActivity.js";
import { useChatStream } from "./hooks/useChatStream.js";
import { useHostConnections } from "./hooks/useHostConnections.js";
import { useAllOutputs } from "./hooks/useOutputs.js";
import { useNavListener } from "./hooks/useNavListener.js";
import { usePinned } from "./hooks/usePinned.js";
import { useActiveRole } from "./hooks/useActiveRole.js";
import { useCloseAdminSurfacesOnDemotion } from "./hooks/useCloseAdminSurfacesOnDemotion.js";
import { useWorkgroupTasks } from "./hooks/useWorkgroupTasks.js";
import { isTtsActive, subscribeTts } from "./lib/tts.js";
import { useWindowChrome } from "./hooks/useWindowChrome.js";
import {
  useActiveViewPing,
  useNotificationDeeplink,
} from "./hooks/useNotificationDeeplink.js";
import { useLocalDaemon } from "./hooks/useLocalDaemon.js";
import { useTrayAnnouncer } from "./hooks/useTrayAnnouncer.js";
import { useOtherActivity } from "./hooks/useOtherActivity.js";
import Welcome, { WelcomeFrame, FirstRunHint, localEverOnlineSeen, markLocalEverOnline, firstRunHintSeen, markFirstRunHintSeen } from "./features/Welcome.jsx";
import { useDelayedFlag } from "./lib/useDelayedFlag.js";
import { hasDirtySettings } from "./lib/settingsDirty.js";
import { useSessionMark } from "./lib/sessionMark.js";
import styles from "./App.module.css";
import { toastFailed } from "../../common/toastSpec.mjs";

function isChatSessionSummary(session) {
  return session?.kind === "chat";
}

export function isChatSessionData(data) {
  // kind comes from the daemon envelope and classifies the TRUE first turn — turns[0] of a tail slice does not, so offset slices without kind are unclassifiable and must pass.
  if (typeof data?.kind === "string") return data.kind === "chat" || data.kind === "empty";
  if (Number.isInteger(data?.turnsOffset) && data.turnsOffset > 0) return true;
  const first = String(data?.turns?.[0]?.user ?? "").trimStart();
  if (!first) return true;
  if (first.startsWith("[workgroup-poller]") || first.startsWith("[workgroup ")) {
    return false;
  }
  if (first.startsWith("[SCHEDULED:") || first.startsWith("[CRON")) {
    return false;
  }
  if (first.startsWith("[INBOUND ")) return false;
  if (first.startsWith("[")) return false;
  return true;
}

export function profileManagementAllowed(role) {
  return role !== "member";
}

export function canRefreshProfileThread(view, sessionData) {
  if (view?.kind === "workgroup") return true;
  if (view?.kind !== "profile") return false;
  return view.sessionId != null || (sessionData?.turns?.length ?? 0) > 0;
}

export function connectionFailureMessage(connection) {
  if (connectionEnded(connection)) {
    return `${connection?.name ?? "Remote"} — connection ended. Ask an admin to give it a new end in Settings → Connections.`;
  }
  if (connection?.status === "disabled") {
    return `${connection?.name ?? "Remote"} — connection disabled by host. Ask an admin to enable it in Settings → Connections.`;
  }
  if (connection?.status === "auth-failed") {
    return `${connection?.name ?? "Remote"} — token rejected. Re-pair device from Settings.`;
  }
  if (connection?.status === RATE_LIMITED) {
    return `${connection?.name ?? "Remote"} — ${RATE_LIMITED_MESSAGE}`;
  }
  return null;
}

export function settingsTargetAfterExit(target, previous) {
  if (target?.kind !== "connections") return target;
  if (previous?.kind === "profile" || previous?.kind === "workgroup") return previous;
  return { kind: "profile", id: null };
}

export function profileSurfaceKey(surface, connectionId, profile) {
  // Sibling modals share connection+profile: without the surface prefix React collapses all but one.
  return `${surface}:${connectionId ?? ""}:${profile ?? ""}`;
}

export function turnBlocksSend(turn) {
  return !!turn && !turn.error && !turn.settling;
}

export function settingsTargetForChatView(view, selectedProfile = null) {
  if (view?.kind === "profile") return { kind: "profile", id: view.profile };
  if (view?.kind === "workgroup") return { kind: "workgroup", id: view.id };
  return { kind: "profile", id: selectedProfile };
}

const SETTINGS_DIRTY = "Save or discard your settings changes first";
const WORKGROUP_GONE = "That workgroup is no longer on this daemon.";

const cycleThemeOnce = () => cycleTheme();

export default function App() {
  const notify = useNotify();
  const [view, setRawView] = useState(LANDING_VIEW);
  const [settingsTarget, setRawSettingsTarget] = useState({
    kind: "profile",
    id: null,
  });
  const inSettingsRef = useRef(false);
  inSettingsRef.current = view.kind === "settings";
  const warnedAtRef = useRef(0);
  const warnSettingsDirty = useCallback(() => {
    const now = Date.now();
    if (now - warnedAtRef.current < 300) return;
    warnedAtRef.current = now;
    window.notify?.(SETTINGS_DIRTY);
  }, []);
  const settingsLocked = () => inSettingsRef.current && hasDirtySettings();
  const setView = useCallback((next) => {
    setRawView((current) => {
      const target = typeof next === "function" ? next(current) : next;
      if (current.kind === "settings" && target?.kind !== "settings" && hasDirtySettings()) {
        queueMicrotask(warnSettingsDirty);
        return current;
      }
      return target;
    });
  }, [warnSettingsDirty]);
  const setSettingsTarget = useCallback((next) => {
    setRawSettingsTarget((current) => {
      const target = typeof next === "function" ? next(current) : next;
      const same = target?.kind === current?.kind && target?.id === current?.id;
      if (!same && settingsLocked()) {
        queueMicrotask(warnSettingsDirty);
        return current;
      }
      return target;
    });
  }, [warnSettingsDirty]);
  const settingsBeforeConnectionsRef = useRef(null);
  const openConnections = useCallback(() => {
    if (settingsTarget?.kind !== "connections") {
      settingsBeforeConnectionsRef.current = settingsTarget;
    }
    setSettingsTarget({ kind: "connections" });
  }, [settingsTarget]);
  const closeConnections = useCallback(() => {
    setSettingsTarget(
      settingsBeforeConnectionsRef.current || { kind: "profile", id: null },
    );
  }, []);
  const [sessionData, setSessionData] = useState(null);
  const [sessionSync, setSessionSync] = useState(null);
  const sessionDataRef = useRef(null);
  useEffect(() => {
    sessionDataRef.current = sessionData;
  }, [sessionData]);
  const [rewriteDraft, setRewriteDraft] = useState(null);
  const [pendingAttachment, setPendingAttachment] = useState(null);
  const [activeTask, setActiveTask] = useState(null);

  const viewRef = useRef(view);
  const prevViewRef = useRef(view);
  const prevViewsRef = useRef({});
  useEffect(() => {
    if (view.kind !== "settings") prevViewRef.current = view;
    viewRef.current = view;
  }, [view]);
  const [notificationsOpen, setNotificationsOpen] = useState(false);
  const [notificationsTarget, setNotificationsTarget] = useState(null);
  const openNotificationsForDeeplink = useCallback((target) => {
    setNotificationsTarget(target || null);
    setNotificationsOpen(true);
  }, []);
  const onOpenNotifications = useCallback(() => {
    setNotificationsTarget(null);
    setNotificationsOpen((v) => !v);
  }, []);
  const onCloseNotifications = useCallback(() => {
    setNotificationsOpen(false);
    setNotificationsTarget(null);
  }, []);
  useActiveViewPing(view);

  useEffect(() => {
    const onTtsError = (ev) => {
      const err = ev.detail?.error || "audio failed";
      notify(toastFailed("Couldn’t play the audio", err));
    };
    window.addEventListener("alpi-tts-error", onTtsError);
    return () => window.removeEventListener("alpi-tts-error", onTtsError);
  }, [notify]);

  const settingsTargetRef = useRef(settingsTarget);
  useEffect(() => {
    settingsTargetRef.current = settingsTarget;
  }, [settingsTarget]);
  useEffect(() => {
    if (view.kind === "settings" || settingsTarget?.kind !== "connections") return;
    const next = settingsTargetAfterExit(settingsTarget, settingsBeforeConnectionsRef.current);
    settingsTargetRef.current = next;
    setSettingsTarget(next);
  }, [view.kind, settingsTarget]);
  const workgroupsRef = useRef([]);

  const reloadRef = useRef(null);
  const foregroundTurnRef = useRef(null);
  const sessionLoadRef = useRef(null);
  const activeConnectionIdRef = useRef(null);
  const newSessionProfileRef = useRef(() => null);

  const jumpTargetsRef = useRef([]);
  const panelGuardRef = useRef(null);
  const onJumpToProfile = useCallback((index) => {
    const item = jumpTargetsRef.current[index];
    if (!item) return;
    if (panelGuardRef.current && !panelGuardRef.current()) return;
    if (viewRef.current?.kind === "settings") {
      if (item.kind === "profile") {
        setSettingsTarget({ kind: "profile", id: item.target.name });
      } else if (item.kind === "workgroup") {
        setSettingsTarget({ kind: "workgroup", id: item.target.id });
      }
      return;
    }
    if (item.kind === "profile") {
      setRewriteDraft(null);
      setView({
        kind: "profile",
        profile: item.target.name,
        sessionId:
          item.target.latest_session && item.target.latest_session.kind === "chat"
            ? item.target.latest_session.id
            : null,
      });
    } else if (item.kind === "workgroup") {
      setView({
        kind: "workgroup",
        profile: item.target.profile,
        id: item.target.id,
      });
    }
  }, []);
  const activeRole = useActiveRole();
  // Pre-probe (``null``) defaults to allow — local Unix socket users have no token but are admin-equiv, and the role probe lands within a couple seconds for remote.
  const canAdminEarly = activeRole === "admin" || activeRole == null;
  const canManageProfileSurfaces = profileManagementAllowed(activeRole);
  const notificationsPresence = useExit(notificationsOpen && canManageProfileSurfaces);
  const [createProfileOpen, setCreateProfileOpen] = useState(false);
  const onNewProfile = useCallback(() => {
    setCreateProfileOpen(true);
  }, []);
  const [createWorkgroupOpen, setCreateWorkgroupOpen] = useState(false);
  const onNewWorkgroup = useCallback(() => {
    setCreateWorkgroupOpen(true);
  }, []);
  const adminOnNewProfile = canAdminEarly ? onNewProfile : null;
  const adminOnNewWorkgroup = canAdminEarly ? onNewWorkgroup : null;
  const [searchOpen, setSearchOpen] = useState(false);
  const searchOpenRef = useRef(false);
  useEffect(() => {
    searchOpenRef.current = searchOpen;
  }, [searchOpen]);
  const [sidebarSearchOpen, setSidebarSearchOpen] = useState(false);
  const sidebarSearchAvailableRef = useRef(false);
  const onToggleSidebarSearch = useCallback(
    () => setSidebarSearchOpen((v) => !v),
    [],
  );
  const onCloseSidebarSearch = useCallback(() => setSidebarSearchOpen(false), []);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const paletteOpenRef = useRef(false);
  useEffect(() => {
    paletteOpenRef.current = paletteOpen;
  }, [paletteOpen]);
  const onTogglePalette = useCallback(() => {
    setPaletteOpen((v) => !v);
  }, []);
  const onClosePalette = useCallback(() => setPaletteOpen(false), []);
  const [activityOpen, setActivityOpen] = useState(false);
  const onToggleActivity = useCallback(() => setActivityOpen((v) => !v), []);
  const onCloseActivity = useCallback(() => setActivityOpen(false), []);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const onToggleShortcuts = useCallback(() => {
    setPaletteOpen(false);
    setShortcutsOpen((v) => !v);
  }, []);
  const onCloseShortcuts = useCallback(() => setShortcutsOpen(false), []);

  const [browse, setBrowse] = useState(null);
  const [sessionsDropdownOpenTick, setSessionsDropdownOpenTick] = useState(0);
  const [taskHistoryOpenTick, setTaskHistoryOpenTick] = useState(0);
  const [readAloudTick, setReadAloudTick] = useState(0);
  const [readAloudActive, setReadAloudActive] = useState(() => isTtsActive());
  const [workgroupRefreshTick, setWorkgroupRefreshTick] = useState(0);
  const [workgroupPauseTick, setWorkgroupPauseTick] = useState(0);
  const [scheduleJob, setScheduleJob] = useState(null);
  const onCloseBrowse = useCallback(() => { setBrowse(null); setScheduleJob(null); }, []);
  const panelsMayLeave = useCallback(() => !panelGuardRef.current || panelGuardRef.current(), []);
  const onBrowsePanel = useCallback((id) => { if (panelsMayLeave()) { setScheduleJob(null); setBrowse(id); } }, [panelsMayLeave]);
  const onBrowseTools = useCallback(() => { if (panelsMayLeave()) setBrowse("tools"); }, [panelsMayLeave]);
  const onBrowseSkills = useCallback(() => { if (panelsMayLeave()) setBrowse("skills"); }, [panelsMayLeave]);
  const onBrowseMemory = useCallback(() => { if (panelsMayLeave()) setBrowse("memory"); }, [panelsMayLeave]);
  const onBrowseSchedule = useCallback(() => {
    if (!panelsMayLeave()) return;
    setScheduleJob(null);
    setBrowse("schedule");
  }, [panelsMayLeave]);
  const resetAdminSurfaces = useCallback(() => {
    setBrowse(null);
    setScheduleJob(null);
    setNotificationsOpen(false);
  }, []);
  useCloseAdminSurfacesOnDemotion(canManageProfileSurfaces, resetAdminSurfaces);
  useEffect(() => subscribeTts(() => setReadAloudActive(isTtsActive())), []);
  const onToggleReadAloud = useCallback(() => {
    setReadAloudTick((n) => n + 1);
  }, []);
  const onToggleSearch = useCallback(() => {
    if (searchOpenRef.current) {
      setSearchOpen(false);
      return;
    }
    const v = viewRef.current;
    if (v?.kind === "profile" || v?.kind === "workgroup") {
      setSearchOpen(true);
    }
  }, []);
  const onCloseSearch = useCallback(() => setSearchOpen(false), []);
  useEffect(() => {
    setSearchOpen(false);
  }, [view.kind, view.profile, view.sessionId, view.id]);
  // Member devices have no Settings surface — snap back to the landing if state ever points there (deeplink, nav event, ⌘, race).
  useEffect(() => {
    if (!canAdminEarly && view.kind === "settings") {
      setRawView(LANDING_VIEW);
    }
  }, [canAdminEarly, view.kind]);
  const leavingSettingsView = (target = settingsTargetRef.current) =>
    viewLeavingSettings({
      target,
      previous: prevViewRef.current,
      profiles: profilesRef.current,
      workgroups: workgroupsRef.current,
    });
  const openSettingsFromView = useCallback(() => {
    const v = viewRef.current;
    if (v?.kind === "settings") return;
    const next = settingsTargetForChatView(v, newSessionProfileRef.current());
    settingsTargetRef.current = next;
    setSettingsTarget(next);
    setView({ kind: "settings" });
  }, []);
  const onOpenSettings = useCallback(() => {
    if (viewRef.current?.kind === "settings") {
      setView(leavingSettingsView());
      return;
    }
    openSettingsFromView();
  }, [openSettingsFromView]);
  const adminOnOpenSettings = canAdminEarly ? onOpenSettings : null;
  const openSettingsFor = useCallback((target) => {
    setSettingsTarget(target);
    setView({ kind: "settings" });
  }, []);
  const adminOpenSettingsFor = canAdminEarly ? openSettingsFor : null;
  const toggleSettingsRef = useRef(null);
  toggleSettingsRef.current = onOpenSettings;
  const openSettingsRef = useRef(null);
  openSettingsRef.current = openSettingsFromView;
  useNavListener(setView, toggleSettingsRef, openSettingsRef);

  const connectionOnlineRef = useRef(true);
  const { turnsStore, pendingTurnsRef, startTurn, removeTurn, clearTurnsForConnection, detachNewChatTurns } = useChatStream({
    setSessionData,
    setView,
    setRewriteDraft,
    reloadRef,
    notify,
    connectionOnlineRef,
    activeConnectionIdRef,
    sessionDataRef,
  });

  const {
    hostConnections,
    hostConnectionsRef,
    profiles,
    setProfiles,
    workgroups,
    dropWorkgroup,
    connectionSyncing,
    rosterStale,
    connectionSwitching,
    rosterAnswered,
    rosterSettled,
    rosterGeneration,
    onLocalDaemonStarted,
    touchWorkgroup,
    reload,
    onSetHostConnection,
    onAddHostConnection,
    onForgetHostConnection,
    onRenameHostConnection,
    onRefreshHostConnectionStatus,
  } = useHostConnections({
    setSessionData,
    clearTurnsForConnection,
    setRewriteDraft,
    setActiveTask,
    setView,
    notify,
  });
  const switchConnection = useCallback((id) => {
    if (settingsLocked()) {
      warnSettingsDirty();
      return;
    }
    onSetHostConnection(id);
  }, [onSetHostConnection, warnSettingsDirty]);
  const addConnection = useCallback(async (payload) => {
    if (settingsLocked()) {
      warnSettingsDirty();
      throw Object.assign(new Error(SETTINGS_DIRTY), { held: true });
    }
    return onAddHostConnection(payload);
  }, [onAddHostConnection, warnSettingsDirty]);
  const forgetConnection = useCallback(async (id) => {
    if (id === hostConnectionsRef.current?.active_id && settingsLocked()) {
      warnSettingsDirty();
      return;
    }
    return onForgetHostConnection(id);
  }, [onForgetHostConnection, warnSettingsDirty, hostConnectionsRef]);

  useEffect(() => {
    activeConnectionIdRef.current = hostConnections.active_id;
  }, [hostConnections.active_id]);

  const startNewThread = useCallback((name) => {
    if (!name) return;
    if (viewRef.current?.kind === "settings" && hasDirtySettings()) {
      window.notify?.(SETTINGS_DIRTY);
      return;
    }
    detachNewChatTurns(hostConnectionsRef.current?.active_id ?? null, name);
    setRewriteDraft(null);
    setView({ kind: "profile", profile: name, sessionId: null });
  }, [detachNewChatTurns, hostConnectionsRef]);
  const onNewSessionWith = useCallback((profile) => startNewThread(profile?.name), [startNewThread]);
  const onNewSession = useCallback(() => startNewThread(newSessionProfileRef.current()), [startNewThread]);

  const approval = usePendingQueue({
    command: "approval_pending",
    connectionId: hostConnections.active_id,
    enqueue: enqueueApprovalRequest,
  });
  const clarification = usePendingQueue({
    command: "clarification_pending",
    connectionId: hostConnections.active_id,
    enqueue: enqueueClarificationRequest,
  });

  const focusPendingRequest = useCallback((request) => {
    const queue = request.kind === "clarification" ? clarification : approval;
    queue.review(request.id);
  }, [approval, clarification]);
  const openScheduleFor = useCallback((profile) => {
    if (!panelsMayLeave()) return;
    if (settingsLocked()) {
      warnSettingsDirty();
      return;
    }
    if (viewRef.current?.kind !== "profile" || viewRef.current.profile !== profile) {
      setView({ kind: "profile", profile, sessionId: null });
    }
    setScheduleJob(null);
    setBrowse("schedule");
  }, [panelsMayLeave]);

  const canOpenScheduleOn = useCallback(
    (connectionId) => connectionCanManage(hostConnectionsRef.current?.connections, connectionId),
    [],
  );

  useNotificationDeeplink({
    setView,
    setSettingsTarget,
    openNotifications: openNotificationsForDeeplink,
    onSwitchConnection: switchConnection,
    activeConnectionId: hostConnections.active_id,
    focusRequest: focusPendingRequest,
    openSchedule: openScheduleFor,
    canOpenSchedule: canOpenScheduleOn,
  });

  useEffect(() => {
    reloadRef.current = reload;
  }, [reload]);

  const onWorkgroupGone = useCallback((connectionId, profile, wgId) => {
    dropWorkgroup(connectionId, profile, wgId);
    const current = viewRef.current;
    if (
      hostConnectionsRef.current?.active_id === connectionId
      && current?.kind === "workgroup"
      && current.profile === profile
      && current.id === wgId
    ) {
      setView({ kind: "workgroups" });
      notify(WORKGROUP_GONE);
    }
  }, [dropWorkgroup, hostConnectionsRef, notify]);

  const { rows: unreadOutputs } = useAllOutputs({
    connections: hostConnections.connections,
    status: "unread",
    activeId: hostConnections.active_id,
  });
  const notificationsUnread = unreadOutputs.length;

  // The tray listener registers once; a ref feeds it the live permission so a member-connection click can't arm the modal (which would then pop open on the next switch to admin).
  const notificationsAllowedRef = useRef(canManageProfileSurfaces);
  notificationsAllowedRef.current = canManageProfileSurfaces;
  useEffect(() => {
    let cancelled = false;
    let unlisten = null;
    listen("tray:notifications-clicked", () => {
      if (!notificationsAllowedRef.current) return;
      setNotificationsTarget(null);
      setNotificationsOpen(true);
    })
      .then((fn) => {
        if (cancelled) safeUnlisten(fn);
        else unlisten = fn;
      })
      .catch(() => {});
    return () => {
      cancelled = true;
      safeUnlisten(unlisten);
    };
  }, []);

  const { pinned, onTogglePin } = usePinned(hostConnections.active_id);

  // On connection switch drop cache for BOTH prev and new active: events from the new daemon weren't received while we were elsewhere, so anything still cached for it is potentially stale.
  const prevConnectionIdRef = useRef(hostConnections.active_id);
  useEffect(() => {
    const prev = prevConnectionIdRef.current;
    if (prev !== hostConnections.active_id) {
      if (prev) {
        invalidateTranscriptCache(prev);
        invalidateProfileDetailCache(prev);
        invalidateSessionCache(prev);
      }
      invalidateTranscriptCache(hostConnections.active_id);
      invalidateProfileDetailCache(hostConnections.active_id);
      invalidateSessionCache(hostConnections.active_id);
      invalidateConnectionCaches(prev);
      invalidateConnectionCaches(hostConnections.active_id);
      invalidateSessionsButtonCache();
    }
    if (prev !== hostConnections.active_id) {
      const swapped = swapPreviousView(prevViewsRef.current, prev, hostConnections.active_id, prevViewRef.current);
      prevViewsRef.current = swapped.saved;
      prevViewRef.current = swapped.previous;
    }
    prevConnectionIdRef.current = hostConnections.active_id;
  }, [hostConnections.active_id]);

  const profilesRef = useRef(profiles);
  useEffect(() => {
    profilesRef.current = profiles;
  }, [profiles]);
  const onDeleteProfile = useCallback(async (name) => {
    const snapshot = profilesRef.current;
    setProfiles((prev) => prev.filter((p) => p.name !== name));
    const v = viewRef.current;
    const t = settingsTargetRef.current;
    const viewingDeleted =
      (v?.kind === "profile" && v.profile === name) ||
      (v?.kind === "settings" && t?.kind === "profile" && t.id === name);
    if (viewingDeleted) setRawView(LANDING_VIEW);
    try {
      await invoke("profile_delete", { name, connectionId: hostConnectionsRef.current?.active_id ?? null });
      window.notify?.({ title: `${profileLabel(name)} deleted`, kind: "success", subject: name });
      reload();
    } catch (e) {
      setProfiles(snapshot);
      window.notify?.(toastFailed(`Couldn’t delete ${profileLabel(name)}`, e, { subject: name }));
    }
  }, [setProfiles, reload]);
  const adminOnDeleteProfile = canAdminEarly ? onDeleteProfile : null;
  const onTogglePauseProfile = useCallback((profile) => {
    const next = !profile.paused;
    setProfiles((prev) => prev.map((p) => (p.name === profile.name ? { ...p, paused: next } : p)));
    invoke("set_config_field", { profile: profile.name, key: "paused", value: next ? "true" : "false" })
      .then(() => reload())
      .catch((e) => {
        setProfiles((prev) => prev.map((p) => (p.name === profile.name ? { ...p, paused: !next } : p)));
        window.notify?.(toastFailed(`Couldn’t pause ${profileLabel(profile.name)}`, e, { subject: profile.name }));
      });
  }, [setProfiles, reload]);
  const adminOnTogglePauseProfile = canAdminEarly ? onTogglePauseProfile : null;
  useEffect(() => {
    const conn = hostConnections.connections.find(
      (c) => c.id === hostConnections.active_id,
    );
    // Unknown/probing stay truthy — only a confirmed-dead daemon pauses pollers.
    connectionOnlineRef.current =
      conn?.status !== "offline" &&
      conn?.status !== "disabled" &&
      conn?.status !== "auth-failed" &&
      conn?.status !== RATE_LIMITED;
  }, [hostConnections]);
  useEffect(() => {
    workgroupsRef.current = workgroups;
  }, [workgroups]);

  const hubPubkeyOf = useCallback(
    (profileName) =>
      profiles.find((p) => p.name === profileName)?.pubkey_b64 ?? null,
    [profiles],
  );

  const {
    taskByWorkgroup,
    setTaskByWorkgroup,
    activityByWorkgroup,
    setActivityByWorkgroup,
    seenMtimesRef,
  } = useWorkgroupTasks({ workgroups, hubPubkeyOf, connectionId: hostConnections.active_id });

  const [settingsRefreshTick, setSettingsRefreshTick] = useState(0);
  const [settingsRefreshing, setSettingsRefreshing] = useState(false);
  const onSettingsRefresh = useCallback(async () => {
    setSettingsRefreshing(true);
    try {
      await reload();
    } finally {
      setSettingsRefreshTick((t) => t + 1);
      setSettingsRefreshing(false);
    }
  }, [reload]);

  useEffect(() => installUpdater(), []);

  // A deleted/forbidden session must not survive as a cached ghost transcript.
  const { refresh: refreshSessionData, dropDeadSession } = useMemo(
    () =>
      createSessionRefresher({
        activeConnectionIdRef,
        sessionDataRef,
        viewRef,
        setSessionData,
        clearViewSession: (profile, sessionId) =>
          setView((v) =>
            v.kind === "profile" && v.profile === profile && v.sessionId === sessionId
              ? { ...v, sessionId: null }
              : v,
          ),
        isChatSessionData,
      }),
    [],
  );

  const [sessionLoadError, setSessionLoadError] = useState(null);
  const sessionOpener = useMemo(
    () =>
      createSessionOpener({
        activeConnectionIdRef,
        sessionDataRef,
        setSessionData,
        setSessionSync,
        isChatSessionData,
        onGone: (connId, profile, sessionId) => dropDeadSession(connId, profile, sessionId),
        onNonChat: (_connId, _profile, sessionId) =>
          setView((v) =>
            v.kind === "profile" && v.sessionId === sessionId
              ? { ...v, sessionId: null }
              : v,
          ),
        onError: (e, _connId, profile, sessionId) => {
          if (sessionDataRef.current?.turns?.length > 0) {
            notify(toastFailed("Couldn’t refresh the session", e));
            return;
          }
          setSessionLoadError({ key: `${profile}:${sessionId}`, message: String(e) });
        },
      }),
    [],
  );

  const [sessionRetryTick, setSessionRetryTick] = useState(0);
  useEffect(() => {
    setSessionSync(null);
    setSessionLoadError(null);
    if (view.kind !== "profile" || !view.sessionId) {
      setSessionData(null);
      return undefined;
    }
    const session = sessionOpener.open(view.profile, view.sessionId);
    sessionLoadRef.current = session;
    return () => {
      if (sessionLoadRef.current === session) sessionLoadRef.current = null;
      session();
    };
  }, [view, hostConnections.active_id, sessionOpener, sessionRetryTick]);
  const onLoadEarlierTurns = useCallback(() => sessionLoadRef.current?.loadEarlier?.(), []);
  useEffect(() => {
    if (searchOpen) sessionLoadRef.current?.loadAll?.();
  }, [searchOpen, view, sessionRetryTick]);
  const sessionLoadFailure = view.kind === "profile" && sessionLoadError?.key === `${view.profile}:${view.sessionId}`
    ? sessionLoadError.message
    : null;

  const scheduleReload = useCoalescedCallback(() => reloadRef.current?.(), 500, 5000);
  const schedulePendingSync = useCoalescedCallback(() => {
    approval.refetch();
    clarification.refetch();
  }, 300, 3000);

  const scheduleSessionRefresh = useCoalescedCallback((profile, sessionId) => {
    refreshSessionData(profile, sessionId);
  }, 350);

  const onRefreshSession = useCallback(() => {
    const v = viewRef.current;
    if (v?.kind === "profile" && v.profile && v.sessionId) {
      refreshSessionData(v.profile, v.sessionId);
    }
    reloadRef.current?.();
  }, [refreshSessionData]);

  const applyChange = useCallback((ev) => {
    if (!ev || !ev.kind) return;
    const v = viewRef.current;
    switch (ev.kind) {
      case "session": {
        const activeConnectionId = hostConnectionsRef.current?.active_id ?? null;
        const liveForSession = Object.values(pendingTurnsRef.current).some(
          (t) =>
            (t.connectionId ?? null) === activeConnectionId &&
            t.profile === ev.profile &&
            (t.sessionId ?? t.launchSessionId) === ev.session_id,
        );
        if (
          v.kind === "profile" &&
          v.profile === ev.profile &&
          v.sessionId === ev.session_id &&
          !liveForSession
        ) {
          scheduleSessionRefresh(ev.profile, ev.session_id);
        }
        scheduleReload();
        break;
      }
      case "workgroup_transcript": {
        if (ev.refreshRoster) scheduleReload();
        const key = `${ev.profile}/${ev.wg_id}`;
        const connectionId = hostConnectionsRef.current?.active_id;
        setActivityByWorkgroup((prev) => ({ ...prev, [key]: Date.now() }));
        // No reload and no fetch for background workgroups: the badge comes from the activity map, the order and the time from the local mtime patch. Transcript work happens only for the open view.
        touchWorkgroup(ev.profile, ev.wg_id);
        if (!isActiveWorkgroupView(v, ev)) break;
        fetchWorkgroupTranscript(connectionId, ev.profile, ev.wg_id)
          .then((msgs) => {
            if (!Array.isArray(msgs)) return;
            // Drop late result from a previous daemon.
            if (hostConnectionsRef.current?.active_id !== connectionId) return;
            const hub =
              profilesRef.current.find((p) => p.name === ev.profile)
                ?.pubkey_b64 ?? null;
            const task = findLatestTask(msgs, hub);
            setTaskByWorkgroup((prev) => {
              if (task == null) return prev;
              return prev[key] === task ? prev : { ...prev, [key]: task };
            });
            seenMtimesRef.current = {
              ...seenMtimesRef.current,
              [key]: Math.floor(Date.now() / 1000),
            };
            saveCachedMessages(connectionId, ev.profile, ev.wg_id, msgs);
          })
          .catch(() => {});
        break;
      }
      case "workgroup_meta":
      case "workgroup_members":
      case "peers":
      case "subscriptions":
      case "config":
        scheduleReload();
        break;
      default:
        break;
    }
  }, [scheduleReload, schedulePendingSync, scheduleSessionRefresh, setActivityByWorkgroup, setTaskByWorkgroup, seenMtimesRef, touchWorkgroup]);

  useEffect(() => {
    let cancelled = false;
    let unlistenFs = null;
    listen("fs-change", (e) => {
      if ((hostConnectionsRef.current?.active_id ?? "local") === "local") applyChange(e.payload);
    })
      .then((fn) => {
        if (cancelled) safeUnlisten(fn);
        else unlistenFs = fn;
      })
      .catch(() => {});
    const unsubDaemon = subscribeDaemonEvent((e) => {
      const payload = e.payload ?? {};
      const cls = classifyDaemonPayload(
        payload,
        hostConnectionsRef.current?.active_id,
      );
      if (cls === "drop") return;
      const frame = payload.frame ?? payload;
      if (cls === "replay") {
        // Reconnect backfill (up to 200 frames in a burst): one coalesced reload covers state catch-up; per-event fetch fan-out would hammer the freshly restarted daemon.
        const needs = replayNeeds(frame);
        if (needs.reload) scheduleReload();
        if (needs.pending) schedulePendingSync();
        const open = viewRef.current;
        if (needs.session && open?.kind === "profile" && open.profile && open.sessionId) {
          scheduleSessionRefresh(open.profile, open.sessionId);
        }
        return;
      }
      // approval.request: enqueue caution prompt. approval.resolved: pop in case another client answered first.
      if (frame?.event === "approval.request") {
        approval.merge(frame.data ?? {});
        return;
      }
      if (frame?.event === "approval.resolved") {
        const rid = frame.data?.request_id;
        if (rid) approval.resolve(rid);
        return;
      }
      if (frame?.event === "clarification.request") {
        clarification.merge(frame.data ?? {});
        return;
      }
      if (frame?.event === "clarification.resolved") {
        const rid = frame.data?.request_id;
        if (rid) clarification.resolve(rid);
        return;
      }
      const mapped = fromDaemonFrame(frame);
      if (mapped) applyChange(mapped);
    });
    return () => {
      cancelled = true;
      safeUnlisten(unlistenFs);
      unsubDaemon();
    };
  }, [applyChange, hostConnectionsRef, approval.merge, approval.resolve, clarification.merge, clarification.resolve, scheduleReload]);

  const sendingRef = useRef(false);
  const mountedRef = useRef(true);
  const acceptancesRef = useRef(new Set());
  useEffect(() => {
    mountedRef.current = true;
    const acceptances = acceptancesRef.current;
    return () => {
      mountedRef.current = false;
      for (const acceptance of acceptances) acceptance.cancel();
      acceptances.clear();
    };
  }, []);
  const activeSettingsWorkgroup = useMemo(() => {
    if (view.kind !== "settings" || settingsTarget?.kind !== "workgroup") {
      return null;
    }
    return workgroups.find((w) => w.id === settingsTarget.id) ?? null;
  }, [view, settingsTarget, workgroups]);

  const activeWorkgroup = useMemo(() => {
    if (view.kind === "workgroup") {
      return (
        workgroups.find(
          (w) => w.id === view.id && w.profile === view.profile,
        ) ?? null
      );
    }
    return null;
  }, [view, workgroups]);

  const activeProfile = useMemo(() => {
    if (view.kind === "profile") {
      return profiles.find((p) => p.name === view.profile) ?? null;
    }
    if (view.kind === "settings" && settingsTarget?.kind === "profile") {
      return (
        profiles.find((p) => p.name === settingsTarget.id) ?? profiles[0] ?? null
      );
    }
    return null;
  }, [view, profiles, settingsTarget]);
  const activeProfileName = activeProfile?.name ?? null;
  const panelOwner = useMemo(
    () => (activeProfile ? { name: activeProfile.name, shape: activeProfile.shape, accent: activeProfile.accent } : null),
    [activeProfile],
  );
  const historyKind = activeWorkgroup || activeSettingsWorkgroup
    ? "tasks"
    : activeProfileName ? "sessions" : null;
  const canReadAloud = view.kind === "profile" && (sessionData?.turns ?? []).some((t) => t?.assistant);
  const onOpenHistory = useCallback(() => {
    if (settingsLocked()) {
      warnSettingsDirty();
      return;
    }
    if (activeWorkgroup) {
      setTaskHistoryOpenTick((n) => n + 1);
      return;
    }
    if (activeSettingsWorkgroup) {
      setView({
        kind: "workgroup",
        profile: activeSettingsWorkgroup.profile,
        id: activeSettingsWorkgroup.id,
      });
      setTaskHistoryOpenTick((n) => n + 1);
      return;
    }
    if (activeProfileName) {
      if (view.kind !== "profile" || view.profile !== activeProfileName) {
        setView({
          kind: "profile",
          profile: activeProfileName,
          sessionId: isChatSessionSummary(activeProfile?.latest_session)
            ? activeProfile.latest_session.id
            : null,
        });
      }
      setSessionsDropdownOpenTick((n) => n + 1);
    }
  }, [activeWorkgroup, activeSettingsWorkgroup, activeProfileName, activeProfile, view]);

  const onRefreshActiveThread = useCallback(() => {
    const v = viewRef.current;
    if (v?.kind === "profile") {
      onRefreshSession();
    } else if (v?.kind === "workgroup") {
      setWorkgroupRefreshTick((n) => n + 1);
    }
  }, [onRefreshSession]);

  const onToggleActiveProfilePause = useCallback(() => {
    if (activeProfile && adminOnTogglePauseProfile) {
      adminOnTogglePauseProfile(activeProfile);
    }
  }, [activeProfile, adminOnTogglePauseProfile]);

  const onToggleActiveWorkgroupPause = useCallback(() => {
    if (activeWorkgroup) setWorkgroupPauseTick((n) => n + 1);
  }, [activeWorkgroup]);

  const onToggleActiveContextPause = useCallback(() => {
    const v = viewRef.current;
    if (v?.kind === "profile") {
      onToggleActiveProfilePause();
    } else if (v?.kind === "workgroup") {
      onToggleActiveWorkgroupPause();
    }
  }, [onToggleActiveProfilePause, onToggleActiveWorkgroupPause]);

  const activityOnline = hostConnections.connections.find((c) => c.id === hostConnections.active_id)?.status === "online";
  const { activity, supported: activitySupported, counts: activityCounts } = useActivity({
    connectionId: hostConnections.active_id,
    online: activityOnline,
  });
  const rosterState = useMemo(
    () => (activitySupported ? rosterStates(activity) : null),
    [activity, activitySupported],
  );
  const onToggleActivityIfSupported = activitySupported ? onToggleActivity : null;
  useEffect(() => {
    if (!activitySupported) setActivityOpen(false);
  }, [activitySupported]);
  const accentByProfile = useMemo(() => {
    const out = {};
    for (const p of profiles) out[p.name] = p.accent ?? null;
    return out;
  }, [profiles]);
  const shapeByProfile = useMemo(() => {
    const out = {};
    for (const p of profiles) out[p.name] = p.shape;
    return out;
  }, [profiles]);
  const toastSubject = useCallback((subject) => {
    const owner = subject.kind === "workgroup" ? subject.hub : subject.name;
    return { shape: shapeByProfile[subject.name], accent: accentByProfile[owner] ?? null };
  }, [accentByProfile, shapeByProfile]);
  useToastSubjects(toastSubject);
  useScheduleToast(hostConnections.active_id);
  const onReviewActivity = useCallback((item) => {
    if (item?.profile && item.session_id) {
      setRewriteDraft(null);
      setView({ kind: "profile", profile: item.profile, sessionId: item.session_id });
    }
    const q = item?.kind === "clarification" ? clarification : approval;
    q.review(item.request_id);
  }, [approval, clarification]);

  const newSessionAvailable = profiles.length > 0;
  const bareRef = useRef(false);
  const unlessBare = (action) => (action ? (...args) => { if (!bareRef.current) action(...args); } : action);
  useWindowChrome({
    viewRef,
    onNewSession: unlessBare(newSessionAvailable ? onNewSession : null),
    onJumpToProfile: unlessBare(onJumpToProfile),
    onNewProfile: unlessBare(adminOnNewProfile),
    onNewWorkgroup: unlessBare(adminOnNewWorkgroup),
    onOpenSettings: unlessBare(adminOnOpenSettings),
    onToggleSearch: unlessBare(onToggleSearch),
    onToggleSidebarSearch: unlessBare(onToggleSidebarSearch),
    sidebarSearchAvailableRef,
    onTogglePalette: unlessBare(onTogglePalette),
    paletteOpenRef,
    onClosePalette,
    activeProfileName,
    historyKind,
    onOpenHistory: unlessBare(onOpenHistory),
    onRefreshThread: unlessBare(
      view.kind === "profile" || view.kind === "workgroup"
        ? onRefreshActiveThread
        : null,
    ),
    onToggleContextPause: unlessBare(
      view.kind === "profile" || view.kind === "workgroup"
        ? onToggleActiveContextPause
        : null,
    ),
    onToggleReadAloud: unlessBare(canReadAloud ? onToggleReadAloud : null),
    onBrowseTools: unlessBare(canManageProfileSurfaces ? onBrowseTools : null),
    onBrowseSkills: unlessBare(canManageProfileSurfaces ? onBrowseSkills : null),
    onBrowseMemory: unlessBare(canManageProfileSurfaces ? onBrowseMemory : null),
    onBrowseSchedule: unlessBare(canManageProfileSurfaces ? onBrowseSchedule : null),
    onToggleNotifications: canManageProfileSurfaces ? unlessBare(onOpenNotifications) : null,
    onToggleActivity: unlessBare(onToggleActivityIfSupported),
    onToggleShortcuts,
  });

  const pendingTurnForCurrentView = useForegroundTurn(turnsStore, {
    view,
    activeProfileName: activeProfile?.name,
    activeConnectionId: hostConnections.active_id,
  });
  useEffect(() => {
    foregroundTurnRef.current = pendingTurnForCurrentView;
  }, [pendingTurnForCurrentView]);
  const inlineScope = useMemo(() => ({
    profile: view.kind === "profile" ? view.profile : null,
    sessionIds: [view.sessionId, pendingTurnForCurrentView?.sessionId],
    live: !!pendingTurnForCurrentView,
  }), [view, pendingTurnForCurrentView]);
  const approvalSplit = useMemo(() => splitInline(approval.open, inlineScope), [approval.open, inlineScope]);
  const clarificationSplit = useMemo(() => splitInline(clarification.open, inlineScope), [clarification.open, inlineScope]);
  const modals = useMemo(() => modalRequests(approvalSplit, clarificationSplit), [approvalSplit, clarificationSplit]);
  const sessionMark = useSessionMark({
    turn: pendingTurnForCurrentView,
    needs: (!!activeProfile && !activeProfile.model) || approvalSplit.inline.length > 0 || clarificationSplit.inline.length > 0,
    paused: !!activeProfile?.paused,
    scope: view.kind === "profile" ? `${hostConnections.active_id ?? ""}:${view.profile ?? ""}` : "",
    session: view.kind === "profile" ? view.sessionId ?? null : null,
  });
  const pendingProfiles = usePendingProfiles(turnsStore, hostConnections.active_id);

  const [firstRunHint, setFirstRunHint] = useState(() => !firstRunHintSeen());
  const dismissFirstRunHint = useCallback(() => {
    markFirstRunHintSeen();
    setFirstRunHint(false);
  }, []);

  const onSend = useCallback(
    async (text, model, opts) => {
      const attachments = opts?.attachments?.length ? opts.attachments : null;
      if ((!text.trim() && !attachments) || !activeProfile) return false;
      if (activeProfile.paused) return false;
      if (sendingRef.current) return false;
      sendingRef.current = true;
      let held = true;
      const release = () => {
        if (!held) return;
        held = false;
        sendingRef.current = false;
      };
      try {
        const profileName = activeProfile.name;
        const startSessionId =
          view.kind === "profile" ? view.sessionId : null;
        const overrideTurn =
          opts && Number.isInteger(opts.rewriteFromTurn)
            ? opts.rewriteFromTurn
            : null;
        const rewriteFromTurn = overrideTurn ?? (
          rewriteDraft &&
          rewriteDraft.profile === profileName &&
          rewriteDraft.sessionId === startSessionId
            ? rewriteDraft.turnIndex
            : null
        );

        const activeConnectionId = hostConnectionsRef.current?.active_id ?? null;
        const prior = Object.values(pendingTurnsRef.current).find((t) =>
          (t.connectionId ?? null) === activeConnectionId &&
          t.profile === profileName &&
          (startSessionId != null
            ? (t.sessionId ?? t.launchSessionId) === startSessionId
            : (t.launchSessionId ?? null) === null),
        );
        if (turnBlocksSend(prior)) {
          notify({ title: "A turn is already running", hint: "Wait for it or press Stop" });
          return false;
        }
        if (prior) {
          removeTurn(prior.requestId);
        }

        const requestId = `desktop-${profileName}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;

        startTurn({
          user: text,
          tools: [],
          error: null,
          profile: profileName,
          connectionId: activeConnectionId,
          sessionId: startSessionId,
          launchSessionId: startSessionId,
          requestId,
          attachments,
          rewriteFromTurn,
          at: Date.now() / 1000,
        });

        let wireAttachments = attachments;
        if (attachments) {
          const conns = hostConnectionsRef.current;
          const conn = conns?.connections?.find((c) => c.id === conns.active_id);
          if (conn && conn.kind !== "local") {
            try {
              wireAttachments = await Promise.all(
                attachments.map(async (a) => {
                  const staged = await invoke("attachment_stage", {
                    profile: profileName,
                    path: a.path,
                    mime: a.mime,
                    connectionId: activeConnectionId,
                  });
                  return { path: staged.path, name: staged.name, mime: staged.mime };
                }),
              );
            } catch (e) {
              notify(toastFailed("Couldn’t upload the attachment", e));
              removeTurn(requestId);
              return false;
            }
          }
        }

        const acceptance = watchAcceptance(requestId);
        acceptancesRef.current.add(acceptance);
        acceptance.promise.then(() => acceptancesRef.current.delete(acceptance));
        await acceptance.ready;
        if (!mountedRef.current) {
          acceptance.cancel();
          return false;
        }
        try {
          await invoke("chat_send_stream", {
            profile: profileName,
            sessionId: startSessionId,
            rewriteFromTurn,
            text,
            model: model ?? null,
            requestId,
            attachments: wireAttachments,
            connectionId: activeConnectionId,
          });
        } catch (e) {
          acceptance.cancel();
          notify(toastFailed("Couldn’t send the message", e));
          removeTurn(requestId);
          return false;
        }
        release();
        const verdict = await acceptance.promise;
        if (!mountedRef.current) return true;
        if (!verdict.accepted) {
          removeTurn(requestId);
          notify({ title: "The daemon didn’t take the message", hint: describeConnectionError(verdict.text), kind: "danger" });
          return false;
        }
        dismissFirstRunHint();
        return true;
      } finally {
        release();
      }
    },
    [activeProfile, view, rewriteDraft, notify, dismissFirstRunHint, startTurn, removeTurn, pendingTurnsRef, hostConnectionsRef],
  );

  const onCancelTurn = useCallback(() => {
    const pending = foregroundTurnRef.current;
    if (!pending?.profile) return;
    invoke("chat_cancel", {
      profile: pending.profile,
      requestId: pending.requestId,
      connectionId: pending.connectionId ?? null,
    }).catch(() => {});
  }, []);

  const onSelectWorkgroup = useCallback((wg) => {
    setView({ kind: "workgroup", profile: wg.profile, id: wg.id });
  }, []);

  const onOpenProfile = useCallback((profile) => {
    setRewriteDraft(null);
    setView(profileLandingView(profile));
  }, []);

  const onChangeSession = useCallback((sessionId) => {
    setRewriteDraft(null);
    setView((v) => (v.kind === "profile" ? { ...v, sessionId } : v));
  }, []);

  const onNewSessionForCurrentProfile = useCallback(() => {
    const v = viewRef.current;
    if (v?.kind === "profile") startNewThread(v.profile);
  }, [startNewThread]);

  const onRewriteMessage = useCallback((profileName, sessionId, turnIndex, text) => {
    if (!profileName || !sessionId || !text) return;
    setRewriteDraft({
      profile: profileName,
      sessionId,
      turnIndex,
      text,
      nonce: Date.now(),
    });
  }, []);

  const onRetryMessage = useCallback((profileName, sessionId, turnIndex, text) => {
    if (!profileName || !sessionId || !text) return;
    onSend(text, null, { rewriteFromTurn: turnIndex });
  }, [onSend]);

  const onOpenWorkgroup = useCallback((workgroup) => {
    setView({
      kind: "workgroup",
      profile: workgroup.profile,
      id: workgroup.id,
    });
  }, []);

  const onViewAllWorkgroups = useCallback(() => {
    setView({ kind: "workgroups" });
  }, []);

  const closeSettings = useCallback(() => {
    const t = settingsTargetRef.current;
    if (t?.kind === "connections") {
      const next = settingsTargetAfterExit(t, settingsBeforeConnectionsRef.current);
      settingsTargetRef.current = next;
      setSettingsTarget(next);
    }
    setView(leavingSettingsView(t));
  }, []);

  const activeConnection = hostConnections.connections.find(
    (c) => c.id === hostConnections.active_id,
  );
  const daemonOffline =
    !!activeConnection &&
    (activeConnection.status === "offline" ||
      activeConnection.status === "disabled" ||
      activeConnection.status === "auth-failed" ||
      activeConnection.status === RATE_LIMITED);

  const sidebarSearchAvailable = !daemonOffline && view.kind !== "settings";
  const emptyRosterKey = workgroups.length > 0 ? "profiles" : adminOnNewProfile ? "roster" : "rosterMember";
  useEffect(() => {
    sidebarSearchAvailableRef.current = sidebarSearchAvailable;
    if (!sidebarSearchAvailable) setSidebarSearchOpen(false);
  }, [sidebarSearchAvailable]);

  const localActive = activeConnection?.kind === "local";
  const localOnline = hostConnections.connections.some((c) => c.kind === "local" && c.status === "online");
  const [localSeenOnline, setLocalSeenOnline] = useState(false);
  const [localEverOnline, setLocalEverOnline] = useState(localEverOnlineSeen);
  useEffect(() => {
    if (localActive && activeConnection?.status === "online") setLocalSeenOnline(true);
  }, [localActive, activeConnection?.status]);
  useEffect(() => {
    if (!localOnline) return;
    markLocalEverOnline();
    setLocalEverOnline(true);
  }, [localOnline]);
  const localDaemonEnabled = localActive && !localSeenOnline && activeConnection?.status === "offline";
  const localDaemon = useLocalDaemon({
    enabled: localDaemonEnabled,
    onStarted: onLocalDaemonStarted,
  });
  const showWelcome = localActive && daemonOffline
    && (localDaemon.phase !== "idle" || localDaemon.launched || ["stopped", "absent", "unsupported"].includes(localDaemon.state));
  const welcomePhase = localDaemon.launched && localDaemon.phase === "idle" ? "starting" : localDaemon.phase;
  const firstRun = !localEverOnline && hostConnections.connections.length <= 1;
  const detecting = localDaemonEnabled && localDaemon.state === null && localDaemon.phase === "idle";
  const localUndecided = !activeConnection || (localActive && ["unknown", "probing", undefined].includes(activeConnection.status));
  const bare = firstRun && (showWelcome || detecting || localUndecided);
  bareRef.current = bare;
  const retryLocal = useCallback(() => {
    setLocalSeenOnline(false);
    onRefreshHostConnectionStatus();
  }, [onRefreshHostConnectionStatus]);
  const showFirstRunHint = firstRunHint && localActive && activeConnection?.status === "online" && view.kind === "profile";

  const activeStatus = activeConnection?.status;
  const connectionDisabled = activeStatus === "disabled";
  const connectionRateLimited = activeStatus === RATE_LIMITED;
  const switchBannerVisible = useDelayedFlag(
    connectionSwitching && !daemonOffline,
    300,
  );
  const connectionDisplayName =
    activeConnection?.kind === "remote"
      ? activeConnection?.name ?? "remote daemon"
      : "local daemon";

  // The local connection answers an outage with its welcome or the banner, never the switcher.
  const autoOpenConnectionSwitcher =
    hostConnections.connections.length > 0 &&
    (activeStatus === "auth-failed" ||
      connectionDisabled ||
      (activeStatus === "offline" && activeConnection?.kind !== "local"));

  const connectionLocked =
    autoOpenConnectionSwitcher &&
    !hostConnections.connections.some(
      (c) => c.kind === "remote" || c.status === "online",
    );

  const jumpTargets = useMemo(
    () =>
      orderedJumpTargets({
        profiles,
        workgroups,
        pinnedProfiles: pinned.profiles ?? [],
        pinnedWorkgroups: pinned.workgroups ?? [],
      }),
    [profiles, workgroups, pinned],
  );

  useEffect(() => {
    jumpTargetsRef.current = jumpTargets;
  }, [jumpTargets]);

  const firstProfile = useMemo(() => firstRosterProfile(jumpTargets), [jumpTargets]);
  useEffect(() => {
    if (view.kind !== "landing" || !firstProfile || !(rosterAnswered || rosterSettled || daemonOffline)) return;
    setRewriteDraft(null);
    setView((v) => (v.kind === "landing" ? profileLandingView(firstProfile) : v));
  }, [view.kind, firstProfile, rosterAnswered, rosterSettled, daemonOffline]);

  const viewGenerationRef = useRef({ profile: null, generation: 0 });
  useEffect(() => {
    if (view.kind !== "profile") return;
    if (viewGenerationRef.current.profile !== view.profile) viewGenerationRef.current = { profile: view.profile, generation: rosterGeneration };
  }, [view.kind, view.profile, rosterGeneration]);
  useEffect(() => {
    if (!rosterAnswered || connectionSwitching || view.kind !== "profile") return;
    if (profiles.some((p) => p.name === view.profile)) return;
    if (rosterGeneration <= viewGenerationRef.current.generation) {
      reload();
      return;
    }
    setView((v) => (v.kind === "profile" && v.profile === view.profile ? LANDING_VIEW : v));
  }, [rosterAnswered, connectionSwitching, view.kind, view.profile, profiles, rosterGeneration, reload]);

  const workgroupGenerationRef = useRef({ key: null, generation: 0 });
  useEffect(() => {
    if (view.kind !== "workgroup") {
      workgroupGenerationRef.current = { key: null, generation: 0 };
      return;
    }
    const key = `${view.profile}/${view.id}`;
    if (workgroupGenerationRef.current.key !== key) workgroupGenerationRef.current = { key, generation: rosterGeneration };
  }, [view.kind, view.profile, view.id, rosterGeneration]);
  const workgroupIds = workgroups.map((w) => `${w.profile}/${w.id}`).join("\n");
  const activeOnline = hostConnections.connections.find((c) => c.id === hostConnections.active_id)?.status === "online";
  useEffect(() => {
    if (!rosterAnswered || connectionSwitching || !activeOnline || view.kind !== "workgroup") return;
    if (workgroupIds.split("\n").includes(`${view.profile}/${view.id}`)) return;
    if (rosterGeneration <= workgroupGenerationRef.current.generation) {
      reload();
      return;
    }
    setView((v) => (v.kind === "workgroup" && v.id === view.id && v.profile === view.profile ? { kind: "workgroups" } : v));
    notify(WORKGROUP_GONE);
  }, [rosterAnswered, connectionSwitching, activeOnline, view.kind, view.profile, view.id, workgroupIds, rosterGeneration, reload]);

  const lastProfileByConnectionRef = useRef({});
  useEffect(() => {
    if (view.kind === "profile" && view.profile) {
      lastProfileByConnectionRef.current[hostConnections.active_id ?? ""] = view.profile;
    }
  }, [view, hostConnections.active_id]);
  newSessionProfileRef.current = () =>
    newSessionProfile({
      view: viewRef.current,
      profiles: profilesRef.current,
      lastSeen: lastProfileByConnectionRef.current[hostConnectionsRef.current?.active_id ?? ""] ?? null,
      firstProfile,
    });

  const trayDaemon = useMemo(
    () => ({ state: localDaemon.state, phase: localDaemon.phase, launched: localDaemon.launched }),
    [localDaemon.state, localDaemon.phase, localDaemon.launched],
  );
  const otherActivity = useOtherActivity({ connections: hostConnections.connections, activeId: hostConnections.active_id });
  useTrayAnnouncer({
    connection: activeConnection,
    daemon: trayDaemon,
    activity,
    activitySupported,
    member: !canManageProfileSurfaces,
    unread: notificationsUnread,
    shapeByProfile,
    accentByProfile,
    otherActivity,
  });
  const jumpHints = useMemo(() => {
    const out = {};
    jumpTargets.slice(0, 9).forEach((item, i) => {
      const k =
        item.kind === "profile"
          ? `profile:${item.target.name}`
          : `workgroup:${item.target.profile}/${item.target.id}`;
      out[k] = i + 1;
    });
    return out;
  }, [jumpTargets]);

  const paletteCommands = useCommands({
    view,
    searchOpen,
    onCycleTheme: cycleThemeOnce,
    activeProfileName,
    historyKind,
    onOpenSettings: adminOnOpenSettings,
    onCloseSettings: closeSettings,
    onToggleSearch,
    onToggleSidebarSearch: sidebarSearchAvailable ? onToggleSidebarSearch : null,
    sidebarSearchOpen,
    onNewProfile: adminOnNewProfile,
    onNewWorkgroup: adminOnNewWorkgroup,
    onNewSession: newSessionAvailable ? onNewSession : null,
    onRefreshThread:
      view.kind === "profile" || view.kind === "workgroup"
        ? onRefreshActiveThread
        : null,
    onToggleReadAloud: canReadAloud ? onToggleReadAloud : null,
    canReadAloud,
    readAloudActive,
    canRefreshThread: canRefreshProfileThread(view, sessionData),
    profilePaused: !!activeProfile?.paused,
    onToggleProfilePause:
      activeProfile && adminOnTogglePauseProfile ? onToggleActiveProfilePause : null,
    workgroupPaused: !!activeWorkgroup?.paused,
    onToggleWorkgroupPause: activeWorkgroup ? onToggleActiveWorkgroupPause : null,
    onBrowseTools: canManageProfileSurfaces ? onBrowseTools : null,
    onBrowseSkills: canManageProfileSurfaces ? onBrowseSkills : null,
    onBrowseMemory: canManageProfileSurfaces ? onBrowseMemory : null,
    onBrowseSchedule: canManageProfileSurfaces ? onBrowseSchedule : null,
    onOpenHistory,
    onToggleNotifications: canManageProfileSurfaces ? onOpenNotifications : null,
    onToggleActivity: onToggleActivityIfSupported,
    onOpenShortcuts: onToggleShortcuts,
  });

  const onPaletteOpenSession = useCallback((profile, sessionId) => {
    setRewriteDraft(null);
    setView({ kind: "profile", profile, sessionId });
  }, []);

  return (
    <div className={bare ? `${styles.app} ${styles.bare}` : styles.app}>
      {bare ? null : (
        <Sidebar
          profiles={profiles}
          workgroups={workgroups}
          taskByWorkgroup={taskByWorkgroup}
          activityByWorkgroup={activityByWorkgroup}
          pendingProfiles={pendingProfiles}
          activeMarkState={view.kind === "profile" ? sessionMark : null}
          rosterState={rosterState}
          view={view}
          settingsTarget={settingsTarget}
          pinned={pinned}
          jumpHints={jumpHints}
          hostConnections={hostConnections}
          daemonOffline={daemonOffline}
          connectionSyncing={connectionSyncing}
          rosterAnswered={rosterAnswered}
          onNewSessionWith={onNewSessionWith}
          onOpenProfile={onOpenProfile}
          onOpenWorkgroup={onOpenWorkgroup}
          onViewAllWorkgroups={onViewAllWorkgroups}
          onOpenSettings={adminOnOpenSettings}
          onOpenPalette={onTogglePalette}
          onNewProfile={adminOnNewProfile}
          onNewWorkgroup={adminOnNewWorkgroup}
          onCloseSettings={closeSettings}
          onSetSettingsTarget={setSettingsTarget}
          onOpenSettingsTarget={adminOpenSettingsFor}
          onTogglePin={onTogglePin}
          onTogglePauseProfile={adminOnTogglePauseProfile}
          onSetHostConnection={switchConnection}
          onAddHostConnection={addConnection}
          onForgetHostConnection={forgetConnection}
          onRenameHostConnection={onRenameHostConnection}
          onRefreshHostConnectionStatus={onRefreshHostConnectionStatus}
          autoOpenConnectionSwitcher={autoOpenConnectionSwitcher}
          connectionLocked={connectionLocked}
          onOpenNotifications={canManageProfileSurfaces ? onOpenNotifications : null}
          notificationsUnread={canManageProfileSurfaces ? notificationsUnread : 0}
          searchOpen={sidebarSearchOpen}
          onCloseSearch={onCloseSidebarSearch}
          onOpenActivity={onToggleActivityIfSupported}
          activityNeedsYou={activityCounts.needsYou}
        />
      )}
      <main className={styles.main}>
          {daemonOffline && !showWelcome && !bare && (
            <Banner
              kind={connectionDisabled || connectionRateLimited ? "warning" : "danger"}
              pulsing={!connectionDisabled && !connectionRateLimited}
              action={connectionDisabled || connectionRateLimited ? null : "Retry"}
              onAction={connectionDisabled || connectionRateLimited ? null : localActive ? retryLocal : onRefreshHostConnectionStatus}
            >
              {connectionFailureMessage(activeConnection) ??
                (activeConnection?.kind === "remote"
                  ? `${activeConnection?.name ?? "Remote"} unreachable — check network / tunnel.`
                  : "alpi on this computer is not answering — reconnecting…")}
            </Banner>
          )}
          {bare && !showWelcome ? (
            <WelcomeFrame />
          ) : showWelcome ? (
            <Welcome
              localState={localDaemon.state}
              phase={welcomePhase}
              error={localDaemon.error}
              onStart={localDaemon.start}
              onInstall={localDaemon.install}
              onCheckAgain={localDaemon.detect}
              onConnect={onAddHostConnection}
            />
          ) : view.kind === "settings" && canAdminEarly ? (
            <Settings
              profiles={profiles}
              workgroups={workgroups}
              target={settingsTarget}
              hostConnections={hostConnections}
              activeConnection={activeConnection}
              connectionSyncing={connectionSyncing}
              refreshTick={settingsRefreshTick}
              pinned={pinned}
              jumpHints={jumpHints}
              onTogglePin={onTogglePin}
              onSelectTarget={setSettingsTarget}
              onReplaceTarget={setRawSettingsTarget}
              onRefresh={onSettingsRefresh}
              onDeleteProfile={adminOnDeleteProfile}
              onOpenChat={closeSettings}
              onOpenConnections={openConnections}
              onOpenPanel={canManageProfileSurfaces ? onBrowsePanel : null}
              onCloseConnections={closeConnections}
              onSetHostConnection={switchConnection}
              onRefreshHostConnectionStatus={onRefreshHostConnectionStatus}
            />
          ) : (
            <>
              {!daemonOffline && switchBannerVisible && (
                <Banner kind="info" pulsing>
                  {activeStatus === "online"
                    ? `Connected to ${connectionDisplayName} — syncing profiles…`
                    : `Connecting to ${connectionDisplayName}…`}
                </Banner>
              )}
              {view.kind === "workgroups" && (
                <WorkgroupsView
                  workgroups={workgroups}
                  profiles={profiles}
                  syncing={connectionSyncing}
                  stale={rosterStale}
                  onRefresh={reload}
                  taskByWorkgroup={taskByWorkgroup}
                  activityByWorkgroup={activityByWorkgroup}
                  runByWorkgroup={rosterState?.workgroups ?? null}
                  onOpenWorkgroup={onOpenWorkgroup}
                  onNewWorkgroup={adminOnNewWorkgroup}
                />
              )}
              {view.kind === "workgroup" && activeWorkgroup && (
                <WorkgroupView
                  key={`${hostConnections.active_id}/${activeWorkgroup.profile}/${activeWorkgroup.id}`}
                  workgroup={activeWorkgroup}
                  profiles={profiles}
                  connectionId={hostConnections.active_id}
                  connectionName={activeConnection?.name ?? null}
                  onReload={reload}
                  daemonOffline={daemonOffline}
                  onGone={onWorkgroupGone}
                  onActiveTask={(task) => {
                    setActiveTask(task);
                    if (task == null) return;
                    const key = `${activeWorkgroup.profile}/${activeWorkgroup.id}`;
                    setTaskByWorkgroup((prev) =>
                      prev[key] === task ? prev : { ...prev, [key]: task },
                    );
                  }}
                  onOpenSettings={canAdminEarly ? (wg) => {
                    setSettingsTarget({ kind: "workgroup", id: wg.id, profile: wg.profile });
                    setView({ kind: "settings" });
                  } : null}
                  searchOpen={searchOpen}
                  onCloseSearch={onCloseSearch}
                  taskHistoryOpenTick={taskHistoryOpenTick}
                  refreshCommandTick={workgroupRefreshTick}
                  pauseCommandTick={workgroupPauseTick}
                />
              )}
              {view.kind === "landing" && !firstProfile && !rosterAnswered && rosterSettled && !connectionSwitching && !daemonOffline && (
                <LoadFailed label="profiles" onRetry={() => reload()} />
              )}
              {view.kind === "landing" && !firstProfile && rosterAnswered && !connectionSwitching && !daemonOffline && (
                <EmptyState
                  heading={EMPTY[emptyRosterKey].title}
                  subtitle={EMPTY[emptyRosterKey].hint}
                  action={adminOnNewProfile ? { label: "New profile", onClick: adminOnNewProfile } : null}
                />
              )}
              {view.kind === "profile" && (
                <ChatPane
                  view={view}
                  profiles={profiles}
                  activeProfile={activeProfile}
                  connectionId={hostConnections.active_id}
                  connectionName={activeConnection?.name ?? null}
                  sessionData={sessionData}
                  sessionSync={sessionSync}
                  loadError={sessionLoadFailure}
                  onRetryLoad={() => setSessionRetryTick((t) => t + 1)}
                  daemonOffline={daemonOffline}
                  turnsStore={turnsStore}
                  onLoadEarlierTurns={onLoadEarlierTurns}
                  markState={sessionMark}
                  inlineApprovals={approvalSplit.inline}
                  managesApprovals={canManageProfileSurfaces}
                  inlineClarifications={clarificationSplit.inline}
                  onApprovalResolved={approval.resolve}
                  onClarificationResolved={clarification.resolve}
                  onSend={onSend}
                  onCancel={onCancelTurn}
                  onConfigureProfile={canAdminEarly ? (p) => {
                    setSettingsTarget({ kind: "profile", id: p.name });
                    setView({ kind: "settings" });
                  } : null}
                  onProfileSaved={reload}
                  onTogglePauseProfile={adminOnTogglePauseProfile}
                  onRewriteMessage={onRewriteMessage}
                  onRetryMessage={onRetryMessage}
                  rewriteDraft={rewriteDraft}
                  onRewriteDraftApplied={() => {
                    setRewriteDraft((prev) =>
                      prev ? { ...prev, consumed: true } : prev,
                    );
                  }}
                  pendingAttachment={pendingAttachment}
                  onPendingAttachmentApplied={() => {
                    setPendingAttachment((prev) =>
                      prev ? { ...prev, consumed: true } : prev,
                    );
                  }}
                  onOpenSkills={canManageProfileSurfaces ? onBrowseSkills : null}
                  onOpenMemory={canManageProfileSurfaces ? onBrowseMemory : null}
                  onOpenTools={canManageProfileSurfaces ? onBrowseTools : null}
                  onOpenSchedule={canManageProfileSurfaces ? onBrowseSchedule : null}
                  canManageProfileSurfaces={canManageProfileSurfaces}
                  onRefreshSession={onRefreshSession}
                  onNewSession={onNewSessionForCurrentProfile}
                  sessionsOpenTick={sessionsDropdownOpenTick}
                  readAloudTick={readAloudTick}
                  onChangeSession={onChangeSession}
                  searchOpen={searchOpen}
                  onCloseSearch={onCloseSearch}
                />
              )}
            </>
          )}
          {showFirstRunHint && !bare && !showWelcome && <FirstRunHint />}
      </main>
      <CommandPalette
        open={paletteOpen}
        onClose={onClosePalette}
        commands={paletteCommands}
        profiles={profiles}
        workgroups={workgroups}
        jumpHints={jumpHints}
        connectionId={hostConnections.active_id}
        onOpenProfile={onOpenProfile}
        onOpenWorkgroup={onOpenWorkgroup}
        onOpenSession={onPaletteOpenSession}
      />
      <ShortcutsSheet open={shortcutsOpen} onClose={onCloseShortcuts} />
      <ActivityPanel
        open={activityOpen && activitySupported}
        onClose={onCloseActivity}
        activity={activity}
        connectionId={hostConnections.active_id}
        canRetry={canAdminEarly}
        onRetry={(profile, id) => invoke("schedule_fire", { profile, id, ...(hostConnections.active_id ? { connectionId: hostConnections.active_id } : {}) })}
        accentByProfile={accentByProfile}
        shapeByProfile={shapeByProfile}
        onReview={onReviewActivity}
        onOpenSession={(profile, sessionId) => {
          setRewriteDraft(null);
          setView({ kind: "profile", profile, sessionId: sessionId || null });
        }}
        onOpenWorkgroup={(profile, id) => setView({ kind: "workgroup", profile, id })}
        onOpenJob={(profile, jobId) => {
          if (!panelsMayLeave()) return;
          if (viewRef.current?.kind === "settings" && hasDirtySettings()) {
            window.notify?.(SETTINGS_DIRTY);
            return;
          }
          setView({ kind: "profile", profile, sessionId: null });
          setScheduleJob({ id: jobId });
          setBrowse("schedule");
        }}
        onOpenProfile={(name) => {
          const p = profilesRef.current.find((x) => x.name === name);
          if (p) onOpenProfile(p);
        }}
      />
      <ProfilePanels
        key={profileSurfaceKey("panels", hostConnections.active_id, activeProfileName)}
        section={canManageProfileSurfaces ? browse : null}
        onSection={(id) => { setScheduleJob(null); setBrowse(id); }}
        onClose={onCloseBrowse}
        owner={panelOwner}
        profile={activeProfileName}
        connectionId={hostConnections.active_id}
        canEdit={canAdminEarly}
        openJob={scheduleJob}
        guardRef={panelGuardRef}
        onOpenOutput={openNotificationsForDeeplink}
      />
      <CreateProfileModal
        open={createProfileOpen}
        existingNames={profiles.map((p) => p.name)}
        onClose={() => setCreateProfileOpen(false)}
        onCreatedBehind={() => reload()}
        onCreated={async (profileName) => {
          setCreateProfileOpen(false);
          await reload();
          setSettingsTarget({ kind: "profile", id: profileName });
          setView({ kind: "settings" });
        }}
      />
      <CreateWorkgroupModal
        open={createWorkgroupOpen}
        profiles={profiles}
        connectionId={hostConnections.active_id}
        onClose={() => setCreateWorkgroupOpen(false)}
        onCreated={async (wgId, hubName) => {
          setCreateWorkgroupOpen(false);
          await reload();
          if (wgId) {
            setSettingsTarget({ kind: "workgroup", id: wgId, profile: hubName });
            setView({ kind: "settings" });
          }
        }}
      />
      <ApprovalModal requests={modals.approvals} onResolved={approval.resolve} onLater={approval.later} manages={canManageProfileSurfaces} profiles={profiles} />
      <ClarificationModal requests={modals.clarifications} onResolved={clarification.resolve} onLater={clarification.later} profiles={profiles} />
      {notificationsPresence.mounted && <NotificationsModal
        open={!notificationsPresence.closing}
        onClose={onCloseNotifications}
        connections={hostConnections.connections}
        activeConnectionId={hostConnections.active_id}
        selectedId={notificationsTarget?.id}
        selectedProfile={notificationsTarget?.profile}
        selectedConnectionId={notificationsTarget?.connectionId}
        onOpenChat={(profile, sessionId, connId) => {
          if (!panelsMayLeave()) return;
          if (viewRef.current?.kind === "settings" && hasDirtySettings()) {
            window.notify?.(SETTINGS_DIRTY);
            return;
          }
          if (connId && connId !== hostConnections.active_id) onSetHostConnection(connId);
          setView({ kind: "profile", profile, sessionId: sessionId || null });
        }}
        onOpenJob={canManageProfileSurfaces ? (profile, jobId) => {
          if (!panelsMayLeave()) return;
          if (activeProfileName !== profile) {
            if (viewRef.current?.kind === "settings" && hasDirtySettings()) {
              window.notify?.(SETTINGS_DIRTY);
              return;
            }
            const target = profiles.find((p) => p.name === profile);
            setView(target ? profileLandingView(target) : { kind: "profile", profile, sessionId: null });
          }
          setScheduleJob({ id: jobId });
          setBrowse("schedule");
        } : null}
        onSendToChat={(profile, connId, attachment) => {
          if (!panelsMayLeave()) return;
          if (viewRef.current?.kind === "settings" && hasDirtySettings()) {
            window.notify?.(SETTINGS_DIRTY);
            return;
          }
          setPendingAttachment({ profile, connectionId: connId ?? null, attachment, consumed: false });
          if (connId && connId !== hostConnections.active_id) onSetHostConnection(connId);
          detachNewChatTurns(connId ?? hostConnections.active_id ?? null, profile);
          setRewriteDraft(null);
          setView({ kind: "profile", profile, sessionId: null });
        }}
      />}
    </div>
  );
}
