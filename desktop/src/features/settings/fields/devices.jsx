import { defaultAsTwin } from "../../../lib/brandMark.js";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { profileLabel } from "../../../lib/profile-display.js";
import { invoke } from "@tauri-apps/api/core";
import Button from "../../../primitives/Button.jsx";
import Eyebrow from "../../../primitives/Eyebrow.jsx";
import Chip from "../../../primitives/Chip.jsx";
import Dropdown from "../../../primitives/Dropdown.jsx";
import SelectField from "../../../primitives/SelectField.jsx";
import Modal from "../../../primitives/Modal.jsx";
import Skeleton from "../../../primitives/Skeleton.jsx";
import { useSkeleton } from "../../../hooks/useSkeleton.js";
import { CopyIcon, PlusIcon } from "../../../primitives/icons.jsx";
import { Checkbox, Fold, Radio } from "../../../primitives/index.js";
import Tip from "../../../primitives/Tip.jsx";
import useAutoPosition from "../../../primitives/useAutoPosition.js";
import { useNotify } from "../../../primitives/Notification.jsx";
import { useDismissOnOutside } from "../../../hooks/useDismissOnOutside.js";
import { Row } from "../primitives.jsx";
import Field from "../../../primitives/Field.jsx";
import { ConfirmDelete, DialogFooter } from "../../../primitives/index.js";
import { formatLastSeen } from "../util.js";
import styles from "../Settings.module.css";
import { copyText } from "../../../lib/clipboard.js";
import { pairingDisplayStatus, pairingExpiryText } from "../../../lib/pairing-expiry.js";
import { EMPTY, emptyLine } from "../../../../../common/emptyCopy.mjs";
import { isComposing } from "../../../lib/composition.js";
import useExit from "../../../hooks/useExit.js";
import { menuMotion } from "../../../lib/menuMotion.js";
import { toastFailed } from "../../../../../common/toastSpec.mjs";
import { endChoices } from "../../../../../common/connectionEnd.mjs";

function cacheKey(connectionId) {
  return connectionId || "local";
}

const _devicesCache = new Map();

export function _clearDevicesCache() {
  _devicesCache.clear();
}

export function DevicesField({
  connectionId = null,
  role = null,
  onLoadingChange = null,
}) {
  const notify = useNotify();
  const key = cacheKey(connectionId);
  const [devices, setDevices] = useState(() => _devicesCache.get(key) ?? null);
  const showSkeleton = useSkeleton(devices === null);
  const [adding, setAdding] = useState(false);
  const pairing = useExit(adding);
  const [selectedTokenId, setSelectedTokenId] = useState(null);
  const [revokeTarget, setRevokeTarget] = useState(null);
  const detailAnchorRef = useRef(null);
  const requestRef = useRef(0);
  const canManage = role === "admin" || role == null;
  const connectionArg = useMemo(
    () => (connectionId ? { connectionId } : {}),
    [connectionId],
  );

  const reload = useCallback(async () => {
    const requestId = ++requestRef.current;
    onLoadingChange?.(true);
    try {
      const list = await invoke("devices_list", connectionArg);
      if (requestRef.current !== requestId) return;
      const next = Array.isArray(list) ? list : [];
      _devicesCache.set(key, next);
      setDevices(next);
    } catch (e) {
      if (requestRef.current !== requestId) return;
      setDevices(_devicesCache.get(key) ?? []);
      notify(toastFailed("Couldn’t load the devices", e));
    } finally {
      if (requestRef.current === requestId) onLoadingChange?.(false);
    }
  }, [connectionArg, key, notify, onLoadingChange]);

  useEffect(() => {
    setDevices(_devicesCache.get(key) ?? null);
    setAdding(false);
    setSelectedTokenId(null);
    setRevokeTarget(null);
    reload();
    return () => {
      requestRef.current += 1;
      onLoadingChange?.(false);
    };
  }, [key, reload, onLoadingChange]);

  async function revoke(tokenId) {
    try {
      await invoke("devices_revoke", { tokenId, ...connectionArg });
      notify({ title: "Device revoked", kind: "success" });
      setSelectedTokenId(null);
      await reload();
    } catch (e) {
      notify(toastFailed("Couldn’t revoke the device", e));
    }
  }

  async function rename(tokenId, label) {
    try {
      await invoke("devices_rename", { tokenId, label, ...connectionArg });
      await reload();
    } catch (e) {
      notify(toastFailed("Couldn’t rename the device", e));
    }
  }

  if (devices === null || showSkeleton) {
    return (
      <Row label="Paired">
        {showSkeleton ? <Skeleton width="112px" height="22px" radius="var(--r-pill)" delay={0} /> : null}
      </Row>
    );
  }

  const selected = selectedTokenId
    ? devices.find((d) => d.token_id === selectedTokenId)
    : null;
  const activeCount = devices.filter((d) => {
    if (!d.last_seen) return false;
    return Date.now() / 1000 - d.last_seen < 86400;
  }).length;

  return (
    <Row label="Paired">
      <span className={styles.inlineRow}>
        {devices.length === 0 ? (
          <span className={styles.muted}>{emptyLine("devices")}</span>
        ) : (
          <span ref={detailAnchorRef} className={styles.popoverAnchor}>
            <Dropdown
              trigger={{
                label:
                  devices.length === 1
                    ? `1 device · ${activeCount} active`
                    : `${devices.length} devices · ${activeCount} active`,
              }}
              direction="down"
              align="left"
              width={320}
              variant="field"
            >
              {({ close }) => (
                <>
                  {devices.map((d) => (
                    <Dropdown.Row
                      key={d.token_id}
                      onClick={() => { close?.(); setSelectedTokenId(d.token_id); }}
                      caption={`…${d.token_id}`}
                      trailing={
                        <Chip size="sm">{formatLastSeen(d.last_seen)}</Chip>
                      }
                    >
                      {d.label || "(unnamed)"}
                    </Dropdown.Row>
                  ))}
                </>
              )}
            </Dropdown>
            {selected && (
              <DeviceDetailPopover
                device={selected}
                canManage={canManage}
                anchorRef={detailAnchorRef}
                onClose={() => setSelectedTokenId(null)}
                onRename={(label) => rename(selected.token_id, label)}
                onRequestRevoke={() => {
                  setRevokeTarget(selected);
                  setSelectedTokenId(null);
                }}
                onPromote={async () => {
                  try {
                    await invoke("devices_promote", { tokenId: selected.token_id, ...connectionArg });
                    notify({ title: "Device is now an admin", kind: "success" });
                    setSelectedTokenId(null);
                    await reload();
                  } catch (e) {
                    notify(toastFailed("Couldn’t make the device an admin", e));
                  }
                }}
                onDemote={async () => {
                  try {
                    await invoke("devices_demote", { tokenId: selected.token_id, ...connectionArg });
                    notify({ title: "Device is now a member", kind: "success" });
                    setSelectedTokenId(null);
                    await reload();
                  } catch (e) {
                    notify(toastFailed("Couldn’t make the device a member", e));
                  }
                }}
              />
            )}
          </span>
        )}
        {canManage ? (
          <Button size="sm" icon={<PlusIcon />} onClick={() => setAdding(true)}>Add device</Button>
        ) : (
          <span className={styles.muted}>member device — admin-only</span>
        )}
      </span>
      {pairing.mounted && (
        <PairDeviceModal
          open={!pairing.closing}
          connectionId={connectionId}
          onClose={() => setAdding(false)}
          onPaired={() => { setAdding(false); reload(); }}
        />
      )}
      {revokeTarget && (
        <ConfirmDelete
          open
          onClose={() => setRevokeTarget(null)}
          onConfirm={() => revoke(revokeTarget.token_id)}
          title={`Revoke device ${revokeTarget.label || revokeTarget.token_id}?`}
          consequence={
            <>
              This invalidates the device's pairing token. The device loses
              access immediately and the user must re-pair from scratch. This
              action <strong>cannot be undone</strong>.
            </>
          }
          typeToConfirm={revokeTarget.label || revokeTarget.token_id}
          confirmLabel="Revoke device"
        />
      )}
    </Row>
  );
}

function DeviceDetailPopover({
  device,
  canManage,
  anchorRef,
  onClose,
  onRename,
  onRequestRevoke,
  onPromote,
  onDemote,
}) {
  const popoverRef = useRef(null);
  const [label, setLabel] = useState(device.label ?? "");
  const [busy, setBusy] = useState(false);
  const role = device.role ?? "member";
  const pos = useAutoPosition({
    open: true,
    anchorRef,
    popoverRef,
    direction: "down",
    align: "left",
  });
  useDismissOnOutside({ open: true, onClose, wrapRef: popoverRef });

  const dirty = label.trim() !== (device.label ?? "").trim();

  return (
    <div
      ref={popoverRef}
      className={`${pos.ready ? "anim-menu " : ""}${styles.popover}`}
      style={{
        ...menuMotion(pos.direction, pos.align),
        minWidth: 320,
        maxWidth: pos.maxWidth ?? undefined,
        position: "fixed",
        top: pos.top,
        left: pos.left,
        right: "auto",
        bottom: "auto",
        visibility: pos.ready ? "visible" : "hidden",
      }}
    >
      <div className={styles.field}>
        <Eyebrow as="label">Label</Eyebrow>
        <Field
          className={`${styles.input} ${styles.inputFull}`}
          type="text"
          value={label}
          onChange={(e) => setLabel(e.target.value)}
          spellCheck={false}
          disabled={busy}
        />
      </div>
      <div className={styles.field}>
        <Eyebrow as="label">Role</Eyebrow>
        <span>
          <Chip size="sm">{role}</Chip>
          {canManage && (
            <Button
              variant="ghost"
              size="sm"
              disabled={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  if (role === "admin") await onDemote?.();
                  else await onPromote?.();
                } finally { setBusy(false); }
              }}
            >
              {role === "admin" ? "Demote to member" : "Promote to admin"}
            </Button>
          )}
        </span>
      </div>
      <div className={styles.field}>
        <Eyebrow as="label">Token ID</Eyebrow>
        <span className={styles.mono}>…{device.token_id}</span>
      </div>
      <div className={styles.field}>
        <Eyebrow as="label">Last seen</Eyebrow>
        <span>{formatLastSeen(device.last_seen)}</span>
      </div>
      <DialogFooter
        leading={(
          <button
            type="button"
            className="alink danger"
            onClick={onRequestRevoke}
            disabled={busy || !canManage}
          >
            Revoke device…
          </button>
        )}
        onCancel={onClose}
        primaryLabel={dirty ? "Save" : undefined}
        primaryLoading={busy}
        onPrimary={async () => {
          setBusy(true);
          try { await onRename(label.trim()); onClose(); }
          finally { setBusy(false); }
        }}
      />
    </div>
  );
}

export function PairDeviceModal({ open, connectionId, onClose, onPaired, supportsEnd = false }) {
  const notify = useNotify();
  const connectionArg = useMemo(
    () => (connectionId ? { connectionId } : {}),
    [connectionId],
  );
  const [label, setLabel] = useState("");
  const [payload, setPayload] = useState(null);
  const [endpointUrl, setEndpointUrl] = useState("");
  const [qrSvg, setQrSvg] = useState("");
  const [warn, setWarn] = useState(null);
  const [busy, setBusy] = useState(false);
  const [grantAdmin, setGrantAdmin] = useState(false);
  const [sessionScope, setSessionScope] = useState("connection");
  const [endChoice, setEndChoice] = useState("never");
  const ends = useMemo(() => endChoices(), [open]);
  const [profiles, setProfiles] = useState([]);
  const [scope, setScope] = useState([]);
  const [scopeMode, setScopeMode] = useState("all");
  const [scopeQuery, setScopeQuery] = useState("");
  const generatedRef = useRef(false);
  const pendingPairingRef = useRef(null);
  const pairedRef = useRef(false);
  const [pairingStatus, setPairingStatus] = useState("pending");
  const [pairingClock, setPairingClock] = useState(Date.now());

  useEffect(() => {
    invoke("profile_summaries", connectionArg)
      .then((rows) => setProfiles(
        Array.isArray(rows)
          ? rows.filter((r) => r && r.name).map(defaultAsTwin("var(--accent)")).map((r) => ({
              name: r.name,
              accent: r.accent || null,
              shape: r.shape,
            }))
          : [],
      ))
      .catch(() => setProfiles([]));
  }, [connectionArg]);

  const filteredProfiles = useMemo(() => {
    const q = scopeQuery.trim().toLowerCase();
    if (!q) return profiles;
    return profiles.filter((p) => p.name.toLowerCase().includes(q));
  }, [profiles, scopeQuery]);

  function toggleScope(name) {
    setScope((curr) =>
      curr.includes(name) ? curr.filter((x) => x !== name) : [...curr, name],
    );
  }

  function selectMode(mode) {
    setScopeMode(mode);
    if (mode === "all") setScope([]);
  }

  const effectiveScope = scopeMode === "restrict" ? scope : [];
  const scopeTriggerLabel = scopeMode === "all"
    ? "All profiles"
    : `Restrict · ${scope.length} of ${profiles.length}`;

  useEffect(() => {
    if (grantAdmin) {
      setScopeMode("all");
      setScope([]);
      setScopeQuery("");
    }
  }, [grantAdmin]);

  useEffect(() => () => {
    const pending = pendingPairingRef.current;
    if (pending && !pairedRef.current) {
      if (pending.tokenId) {
        invoke("devices_revoke", { tokenId: pending.tokenId, ...connectionArg }).catch(() => {});
      } else {
        invoke("connections_cancel_pairing", {
          targetId: pending.connectionId,
          pairingId: pending.pairingId,
          ...connectionArg,
        }).catch(() => {});
      }
    }
  }, [connectionArg]);

  useEffect(() => {
    if (!payload || pairingStatus !== "pending") return undefined;
    const timer = setInterval(() => {
      invoke("connections_pairing_status", {
        targetId: payload.connection_id,
        pairingId: payload.pairing_id,
        ...connectionArg,
      }).then((next) => setPairingStatus(next?.status || "pending")).catch(() => {});
    }, 1000);
    return () => clearInterval(timer);
  }, [connectionArg, pairingStatus, payload]);

  useEffect(() => {
    if (!payload?.expires_at) return undefined;
    const timer = setInterval(() => setPairingClock(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [payload?.expires_at]);

  const scopeValid = grantAdmin || scopeMode === "all" || scope.length > 0;
  const canGenerate = (
    label.trim().length > 0
    && !busy
    && scopeValid
    && !payload
  );

  async function generate() {
    if (!canGenerate || generatedRef.current) return;
    generatedRef.current = true;
    setBusy(true);
    try {
      const p = await invoke("devices_generate", {
        label: label.trim(),
        role: grantAdmin ? "admin" : "member",
        profiles: grantAdmin ? [] : (scopeMode === "restrict" ? scope : []),
        sessionScope,
        ...(supportsEnd && endChoice !== "never" ? { expiresAt: ends.find((c) => c.value === endChoice)?.expiresAt } : {}),
        ...connectionArg,
      });
      pendingPairingRef.current = p.pairing_id
        ? { connectionId: p.connection_id, pairingId: p.pairing_id }
        : p.token ? { tokenId: p.token.slice(-8) } : null;
      setPairingStatus(p.pairing_token ? (p.pairing_status || "pending") : "consumed");
      setPairingClock(Date.now());
      setPayload(p);
      setEndpointUrl(p?.url || p?.endpoints?.[0]?.url || (p?.host && p?.port ? `ws://${p.host}:${p.port}` : ""));
    } catch (e) {
      generatedRef.current = false;
      const msg = String(e);
      if (msg.includes("no-advertised-host")) {
        const hint = msg.split("—").slice(1).join("—").trim();
        setWarn(
          hint || (
            "Cannot pair — no private network address detected. " +
            "Connect the machine to a reachable private network or " +
            "set network.host in config.yaml."
          ),
        );
      } else {
        notify(toastFailed("Couldn’t create the pairing code", msg));
      }
    } finally {
      setBusy(false);
    }
  }

  const trimmed = label.trim();
  const ready = Boolean(endpointUrl);
  const displayPairingStatus = pairingDisplayStatus(
    pairingStatus, payload?.expires_at, pairingClock,
  );

  const desktopLink = useMemo(() => {
    if (!ready) return "";
    const params = new URLSearchParams({
      url: endpointUrl,
      name: trimmed || "device",
      ...(payload.pairing_token
        ? { pairing_token: payload.pairing_token }
        : { token: payload.token }),
      ...(payload.connection_id ? { connection_id: payload.connection_id } : {}),
    });
    return `alpi://device?${params.toString()}`;
  }, [ready, endpointUrl, payload, trimmed]);

  useEffect(() => {
    if (!ready || !trimmed) { setQrSvg(""); return; }
    let cancelled = false;
    const qrPayload = JSON.stringify({
      u: endpointUrl,
      n: trimmed,
      ...(payload.pairing_token ? { g: payload.pairing_token } : { t: payload.token }),
      ...(payload.connection_id ? { c: payload.connection_id } : {}),
    });
    import("qrcode").then(({ default: QRCode }) =>
      QRCode.toString(qrPayload, { type: "svg", margin: 1, errorCorrectionLevel: "L" })
    ).then((svg) => { if (!cancelled) setQrSvg(svg); })
     .catch((e) => notify(toastFailed("Couldn’t draw the QR code", e)));
    return () => { cancelled = true; };
  }, [ready, endpointUrl, payload, trimmed, notify]);

  async function copyLink() {
    if (await copyText(desktopLink)) notify({ title: "Pairing link copied", kind: "success" });
    else notify({ title: "Couldn’t copy", kind: "danger" });
  }

  async function pair() {
    if (!payload || busy || pairingStatus !== "consumed") return;
    pairedRef.current = true;
    notify({
    title: "Pairing code used",
    hint: "Check the client connected; otherwise create a new code",
    kind: "success",
  });
    onPaired?.();
  }

  async function cancel() {
    if (payload?.token && !payload?.pairing_id) {
      const tokenId = payload.token.slice(-8);
      try {
        const list = await invoke("devices_list", connectionArg);
        const row = (Array.isArray(list) ? list : [])
          .find((device) => device?.token_id === tokenId);
        if (row?.last_seen) {
          pairedRef.current = true;
          notify({ title: "Device paired", hint: row.label || trimmed, kind: "success" });
          onPaired?.();
          return;
        }
        await invoke("devices_revoke", { tokenId, ...connectionArg });
        pairedRef.current = true;
      } catch {
        // leave cleanup to the older daemon's normal token revocation path
      }
      onClose?.();
      return;
    }
    if (payload?.pairing_id && pairingStatus === "consumed") {
      pairedRef.current = true;
      notify({
      title: "Pairing code used",
      hint: "Check the client connected; otherwise create a new code",
      kind: "success",
    });
      onPaired?.();
      return;
    }
    if (payload?.pairing_id && pairingStatus === "pending") {
      try {
        await invoke("connections_cancel_pairing", {
          targetId: payload.connection_id,
          pairingId: payload.pairing_id,
          ...connectionArg,
        });
        pairedRef.current = true;
      } catch {
        // unmount cleanup retries cancellation
      }
    }
    if (pairingStatus !== "pending") pairedRef.current = true;
    onClose?.();
  }

  if (warn) {
    return (
      <Modal open={open} title="Pair a new device" onClose={onClose} width="var(--modal-md)">
        <div className={styles.warn}>{warn}</div>
        <DialogFooter onCancel={onClose} cancelLabel="Close" />
      </Modal>
    );
  }

  return (
    <Modal open={open} title="Pair a new device" onClose={cancel} closeOnBackdrop={!busy && !payload && !label.trim()} width="var(--modal-md)">
      <div className={styles.field}>
        <Eyebrow as="label">Label</Eyebrow>
        <Field
          className={`${styles.input} ${styles.inputFull}`}
          type="text"
          value={label}
          autoFocus
          onChange={(e) => setLabel(e.target.value)}
          onKeyDown={(e) => { if (!isComposing(e) && e.key === "Enter" && !payload) generate(); }}
          placeholder="MacBook Pro · Phone · …"
          spellCheck={false}
          disabled={busy || Boolean(payload)}
        />
      </div>

      <div className={styles.field}>
        <Eyebrow as="label">Sessions</Eyebrow>
        <SelectField
          aria-label="Session scope"
          value={sessionScope}
          onChange={setSessionScope}
          disabled={busy || Boolean(payload)}
          fullWidth
          portal
          options={[
            { value: "connection", label: "Shared across its devices" },
            { value: "device", label: "Private to each device" },
          ]}
        />
      </div>

      {supportsEnd && (
        <div className={styles.field}>
          <Eyebrow as="label">Access ends</Eyebrow>
          <SelectField
            aria-label="Access ends"
            value={endChoice}
            onChange={setEndChoice}
            disabled={busy || Boolean(payload)}
            fullWidth
            portal
            options={ends.map((c) => ({ value: c.value, label: c.label, caption: c.value === "never" ? "" : c.detail }))}
          />
          {endChoice !== "never" && (
            <span className={styles.fieldHint} data-end-hint="">
              Ends {ends.find((c) => c.value === endChoice)?.detail}: every device of this connection stops working at the end of that day. Sessions and spend stay; you can extend or remove it later.
              {grantAdmin ? " The local console still reaches the daemon." : ""}
            </span>
          )}
        </div>
      )}

      <label className={styles.adminBanner}>
        <input
          type="checkbox"
          className={styles.visuallyHidden}
          checked={grantAdmin}
          onChange={(e) => setGrantAdmin(e.target.checked)}
          disabled={busy || Boolean(payload)}
        />
        <Checkbox on={grantAdmin} />
        <span className={styles.adminBannerBody}>
          <span className={styles.adminBannerTitle}>
            Grant admin access
            <Tip
              side="up"
              text="Member can still chat and post to workgroups; only host setup is gated. Not a sandbox on the agent's tools."
            >
              <span className={styles.helpDot} aria-label="more info">?</span>
            </Tip>
          </span>
          <span className={styles.adminBannerCaption}>
            Full control of the computer alpi runs on: can add MCP servers and approve commands. Only your own devices.
          </span>
        </span>
      </label>

      {!grantAdmin && profiles.length > 0 && payload && (
        <div className={styles.field}>
          <Eyebrow as="label">Profiles access</Eyebrow>
          <div className={styles.lockedValue}>{scopeTriggerLabel}</div>
        </div>
      )}
      {!grantAdmin && profiles.length > 0 && !payload && (
        <div className={styles.field}>
          <Eyebrow as="label">Profiles access</Eyebrow>
          <Dropdown
            trigger={{ label: scopeTriggerLabel }}
            direction="down"
            align="left"
            variant="field"
            portal
            fullWidth
          >
            {() => (
              <>
                <Dropdown.Row
                  active={scopeMode === "all"}
                  leading={<Radio on={scopeMode === "all"} />}
                  trailing={
                    <span className={styles.muted}>
                      default · admin sees everything
                    </span>
                  }
                  onClick={() => selectMode("all")}
                >
                  All profiles
                </Dropdown.Row>
                <Dropdown.Row
                  active={scopeMode === "restrict"}
                  leading={<Radio on={scopeMode === "restrict"} />}
                  trailing={
                    <span className={styles.muted}>
                      pick specific profiles below
                    </span>
                  }
                  onClick={() => selectMode("restrict")}
                >
                  Restrict to…
                </Dropdown.Row>
                {scopeMode === "restrict" && (
                  <>
                    <div className={styles.scopeFilter}>
                      <Field
                        className={styles.input}
                        placeholder="filter…"
                        value={scopeQuery}
                        onChange={(e) => setScopeQuery(e.target.value)}
                      />
                    </div>
                    {filteredProfiles.map((p) => (
                      <Dropdown.Row
                        key={p.name}
                        leading={<Checkbox on={scope.includes(p.name)} />}
                        onClick={() => toggleScope(p.name)}
                      >
                        <span className={styles.scopeRowName}>
                          <Fold shape={p.shape} color={p.accent || "var(--accent)"} />
                          <span className={styles.mono}>@{profileLabel(p.name)}</span>
                        </span>
                      </Dropdown.Row>
                    ))}
                    {filteredProfiles.length === 0 && (
                      <Dropdown.Empty>{EMPTY.matches.title}</Dropdown.Empty>
                    )}
                  </>
                )}
              </>
            )}
          </Dropdown>
        </div>
      )}

      {payload && (
        <>
          <div className={`${styles.inlineRow} ${styles.devicePairBody}`}>
            <div className={styles.deviceQr}>
              {qrSvg ? <span dangerouslySetInnerHTML={{ __html: qrSvg }} /> : null}
            </div>
            <div className={styles.devicePairMeta}>
              <Eyebrow as="div">Host</Eyebrow>
              {(payload.endpoints?.length || 0) > 1 ? (
                <SelectField
                  aria-label="Pairing route"
                  value={endpointUrl}
                  onChange={setEndpointUrl}
                  fullWidth
                  portal
                  options={payload.endpoints.map((endpoint) => ({ value: endpoint.url, label: endpoint.url }))}
                />
              ) : (
                <div className={styles.mono}>
                  {ready ? endpointUrl : "…"}
                </div>
              )}
              <Eyebrow as="div" className={styles.devicePairMetaSpacer}>
                Pairing
              </Eyebrow>
              <div className={styles.mono}>
                {displayPairingStatus === "consumed"
                  ? "code used · verify the client connected"
                  : pairingExpiryText(payload.expires_at, pairingStatus, pairingClock)}
              </div>
              <div className={`${styles.muted} ${styles.devicePairMetaSpacer}`}>
                Scan with the Alpi app on the other device, or copy the link below.
              </div>
            </div>
          </div>

          <div className={`${styles.inlineRow} ${styles.inlineRowNoWrap} ${styles.linkPill}`}>
            <span
              className={`${styles.mono} ${styles.muted} ${styles.truncate} ${styles.flexFill}`}
            >
              {desktopLink}
            </span>
            <Button
              size="sm"
              icon={<CopyIcon />}
              onClick={copyLink}
              disabled={!desktopLink}
              title="Copy pairing link"
              tooltipAlign="end"
            />
          </div>
        </>
      )}

      {payload ? (
        <DialogFooter
          onCancel={cancel}
          primaryLabel={displayPairingStatus === "consumed"
            ? "Done"
            : displayPairingStatus === "expired" ? "Code expired" : "Waiting for device…"}
          primaryDisabled={!ready || displayPairingStatus !== "consumed"}
          primaryLoading={busy}
          onPrimary={pair}
        />
      ) : (
        <DialogFooter
          onCancel={cancel}
          primaryLabel="Generate pairing code"
          primaryDisabled={!canGenerate}
          primaryLoading={busy}
          onPrimary={generate}
        />
      )}
    </Modal>
  );
}
