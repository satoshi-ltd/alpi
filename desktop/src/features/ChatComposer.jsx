import { platformKeys } from "../lib/platform.js";
import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import AttachmentChips from "../primitives/AttachmentChips.jsx";
import { PlusIcon } from "../primitives/icons.jsx";
import ModelPicker from "./ModelPicker.jsx";
import { NO_MICROPHONE, NO_SPEECH, useDictation } from "./dictation/useDictation.js";
import Composer from "../primitives/Composer.jsx";
import { IconBtn } from "../primitives/index.js";
import { useNotify } from "../primitives/Notification.jsx";
import { FIELD_KEYS } from "./settings/util.js";
import { profileLabel } from "../lib/profile-display.js";
import { attachmentMimeFor } from "../lib/fileKind.js";
import { clearDraft, getDraft, setDraft } from "../lib/drafts.js";
// Shares ChatPane's stylesheet on purpose — the composer renders inside the pane and reuses its class vocabulary.
import styles from "../pages/ChatPane.module.css";
import { effortLevels } from "../../../common/reasoningEfforts.mjs";
import { composerLightMode } from "../../../common/composerLight.mjs";
import { toastFailed } from "../../../common/toastSpec.mjs";

function ChatComposer({
  profiles,
  activeProfile,
  availableModels = [],
  onConfigureProfile,
  onSend,
  onCancel,
  stopping = false,
  disabled,
  daemonOffline = false,
  paused = false,
  modelOverride,
  onModelChange,
  rewriteDraft,
  onRewriteDraftApplied,
  pendingAttachment,
  onPendingAttachmentApplied,
  minHeight = null,
  connectionId = null,
  onProfileSaved = null,
  canManageProfileSurfaces = true,
  markState = null,
}) {
  const notify = useNotify();
  const draftKey = activeProfile
    ? `chat|${activeProfile.pubkey_b64 || activeProfile.name}`
    : null;
  const [text, setText] = useState(() => getDraft(draftKey));
  const draftKeyRef = useRef(draftKey);
  const textRef = useRef(text);
  textRef.current = text;
  useEffect(() => {
    if (draftKeyRef.current === draftKey) return;
    draftKeyRef.current = draftKey;
    setText(getDraft(draftKey));
  }, [draftKey]);
  const updateText = useCallback((next) => {
    setText(next);
    setDraft(draftKeyRef.current, next);
  }, []);
  const dictation = useDictation({
    profile: activeProfile?.name ?? null,
    connectionId,
    onText: (heard) => updateText(textRef.current.trim() ? `${textRef.current.replace(/\s+$/, "")} ${heard}` : heard),
    onError: (e) => notify(
      e === NO_SPEECH ? { title: NO_SPEECH, kind: "info" }
        : e === NO_MICROPHONE ? { title: NO_MICROPHONE, hint: "Allow it in your system’s privacy settings", kind: "danger" }
          : toastFailed("Couldn’t transcribe", e)),
  });
  const savedEffort = activeProfile?.model_reasoning_effort ?? "";
  const [effort, setEffort] = useState(savedEffort);
  useEffect(() => {
    setEffort(savedEffort);
  }, [activeProfile?.name, savedEffort]);
  const changeEffort = useCallback((value) => {
    const previous = effort;
    setEffort(value);
    invoke("set_config_field", {
      profile: activeProfile.name,
      key: FIELD_KEYS.reasoningEffort,
      value,
      connectionId: connectionId ?? null,
    }).then(() => {
      onProfileSaved?.();
    }).catch((e) => {
      setEffort(previous);
      notify(toastFailed("Couldn’t change the reasoning effort", e));
    });
  }, [effort, activeProfile?.name, connectionId, notify, onProfileSaved]);
  const [baseMentions, setBaseMentions] = useState([]);
  const [probeWantedFor, setProbeWantedFor] = useState(null);
  const [peersOf, setPeersOf] = useState(null);
  const [attachments, setAttachments] = useState([]);

  const addPaths = useCallback(async (paths) => {
    if (!paths?.length) return;
    let metas = [];
    try {
      metas = await invoke("attachment_meta", { paths });
    } catch {
      return;
    }
    setAttachments((prev) => {
      const seen = new Set(prev.map((a) => a.path));
      const rejected = [];
      const add = [];
      for (const m of metas) {
        if (!m || seen.has(m.path)) continue;
        const mime = attachmentMimeFor(m.name);
        if (!mime) {
          rejected.push(m.name);
          continue;
        }
        add.push({ path: m.path, name: m.name, size: m.size, mime });
      }
      if (rejected.length) {
        notify({ title: "Can’t attach that file type", hint: rejected.join(", "), kind: "danger" });
      }
      return [...prev, ...add];
    });
  }, [notify]);

  // Native (Tauri) file drop anywhere on the window adds to the composer.
  useEffect(() => {
    let unlisten;
    (async () => {
      try {
        const { getCurrentWebview } = await import("@tauri-apps/api/webview");
        unlisten = await getCurrentWebview().onDragDropEvent((e) => {
          if (e.payload?.type === "drop" && Array.isArray(e.payload.paths)) {
            addPaths(e.payload.paths);
          }
        });
      } catch {
        // not in a tauri webview (e.g. tests) — no drag-drop
      }
    })();
    return () => { try { unlisten?.(); } catch {} };
  }, [addPaths]);
  useEffect(() => {
    if (!rewriteDraft?.text || rewriteDraft.consumed) return;
    updateText(rewriteDraft.text);
    onRewriteDraftApplied?.();
  }, [rewriteDraft, onRewriteDraftApplied, updateText]);
  useEffect(() => {
    const att = pendingAttachment?.attachment;
    if (!att || pendingAttachment.consumed) return;
    if (pendingAttachment.profile && pendingAttachment.profile !== activeProfile?.name) return;
    if (pendingAttachment.connectionId && connectionId && pendingAttachment.connectionId !== connectionId) return;
    setAttachments((prev) => (prev.some((a) => a.path === att.path) ? prev : [...prev, att]));
    onPendingAttachmentApplied?.();
  }, [pendingAttachment, onPendingAttachmentApplied, activeProfile?.name, connectionId]);
  const scope = `${connectionId ?? "local"}\n${activeProfile?.name ?? ""}`;
  useEffect(() => {
    if (!activeProfile?.name) {
      setBaseMentions([]);
      return;
    }
    let cancelled = false;
    setProbeWantedFor(null);
    setPeersOf(null);
    invoke("read_file", {
      profile: activeProfile.name,
      relPath: "alp/peers.yaml",
      ...(connectionId ? { connectionId } : {}),
    })
      .then((text) => {
        if (cancelled) return;
        const parsed = parsePeerMentions(text);
        if (parsed.length === 0) {
          setBaseMentions([]);
          return;
        }
        setBaseMentions(parsed.map((m) => ({ ...m, status: "?" })));
        setPeersOf(scope);
      })
      .catch(() => !cancelled && setBaseMentions([]));
    return () => {
      cancelled = true;
    };
  }, [activeProfile?.name, connectionId]);

  const peerIds = baseMentions.map((m) => m.id).join("\n");
  useEffect(() => {
    if (!canManageProfileSurfaces) {
      setBaseMentions((prev) => (prev.some((m) => m.status !== "?") ? prev.map((m) => ({ ...m, status: "?" })) : prev));
      return undefined;
    }
    if (probeWantedFor !== scope || peersOf !== scope || !peerIds || !activeProfile?.name) return undefined;
    let cancelled = false;
    Promise.resolve(invoke("probe_peers", { profile: activeProfile.name, ids: peerIds.split("\n") }))
      .then((probes) => {
        if (cancelled) return;
        const statusById = {};
        for (const r of probes ?? []) statusById[r.id] = r.status;
        setBaseMentions((prev) => prev.map((m) => ({ ...m, status: statusById[m.id] ?? "?" })));
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [probeWantedFor, peersOf, scope, peerIds, canManageProfileSurfaces, activeProfile?.name]);
  const onMentionsOpen = useCallback(() => setProbeWantedFor(scope), [scope]);

  const mentions = useMemo(
    () =>
      baseMentions.map((m) => {
        const profile = profiles.find((p) => p.name === m.id);
        return { ...m, accent: profile?.accent ?? null, shape: profile?.shape };
      }),
    [baseMentions, profiles],
  );

  const hasText = text.trim().length > 0;
  const canSend = (hasText || attachments.length > 0) && !!activeProfile && !daemonOffline && !paused;

  async function trySend() {
    if (!canSend) return;
    const payload = text.trim();
    const atts = attachments;
    const sentKey = draftKeyRef.current;
    setText("");
    clearDraft(draftKeyRef.current);
    setAttachments([]);
    let sent;
    try {
      sent = await onSend?.(payload, modelOverride ?? null, {
        attachments: atts.map((a) => ({ path: a.path, name: a.name, mime: a.mime, size: a.size })),
      });
    } catch {
      sent = false;
    }
    if (sent === false) {
      if (draftKeyRef.current !== sentKey) {
        {
          const other = getDraft(sentKey);
          setDraft(sentKey, other ? `${payload}\n\n${other}` : payload);
        }
        return;
      }
      const current = textRef.current;
      updateText(current ? `${payload}\n\n${current}` : payload);
      setAttachments((now) => [...atts, ...now]);
    }
  }

  const reason = daemonOffline ? "Daemon offline — sending paused" : null;
  const placeholder = paused
    ? "Paused — resume to chat"
    : activeProfile?.name
      ? `Message ${profileLabel(activeProfile.name)}…`
      : "Send a message…";
  const sendTitle = daemonOffline
    ? "Daemon offline"
    : paused
      ? "Profile is paused"
      : `Send (${platformKeys("⌘↵")})`;

  return (
    <Composer
      value={text}
      onChange={updateText}
      dictation={dictation}
      light={composerLightMode({ markState, listening: dictation?.state === "listening", disabled: paused || daemonOffline || !activeProfile?.model })}
      onSubmit={trySend}
      onCancel={onCancel}
      stopping={stopping}
      canSend={canSend}
      disabled={paused}
      focusOnOpen={activeProfile?.name ?? null}
      minHeight={minHeight}
      accent={activeProfile?.accent ?? null}
      placeholder={placeholder}
      sendTitle={sendTitle}
      reason={reason}
      disabledTitle="Type a message"
      mentions={mentions}
      mentionsAtStart
      onMentionsOpen={onMentionsOpen}
      topBar={
        attachments.length > 0 ? (
          <AttachmentChips
            items={attachments}
            onRemove={(i) => setAttachments((p) => p.filter((_, j) => j !== i))}
          />
        ) : null
      }
      leading={
        <IconBtn
            size="md"
            aria-label="Attach files"
            tip={mentions ? "Attach files · start with @ to ask a peer" : "Attach files"}
            disabled={disabled || daemonOffline}
            onClick={async () => {
              try {
                const paths = await invoke("pick_files");
                await addPaths(paths);
              } catch (e) {
                notify(toastFailed("Couldn’t attach the files", e));
              }
            }}
          >
            <PlusIcon size="md" />
          </IconBtn>
      }
      leftActions={
        <>
          {activeProfile && canManageProfileSurfaces && (
            <ModelPicker
              profile={activeProfile.name}
              models={availableModels}
              defaultModel={activeProfile.model ?? null}
              value={modelOverride}
              onChange={onModelChange}
              onSetDefault={onConfigureProfile ? () => onConfigureProfile(activeProfile) : null}
              accent={activeProfile.accent ?? null}
              effort={effort}
              effortSupported={(id) => !!activeProfile.model_reasoning_supported && (!activeProfile.model || id === activeProfile.model)}
              effortLevels={effortLevels(activeProfile)}
              onEffortChange={changeEffort}
            />
          )}
        </>
      }
    />
  );
}


function parsePeerMentions(text) {
  if (!text) return [];
  const out = [];
  let cur = null;
  for (const raw of text.split("\n")) {
    if (raw.startsWith("- id:")) {
      if (cur && cur.id) out.push(cur);
      cur = { id: raw.slice("- id:".length).trim().replace(/^['"]|['"]$/g, "") };
    } else if (cur && raw.startsWith("  ")) {
      const trimmed = raw.trim();
      const i = trimmed.indexOf(":");
      if (i > 0) {
        const k = trimmed.slice(0, i).trim();
        const v = trimmed
          .slice(i + 1)
          .trim()
          .replace(/^['"]|['"]$/g, "");
        if (k === "alias") cur.hint = v;
        if (k === "address" && !cur.hint) cur.hint = v;
      }
    }
  }
  if (cur && cur.id) out.push(cur);
  return out;
}

export default memo(ChatComposer);
