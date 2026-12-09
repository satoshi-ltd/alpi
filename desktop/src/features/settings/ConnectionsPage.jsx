import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { BRAND_INK } from "../../../../common/shapes.mjs";
import Button from "../../primitives/Button.jsx";
import ConfirmDelete, { ConfirmDeleteAction } from "../../primitives/ConfirmDelete.jsx";
import Field from "../../primitives/Field.jsx";
import Modal from "../../primitives/Modal.jsx";
import SelectField from "../../primitives/SelectField.jsx";
import LoadFailed from "../../primitives/LoadFailed.jsx";
import { SkeletonRows } from "../../primitives/Skeleton.jsx";
import {
  ArrowLeftIcon,
  Checkbox,
  Chip,
  CopyIcon,
  Fold,
  DialogFooter,
  EditIcon,
  Icon,
  IconBtn,
  Mono,
  PauseIcon,
  PlayIcon,
  SearchIcon,
  SettingsHero,
  Tip,
  TrashIcon,
} from "../../primitives/index.js";
import { useNotify } from "../../primitives/Notification.jsx";
import Usage from "./Usage.jsx";
import { PairDeviceModal } from "./fields/devices.jsx";
import { toUsageDays } from "../../hooks/useUsage.js";
import { copyText } from "../../lib/clipboard.js";
import { pairingDisplayStatus, pairingExpiryText } from "../../lib/pairing-expiry.js";
import { profileLabel } from "../../lib/profile-display.js";
import { nameVars } from "../../lib/nameVars.js";
import { ALL_PROFILES, accessSpoken, connectionAccess } from "../../../../common/connectionAccess.mjs";
import useExit from "../../hooks/useExit.js";
import styles from "./ConnectionsPage.module.css";
import { EMPTY } from "../../../../common/emptyCopy.mjs";
import { connectionEnd, endChoices, shortDate, supportsConnectionEnd } from "../../../../common/connectionEnd.mjs";
import { toastFailed } from "../../../../common/toastSpec.mjs";


export function deviceCount(row) {
  const n = row?.devices?.length || 0;
  return `${n} device${n === 1 ? "" : "s"}`;
}

export function ConnectionAccess({ row, profiles, ground = "bgPane" }) {
  const access = connectionAccess(row, profiles);
  if (access.all) return <span className={styles.accessAll}>{ALL_PROFILES}</span>;
  return (
    <span className={styles.access} role="group" aria-label={accessSpoken(access, profileLabel)}>
      {access.shown.map((entry) => (entry.known ? (
        <span key={entry.name} className={styles.accessProfile} style={nameVars(entry.accent, ground) ?? undefined}>
          <Fold shape={entry.shape} color={entry.accent} size="inline" still />
          <span className={styles.accessName}>{profileLabel(entry.name)}</span>
        </span>
      ) : entry.known === null ? (
        <span key={entry.name} className={styles.metaRest}>{profileLabel(entry.name)}</span>
      ) : (
        <span key={entry.name} className={styles.accessGone} title="No longer on this daemon">{profileLabel(entry.name)}</span>
      )))}
      {access.more.length > 0 && (
        <span className={styles.accessMore} title={access.more.map(profileLabel).join(", ")}>+{access.more.length}</span>
      )}
    </span>
  );
}

function since(value) {
  if (!value) return "never";
  const seconds = Math.max(0, Math.floor(Date.now() / 1000 - value));
  if (seconds < 60) return "now";
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`;
  return `${Math.floor(seconds / 86400)}d ago`;
}

function usd(value) {
  return `$${Number(value || 0).toFixed(2)}`;
}

function pairingLink(payload, endpointUrl = payload?.url) {
  const credential = payload?.pairing_token || payload?.token;
  if (!endpointUrl || !credential) return "";
  const query = new URLSearchParams({
    url: endpointUrl,
    name: payload.pairing_name || payload.label || "Alpi",
    ...(payload.pairing_token ? { pairing_token: credential } : { token: credential }),
    ...(payload.connection_id ? { connection_id: payload.connection_id } : {}),
  });
  return `alpi://device?${query.toString()}`;
}

export default function ConnectionsPage({
  profiles = [],
  activeConnection,
  onBack,
}) {
  const notify = useNotify();
  const connectionArg = activeConnection?.id ? { connectionId: activeConnection.id } : {};
  const [data, setData] = useState(null);
  const [openId, setOpenId] = useState(null);
  const [creating, setCreating] = useState(false);
  const creation = useExit(creating);
  const [pairing, setPairing] = useState(null);
  const [editTarget, setEditTarget] = useState(null);
  const [disableTarget, setDisableTarget] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [showActivity, setShowActivity] = useState(false);
  const [query, setQuery] = useState("");
  const [loadError, setLoadError] = useState(null);
  const dataRef = useRef(data);
  dataRef.current = data;
  const notifyRef = useRef(notify);
  notifyRef.current = notify;

  const reloadSeqRef = useRef(0);
  const reload = useCallback(async () => {
    const seq = ++reloadSeqRef.current;
    try {
      const next = await invoke("connections_summary", connectionArg);
      if (seq !== reloadSeqRef.current) return;
      setData(next || { connections: [], totals: {} });
      setLoadError(null);
    } catch (error) {
      if (seq !== reloadSeqRef.current) return;
      setLoadError(String(error));
      if (dataRef.current) notifyRef.current(toastFailed("Couldn’t refresh the connections", error));
    }
  }, [activeConnection?.id]);

  useEffect(() => {
    setData(null);
    reload();
  }, [reload]);

  const rows = data?.connections || [];
  const supportsEnd = supportsConnectionEnd(rows);
  const totals = data?.totals || {};
  const defaultProfile = profiles.find((profile) => profile.name === "default") || null;
  const heroTitle = profileLabel("default");
  const heroAccent = defaultProfile?.accent || BRAND_INK.light;
  const visibleRows = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return rows
      .filter((row) => {
        if (!needle) return true;
        return [
          row.id === "host" ? "Local host" : row.label,
          row.role,
          row.status,
          ...(row.devices || []).flatMap((device) => [
            device.name,
            device.client,
            device.app_version,
            device.token_id,
          ]),
        ].filter(Boolean).join(" ").toLowerCase().includes(needle);
      })
      .sort((left, right) => {
        if (left.id === "host") return -1;
        if (right.id === "host") return 1;
        return Number(right.last_seen || 0) - Number(left.last_seen || 0)
          || String(left.label || "").localeCompare(String(right.label || ""));
      });
  }, [query, rows]);
  const searching = query.trim() !== "";

  async function setStatus(row, status) {
    try {
      await invoke("connections_set_status", {
        targetId: row.id,
        status,
        ...connectionArg,
      });
      await reload();
    } catch (error) {
      notify(toastFailed("Couldn’t change the connection", error));
    }
  }

  async function remove() {
    if (!deleteTarget) return;
    try {
      await invoke("connections_delete", { targetId: deleteTarget.id, ...connectionArg });
      setDeleteTarget(null);
      setOpenId(null);
      await reload();
    } catch (error) {
      notify(toastFailed("Couldn’t delete the connection", error));
    }
  }

  return (
    <main className={styles.page}>
      <SettingsHero
        kind="connections"
        id={showActivity ? "Audit log" : heroTitle}
        accent={heroAccent}
        meta={showActivity ? <span>Administrative changes only · messages are never recorded here</span> : null}
        actions={(
          <>
            {showActivity ? (
              <Button icon={<ArrowLeftIcon />} onClick={() => setShowActivity(false)}>Connections</Button>
            ) : (
              <>
                <Tip text="Refresh" side="r">
                  <IconBtn onClick={reload} aria-label="Refresh connections"><Icon name="refresh" /></IconBtn>
                </Tip>
                <Button icon={<Icon name="history" />} onClick={() => setShowActivity(true)}>Audit log</Button>
                <Button icon={<Icon name="plus" />} onClick={() => setCreating(true)}>New connection</Button>
              </>
            )}
            <Tip text="Back to settings" side="r">
              <IconBtn onClick={onBack} aria-label="Back to settings"><ArrowLeftIcon /></IconBtn>
            </Tip>
          </>
        )}
      />

      <div className={styles.body}>
        {showActivity ? (
          <AuditActivity
            sourceConnectionId={activeConnection?.id || null}
            connections={rows}
          />
        ) : (
          <div className={styles.table}>
          {data && rows.length > 0 && (
            <div className={styles.tableToolbar}>
              <label className={styles.search}>
                <SearchIcon />
                <input
                  type="search"
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                  placeholder="Search connections…"
                  aria-label="Search connections"
                />
              </label>
              <span className={styles.count}>
                {searching ? `${visibleRows.length} of ${rows.length}` : `${totals.paired || 0} paired · ${totals.connected || 0} connected`}
              </span>
            </div>
          )}
          {!data && !loadError && <SkeletonRows count={3} label="Loading connections" />}
          {!data && loadError && (
            <div className={styles.empty}><LoadFailed inline label="connections" onRetry={reload} /></div>
          )}
          {data && rows.every((row) => row.id === "host") && (
            <div className={styles.empty}>{EMPTY.connections.title}. {EMPTY.connections.hint}</div>
          )}
          {data && visibleRows.length > 0 && (
            <div className={styles.tableHead} aria-hidden>
              <span>Connection</span>
              <span>Last seen</span>
              <span>Sessions</span>
              <span>14-day spend</span>
            </div>
          )}
          {visibleRows.map((row) => {
            const expanded = openId === row.id;
            const manageable = row.id !== "host";
            const end = row.id === "host" ? null : connectionEnd(row.expires_at, Date.now(), row.expired);
            return (
              <div
                key={row.id}
                className={`${styles.group} ${expanded ? styles.activeGroup : ""} ${openId && !expanded ? styles.mutedGroup : ""}`}
              >
                <div className={`${styles.row} ${manageable ? styles.manageableRow : ""} ${row.status === "disabled" || end?.ended ? styles.disabledRow : ""}`}>
                  <button
                    type="button"
                    className={styles.rowToggle}
                    aria-expanded={expanded}
                    onClick={() => setOpenId(expanded ? null : row.id)}
                  >
                    <span className={styles.identity}>
                      <strong>{row.id === "host" ? "Local host" : row.label}</strong>
                      {row.id === "host" ? (
                        <Mono>host.sock</Mono>
                      ) : (
                        <span className={styles.identityMeta}>
                          <ConnectionAccess row={row} profiles={profiles.length ? profiles : null} ground={expanded ? "card" : "bgPane"} />
                          <span className={styles.metaRest}>{row.role} · {deviceCount(row)}</span>
                          {end && <span className={end.tone === "warning" ? styles.endWarning : styles.metaRest} data-end={end.tone}>{end.text}</span>}
                          {row.status === "disabled" && <Chip size="sm" state="off">disabled</Chip>}
                        </span>
                      )}
                    </span>
                    <span className={styles.metric}>{since(row.last_seen)}</span>
                    <span className={styles.metric}>{row.sessions || 0}</span>
                    <span className={`${styles.metric} ${styles.spend}`}>{usd(row.cost_14d)}</span>
                  </button>
                  {manageable && (
                    <div className={styles.rowActions}>
                      <IconBtn tip="Edit connection" tipSide="up" onClick={() => setEditTarget(row)}>
                        <EditIcon />
                      </IconBtn>
                      {row.status === "active" ? (
                        <span className={styles.confirmAction}>
                          <IconBtn
                            tip="Disable connection"
                            tipSide="up"
                            onClick={() => setDisableTarget(row)}
                          >
                            <PauseIcon />
                          </IconBtn>
                          <ConfirmDelete
                            open={disableTarget?.id === row.id}
                            title={`Disable ${row.label}?`}
                            consequence={`Its ${row.devices?.length || 0} linked devices will go offline. Sessions and usage remain.`}
                            confirmLabel="Disable connection"
                            onClose={() => setDisableTarget(null)}
                            onConfirm={() => setStatus(row, "disabled")}
                          />
                        </span>
                      ) : (
                        <IconBtn
                          tip="Enable connection"
                          tipSide="up"
                          onClick={() => setStatus(row, "active")}
                        >
                          <PlayIcon />
                        </IconBtn>
                      )}
                      <IconBtn
                        tip="Delete connection"
                        tipSide="up"
                        className={styles.dangerAction}
                        onClick={() => setDeleteTarget(row)}
                      >
                        <TrashIcon />
                      </IconBtn>
                    </div>
                  )}
                </div>
                {expanded && (
                  <ConnectionDetail
                    row={row}
                    connectionArg={connectionArg}
                    onChanged={reload}
                    onPair={setPairing}
                  />
                )}
              </div>
            );
          })}
          {data && !searching && visibleRows.length > 0 && (
            <div className={styles.totalRow}>
              <span>Total</span>
              <span />
              <span className={styles.metric}>{visibleRows.reduce((sum, row) => sum + Number(row.sessions || 0), 0)}</span>
              <span className={styles.metric}>{usd(visibleRows.reduce((sum, row) => sum + Number(row.cost_14d || 0), 0))}</span>
            </div>
          )}
          {data && rows.length > 0 && visibleRows.length === 0 && (
            <div className={styles.empty}>No connections match this search.</div>
          )}
          </div>
        )}
      </div>

      {creation.mounted && (
        <PairDeviceModal
          open={!creation.closing}
          supportsEnd={supportsEnd}
          connectionId={activeConnection?.id || null}
          onClose={() => setCreating(false)}
          onPaired={() => {
            setCreating(false);
            reload();
          }}
        />
      )}
      {pairing && (
        <PairingModal
          payload={pairing}
          connectionArg={connectionArg}
          onClose={() => { setPairing(null); reload(); }}
        />
      )}
      {editTarget && (
        <EditConnectionModal
          row={editTarget}
          supportsEnd={supportsEnd}
          profiles={profiles}
          connectionArg={connectionArg}
          onClose={() => setEditTarget(null)}
          onSaved={() => {
            setEditTarget(null);
            reload();
          }}
        />
      )}
      {deleteTarget && (
        <ConfirmDelete
          open
          title={`Delete connection ${deleteTarget.label}?`}
          consequence="Every linked device loses access. Sessions and usage remain attributed to this connection."
          typeToConfirm={deleteTarget.label}
          confirmLabel="Delete connection"
          onClose={() => setDeleteTarget(null)}
          onConfirm={remove}
        />
      )}
    </main>
  );
}


const AUDIT_ACTIONS = {
  "host.connections.create": "Created connection",
  "host.connections.add_device": "Created device pairing",
  "host.connections.exchange_pairing": "Paired device",
  "host.connections.cancel_pairing": "Cancelled pairing",
  "host.connections.update": "Updated connection",
  "host.connections.set_status": "Changed connection status",
  "host.connections.delete": "Deleted connection",
  "host.connections.revoke_device": "Revoked device",
  "host.config.set_field": "Changed profile setting",
  "host.config.unset_field": "Removed profile setting",
  "host.profile.create": "Created profile",
  "host.profile.delete": "Deleted profile",
  "host.providers.set_key": "Changed provider credential",
  "host.providers.unset_key": "Removed provider credential",
  "host.network.set_advertised": "Changed client access",
  "host.network.restart_host_server": "Restarted host listener",
  "host.daemon.restart": "Restarted daemon",
  "host.daemon.update": "Updated Alpi",
};

function auditAction(method) {
  if (AUDIT_ACTIONS[method]) return AUDIT_ACTIONS[method];
  return String(method || "Administrative action")
    .replace(/^host\./, "")
    .replaceAll("_", " ")
    .replaceAll(".", " · ");
}

function auditActor(entry) {
  if (entry.connection_id === "host") return "Local host";
  const label = entry.device_name
    || entry.connection_label
    || entry.device_id
    || entry.connection_id
    || "Unauthenticated";
  if (String(label).trim().toLowerCase() === "local host") {
    return entry.device_id || entry.connection_id || "Remote device";
  }
  return label;
}

function auditActorMeta(entry) {
  const trust = [entry.source || "unknown", entry.role || "unauthenticated"].join(" · ");
  const identity = [entry.connection_id, entry.device_id].filter(Boolean).join(" / ");
  return [trust, identity].filter(Boolean).join(" · ");
}

function auditTarget(entry) {
  const target = entry.target && typeof entry.target === "object" ? entry.target : {};
  const parts = [
    entry.target_device_name || target.device_id,
    entry.target_connection_label || target.connection_id,
    target.profile ? `@${profileLabel(target.profile)}` : "",
    target.name,
    target.id,
    target.key,
    target.peer_id,
    target.wg_id,
    target.job_id,
    target.request_id,
    target.pipeline,
    target.choice,
    target.status,
  ];
  return [...new Set(parts.filter(Boolean))].join(" · ") || "—";
}

function auditTime(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value || "");
  return date.toLocaleString([], {
    year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit",
  });
}

function AuditActivity({ sourceConnectionId, connections }) {
  const notify = useNotify();
  const [entries, setEntries] = useState([]);
  const [cursor, setCursor] = useState("");
  const [connectionFilter, setConnectionFilter] = useState("");
  const [deviceFilter, setDeviceFilter] = useState("");
  const [resultFilter, setResultFilter] = useState("");
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);

  const devices = useMemo(() => connections.flatMap((connection) => (
    (connection.devices || []).map((device) => ({
      id: device.id,
      label: device.name || device.id,
      connectionId: connection.id,
      connectionLabel: connection.label || connection.id,
    }))
  )), [connections]);

  const load = useCallback(async (nextCursor = "", append = false) => {
    setLoading(true);
    try {
      const data = await invoke("audit_list", {
        sourceConnectionId,
        targetConnectionId: connectionFilter || null,
        deviceId: deviceFilter || null,
        result: resultFilter || null,
        cursor: nextCursor || null,
        limit: 100,
      });
      const nextEntries = data?.entries || [];
      setEntries((current) => append ? [...current, ...nextEntries] : nextEntries);
      setCursor(data?.next_cursor || "");
    } catch (error) {
      notify(toastFailed("Couldn’t load the activity", error));
    } finally {
      setLoading(false);
    }
  }, [connectionFilter, deviceFilter, notify, resultFilter, sourceConnectionId]);

  useEffect(() => { load(); }, [load]);

  const visibleEntries = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return entries;
    return entries.filter((entry) => [
      auditActor(entry), auditAction(entry.method), auditTarget(entry), entry.method, entry.result,
    ].join(" ").toLowerCase().includes(needle));
  }, [entries, query]);

  return (
    <div className={styles.audit}>
      <div className={styles.auditToolbar}>
        <label className={styles.search}>
          <SearchIcon />
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search activity…"
            aria-label="Search activity"
          />
        </label>
        <SelectField
          aria-label="Filter activity by connection"
          value={connectionFilter}
          onChange={setConnectionFilter}
          fullWidth
          options={[
            { value: "", label: "All connections" },
            ...connections.filter((row) => row.id !== "host").map((row) => ({ value: row.id, label: row.label || row.id })),
          ]}
        />
        <SelectField
          aria-label="Filter activity by device"
          value={deviceFilter}
          onChange={setDeviceFilter}
          fullWidth
          options={[
            { value: "", label: "All devices" },
            ...devices.map((device) => ({ value: device.id, label: `${device.label} · ${device.connectionLabel}` })),
          ]}
        />
        <SelectField
          aria-label="Filter activity by result"
          value={resultFilter}
          onChange={setResultFilter}
          fullWidth
          options={[
            { value: "", label: "Every result" },
            { value: "success", label: "Success" },
            { value: "denied", label: "Denied" },
            { value: "error", label: "Error" },
          ]}
        />
        <IconBtn tip="Refresh activity" tipSide="up" onClick={() => load()}>
          <Icon name="refresh" />
        </IconBtn>
      </div>

      {visibleEntries.length > 0 && (
        <>
          <div className={styles.auditHead} aria-hidden>
            <span>When</span><span>Actor</span><span>Action</span><span>Target</span><span>Result</span>
          </div>
          <div className={styles.auditRows}>
            {visibleEntries.map((entry) => (
              <div key={entry.id} className={styles.auditRow}>
                <span className={styles.auditWhen}>{auditTime(entry.timestamp)}</span>
                <span className={styles.auditIdentity}>
                  <strong>{auditActor(entry)}</strong>
                  <small>{auditActorMeta(entry)}</small>
                </span>
                <span className={styles.auditIdentity}>
                  <strong>{auditAction(entry.method)}</strong>
                  <small>{entry.method}</small>
                </span>
                <span className={styles.auditTarget}>{auditTarget(entry)}</span>
                <Chip
                  size="sm"
                  state={entry.result === "success" ? "on" : entry.result === "denied" ? "warn" : "error"}
                >
                  {entry.result}
                </Chip>
              </div>
            ))}
          </div>
        </>
      )}
      {!loading && entries.length === 0 && (
        <div className={styles.empty}>No administrative activity matches these filters.</div>
      )}
      {!loading && entries.length > 0 && visibleEntries.length === 0 && (
        <div className={styles.empty}>No loaded activity matches this search.</div>
      )}
      {loading && entries.length === 0 && <SkeletonRows count={4} mark={false} label="Loading activity" />}
      {cursor && (
        <div className={styles.auditMore}>
          <Button loading={loading} onClick={() => load(cursor, true)}>Load older</Button>
        </div>
      )}
    </div>
  );
}


function ConnectionDetail({
  row, connectionArg, onChanged, onPair,
}) {
  const notify = useNotify();

  const [provisioner, setProvisioner] = useState(false);

  async function addDevice() {
    try {
      const payload = await invoke("connections_add_device", {
        targetId: row.id,
        provisioner,
        ...connectionArg,
      });
      setProvisioner(false);
      onPair(payload);
    } catch (error) {
      notify(toastFailed("Couldn’t create the pairing link", error));
    }
  }

  async function revoke(device) {
    try {
      await invoke("connections_revoke_device", {
        targetId: row.id,
        deviceId: device.id,
        ...connectionArg,
      });
      onChanged();
    } catch (error) {
      notify(toastFailed("Couldn’t revoke the device", error));
    }
  }

  return (
    <div className={styles.detail}>
      <section className={styles.usageSection}>
        <h2 className={styles.sectionLabel}>Usage <span>last 14 days</span></h2>
        <Usage days={toUsageDays(row.usage_days)} accent="var(--accent)" />
      </section>

      {row.id !== "host" && (
        <section className={styles.devicesSection}>
          <div className={styles.sectionHead}>
            <h2>Devices</h2>
            <span className={`row row-gap ${styles.addDevice}`}>
              <label className={styles.provisioner}>
                <input type="checkbox" checked={provisioner} onChange={(event) => setProvisioner(event.target.checked)} />
                <Checkbox on={provisioner} /> may add and revoke devices
              </label>
              <Button size="sm" icon={<Icon name="plus" />} onClick={addDevice}>Add device</Button>
            </span>
          </div>
          <div className={styles.devices}>
            {(row.devices || []).map((device) => (
              <div key={device.id} className={styles.deviceRow}>
                <span><strong>{device.name || "Unnamed device"}</strong><small>{device.client} · {device.app_version || "version unknown"}</small></span>
                <span>
                  <span className={styles.deviceSeen}>{since(device.last_seen)}</span>
                  <ConfirmDeleteAction
                    label="Revoke"
                    title={`Revoke ${device.name || "device"}?`}
                    consequence="This device loses access immediately. Other devices on the connection keep working."
                    confirmLabel="Revoke device"
                    onConfirm={() => revoke(device)}
                  />
                </span>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}


function EditConnectionModal({ row, profiles, connectionArg, onClose, onSaved, supportsEnd = false }) {
  const notify = useNotify();
  const [label, setLabel] = useState(row.label || "");
  const [role, setRole] = useState(row.role || "member");
  const [scope, setScope] = useState(row.profile_scope || []);
  const [allProfiles, setAllProfiles] = useState(!(row.profile_scope || []).length);
  const [sessionScope, setSessionScope] = useState(row.session_scope === "device" ? "device" : "connection");
  const [endChoice, setEndChoice] = useState(row.expires_at ? "keep" : "never");
  const ends = useMemo(() => endChoices(), []);
  const currentEnd = connectionEnd(row.expires_at, Date.now(), row.expired);
  const [busy, setBusy] = useState(false);

  async function save() {
    if (!label.trim() || busy || (role !== "admin" && !allProfiles && !scope.length)) return;
    setBusy(true);
    let updated = false;
    try {
      await invoke("connections_update", {
        targetId: row.id,
        label: label.trim(),
        role,
        profiles: role === "admin" || allProfiles ? [] : scope,
        sessionScope,
        ...connectionArg,
      });
      updated = true;
      const endChanged = supportsEnd && endChoice !== "keep" && !(endChoice === "never" && !row.expires_at);
      if (endChanged) {
        await invoke("connections_set_end", {
          targetId: row.id,
          expiresAt: endChoice === "never" ? null : ends.find((c) => c.value === endChoice)?.expiresAt,
          ...connectionArg,
        });
      }
      notify({ title: "Connection updated", kind: "success" });
      onSaved();
    } catch (error) {
      notify(toastFailed(updated ? "Saved, but couldn’t change the end" : "Couldn’t update the connection", error));
      if (updated) onSaved();
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title="Edit connection" onClose={onClose} width="var(--modal-md)">
      <div className={styles.modalFields}>
        <label className={styles.manageField}>
          <span className={styles.fieldLabel}>Label</span>
          <Field autoFocus value={label} onChange={(event) => setLabel(event.target.value)} aria-label="Connection label" />
        </label>
        <div className={styles.manageField}>
          <span className={styles.fieldLabel}>Role</span>
          <SelectField
            aria-label="Role"
            value={role}
            onChange={setRole}
            fullWidth
            portal
            options={[{ value: "member", label: "Member" }, { value: "admin", label: "Admin" }]}
          />
          {role === "admin" && (
            <span className={styles.roleNote} data-role-note="" role="status">
              Admin has full control of the computer alpi runs on: it can add MCP servers and approve commands. Pair only your own devices as admin.
            </span>
          )}
        </div>
        <div className={styles.manageField}>
          <span className={styles.fieldLabel}>Sessions</span>
          <SelectField
            aria-label="Session scope"
            value={sessionScope}
            onChange={setSessionScope}
            fullWidth
            portal
            options={[
              { value: "connection", label: "Shared across its devices" },
              { value: "device", label: "Private to each device" },
            ]}
          />
        </div>
        {supportsEnd && (
          <div className={styles.manageField}>
            <span className={styles.fieldLabel}>Access ends</span>
            <SelectField
              aria-label="Access ends"
              value={endChoice}
              onChange={setEndChoice}
              fullWidth
              portal
              options={[
                ...(row.expires_at ? [{ value: "keep", label: `Keep ${shortDate(row.expires_at)}`, caption: currentEnd?.text }] : []),
                ...ends.map((c) => ({ value: c.value, label: c.label, caption: c.value === "never" ? "" : c.detail })),
              ]}
            />
            <span className={styles.roleNote} data-end-note="">
              {currentEnd?.ended
                ? "Choose a new end or Never to bring every device back, without pairing again."
                : "Every device of this connection stops working at the end of that day; sessions and spend stay."}
            </span>
          </div>
        )}
        {role !== "admin" && (
          <div className={styles.manageField}>
            <span className={styles.fieldLabel}>Profiles access</span>
            <div className={styles.profiles}>
              <label>
                <input type="checkbox" checked={allProfiles} onChange={(event) => setAllProfiles(event.target.checked)} />
                <Checkbox on={allProfiles} /> All profiles
              </label>
              {!allProfiles && profiles.map((profile) => (
                <label key={profile.name}>
                  <input type="checkbox" checked={scope.includes(profile.name)} onChange={() => setScope((current) => current.includes(profile.name) ? current.filter((name) => name !== profile.name) : [...current, profile.name])} />
                  <Checkbox on={scope.includes(profile.name)} />@{profileLabel(profile.name)}
                </label>
              ))}
            </div>
          </div>
        )}
      </div>
      <DialogFooter
        onCancel={onClose}
        primaryLabel="Save changes"
        primaryDisabled={!label.trim() || (role !== "admin" && !allProfiles && !scope.length)}
        primaryLoading={busy}
        onPrimary={save}
      />
    </Modal>
  );
}


function PairingModal({ payload, connectionArg, onClose }) {
  const notify = useNotify();
  const [qr, setQr] = useState("");
  const [status, setStatus] = useState(
    payload.pairing_token ? (payload.pairing_status || "pending") : "consumed",
  );
  const [clock, setClock] = useState(Date.now());
  const endpoints = payload.endpoints?.length
    ? payload.endpoints
    : [{ url: payload.url || `ws://${payload.host}:${payload.port}`, label: "Direct" }];
  const [endpointUrl, setEndpointUrl] = useState(payload.url || endpoints[0].url);
  const link = useMemo(() => pairingLink(payload, endpointUrl), [payload, endpointUrl]);

  useEffect(() => {
    let cancelled = false;
    import("qrcode").then(({ default: QRCode }) => QRCode.toString(link, {
      type: "svg", margin: 1, errorCorrectionLevel: "L",
    })).then((svg) => { if (!cancelled) setQr(svg); });
    return () => { cancelled = true; };
  }, [link]);

  useEffect(() => {
    if (status !== "pending" || !payload.pairing_id) return undefined;
    const timer = setInterval(() => {
      invoke("connections_pairing_status", {
        targetId: payload.connection_id,
        pairingId: payload.pairing_id,
        ...connectionArg,
      }).then((next) => setStatus(next?.status || "pending")).catch(() => {});
    }, 1000);
    return () => clearInterval(timer);
  }, [connectionArg, payload.connection_id, payload.pairing_id, status]);

  useEffect(() => {
    if (!payload.expires_at) return undefined;
    const timer = setInterval(() => setClock(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [payload.expires_at]);

  const displayStatus = pairingDisplayStatus(status, payload.expires_at, clock);

  async function close() {
    if (status === "pending" && payload.pairing_id) {
      await invoke("connections_cancel_pairing", {
        targetId: payload.connection_id,
        pairingId: payload.pairing_id,
        ...connectionArg,
      }).catch(() => {});
    }
    onClose();
  }

  async function copy() {
    const ok = await copyText(link);
    notify(ok ? { title: "Pairing link copied", kind: "success" } : { title: "Couldn’t copy", kind: "danger" });
  }

  return (
    <Modal title={`Pair a device with ${payload.label}`} onClose={close} closeOnBackdrop={status !== "pending"} width="var(--modal-md)">
      <div className={styles.pairing}>
        <div className={styles.qr} dangerouslySetInnerHTML={{ __html: qr }} />
        <div>
          {endpoints.length > 1 && (
            <SelectField
              aria-label="Pairing route"
              value={endpointUrl}
              onChange={setEndpointUrl}
              fullWidth
              portal
              options={endpoints.map((endpoint) => ({ value: endpoint.url, label: endpoint.url }))}
            />
          )}
          <Mono>{endpointUrl}</Mono><p>Scan from desktop or mobile. Pairing: {pairingExpiryText(payload.expires_at, status, clock)}.{payload.provisioner ? " This device may add and revoke its siblings." : ""}</p>
          <Chip state={displayStatus === "consumed" ? "on" : displayStatus === "pending" ? "warn" : "off"}>{displayStatus}</Chip>
        </div>
      </div>
      <div className={styles.link}><Mono>{link}</Mono><Button icon={<CopyIcon />} onClick={copy} title="Copy pairing link" /></div>
      <DialogFooter onCancel={close} cancelLabel="Done" />
    </Modal>
  );
}
