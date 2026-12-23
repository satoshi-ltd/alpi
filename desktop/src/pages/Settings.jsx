import { useEffect, useMemo } from "react";
import ProfileDetail from "../features/settings/ProfileDetail.jsx";
import WorkgroupDetail from "../features/settings/WorkgroupDetail.jsx";
import { BusyMark } from "../primitives/Busy.jsx";
import { useBusyVisible } from "../lib/useBusyVisible.js";
import ConnectionsPage from "../features/settings/ConnectionsPage.jsx";
import styles from "../features/settings/Settings.module.css";

export function canOpenConnections(activeConnection, profileName) {
  return profileName === "default" && (
    activeConnection?.kind === "local" || activeConnection?.role === "admin"
  );
}

export default function Settings({
  profiles,
  workgroups = [],
  target,
  activeConnection,
  connectionSyncing = false,
  refreshTick = 0,
  pinned,
  onSelectTarget,
  onReplaceTarget,
  onRefresh,
  onDeleteProfile,
  onOpenChat,
  onOpenConnections,
  onOpenPanel = null,
  onCloseConnections,
}) {
  const setTarget = onSelectTarget ?? (() => {});
  const replaceTarget = onReplaceTarget ?? setTarget;
  const canManageConnections = (
    activeConnection?.kind === "local" || activeConnection?.role === "admin"
  );

  const selectedProfile = useMemo(() => {
    if (target?.kind !== "profile") return null;
    return profiles.find((p) => p.name === target.id) ?? null;
  }, [profiles, target]);

  const selectedWorkgroup = useMemo(() => {
    if (target?.kind !== "workgroup") return null;
    return workgroups.find((w) => w.id === target.id) ?? null;
  }, [workgroups, target]);

  const nothingYet = !selectedProfile && !selectedWorkgroup && target?.kind !== "connections";
  const fetching = nothingYet && connectionSyncing && !!target?.id;
  const waiting = useBusyVisible(fetching, `${target?.kind ?? ""}:${target?.id ?? ""}`);

  // Default the first time settings opens with no target.
  useEffect(() => {
    if (!target || (target.kind === "profile" && !target.id)) {
      const first = profiles[0]?.name ?? null;
      if (first) replaceTarget({ kind: "profile", id: first });
    }
  }, [profiles, target, replaceTarget]);

  return (
    <div className={styles.wrap}>
      {waiting && (
        <div className={styles.empty}>
          <BusyMark label="Fetching latest settings" />
        </div>
      )}
      {!waiting && selectedProfile && (
        <ProfileDetail
          key={`${activeConnection?.id ?? "local"}:${selectedProfile.name}`}
          profile={selectedProfile}
          profiles={profiles}
          pinnedProfiles={pinned?.profiles}
          activeConnection={activeConnection}
          connectionSyncing={connectionSyncing}
          intent={target?.kind === "profile" ? target.intent : undefined}
          refreshTick={refreshTick}
          onSaved={onRefresh}
          onDelete={onDeleteProfile}
          onNavigate={setTarget}
          onOpenChat={onOpenChat}
          onOpenPanel={onOpenPanel}
          onOpenConnections={
            canOpenConnections(activeConnection, selectedProfile.name)
              ? onOpenConnections
              : undefined
          }
        />
      )}
      {!waiting && selectedWorkgroup && (
        <WorkgroupDetail
          key={`${activeConnection?.id ?? "local"}:${selectedWorkgroup.id}:${refreshTick}`}
          workgroup={selectedWorkgroup}
          intent={target?.kind === "workgroup" ? target.intent : undefined}
          profiles={profiles}
          connectionId={activeConnection?.id ?? null}
          connectionSyncing={connectionSyncing}
          onSaved={onRefresh}
          onGone={() => {
            const first = profiles[0]?.name ?? null;
            replaceTarget(first ? { kind: "profile", id: first } : null);
          }}
          onOpenChat={onOpenChat}
          onNavigate={setTarget}
        />
      )}
      {target?.kind === "connections" && canManageConnections && (
        <ConnectionsPage
          profiles={profiles}
          activeConnection={activeConnection}
          onBack={onCloseConnections}
        />
      )}
      {target?.kind === "connections" && !canManageConnections && (
        <div className={styles.empty}>Admin access required</div>
      )}
      {!waiting && nothingYet && (
        <div className={styles.empty}>{fetching ? null : "No selection"}</div>
      )}
    </div>
  );
}
