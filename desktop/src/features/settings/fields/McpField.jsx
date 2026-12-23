import { useEffect, useId, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import Button from "../../../primitives/Button.jsx";
import { PlusIcon } from "../../../primitives/icons.jsx";
import Eyebrow from "../../../primitives/Eyebrow.jsx";
import Chip from "../../../primitives/Chip.jsx";
import Modal from "../../../primitives/Modal.jsx";
import Textarea from "../../../primitives/Textarea.jsx";
import { useNotify } from "../../../primitives/Notification.jsx";
import { Row } from "../primitives.jsx";
import Field from "../../../primitives/Field.jsx";
import { ConfirmDeleteAction, DialogFooter } from "../../../primitives/index.js";
import styles from "../Settings.module.css";
import { EMPTY, emptyLine } from "../../../../../common/emptyCopy.mjs";
import { toastFailed } from "../../../../../common/toastSpec.mjs";
import { mcpAddedToast } from "../../../../../common/mcpAdd.mjs";

export function McpField({ profile, connectionId, onSaved }) {
  const [adding, setAdding] = useState(false);
  const [viewing, setViewing] = useState(null);
  const mcps = profile.mcps ?? [];

  return (
    <Row label="MCP servers" keywords="mcps tools">
      <span className={styles.chipRow}>
        {mcps.length === 0 && <span className={styles.muted}>{emptyLine("mcp")}</span>}
        {mcps.map((m) => (
          <Chip
            key={m.name}
            state="on"
            onClick={() => setViewing(m.name)}
          >
            {m.name}
          </Chip>
        ))}
        <Button size="sm" icon={<PlusIcon />} onClick={() => setAdding(true)}>Add MCP</Button>
      </span>
      {adding && (
        <McpAddModal
          profile={profile}
          connectionId={connectionId}
          existingNames={mcps.map((m) => m.name)}
          onClose={() => setAdding(false)}
          onSaved={async () => { await onSaved?.(); setAdding(false); }}
        />
      )}
      {viewing && (
        <McpDetailModal
          profile={profile}
          connectionId={connectionId}
          mcp={mcps.find((m) => m.name === viewing)}
          onClose={() => setViewing(null)}
          onRemoved={async () => { await onSaved?.(); setViewing(null); }}
        />
      )}
    </Row>
  );
}

function McpDetailModal({ profile, connectionId, mcp, onClose, onRemoved }) {
  const notify = useNotify();
  const [busy, setBusy] = useState(false);
  const [tools, setTools] = useState(null);
  const [toolsError, setToolsError] = useState(null);

  useEffect(() => {
    if (!mcp) return undefined;
    let cancelled = false;
    setTools(null);
    setToolsError(null);
    invoke("profile_mcp_tools", { profile: profile.name, name: mcp.name, connectionId })
      .then((res) => { if (!cancelled) setTools(Array.isArray(res) ? res : []); })
      .catch((e) => { if (!cancelled) { setToolsError(String(e)); setTools([]); } });
    return () => { cancelled = true; };
  }, [profile.name, mcp?.name, connectionId]);

  if (!mcp) return null;

  async function remove() {
    setBusy(true);
    try {
      await invoke("mcp_remove", { profile: profile.name, name: mcp.name, connectionId });
      notify({ title: "MCP server removed", hint: mcp.name, kind: "success" });
      onRemoved();
    } catch (e) {
      notify(toastFailed("Couldn’t remove the MCP server", e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title={`MCP · ${mcp.name}`} onClose={onClose} closeButton>
      <div className={styles.field}>
        <Eyebrow as="label">Command</Eyebrow>
        <span className={styles.mono}>{mcp.command || "No command"}</span>
      </div>
      <div className={styles.field}>
        <Eyebrow as="label">Args</Eyebrow>
        <span className={styles.mono}>
          {(mcp.args ?? []).length === 0
            ? EMPTY.mcpArgs.title
            : (mcp.args ?? []).join(" ")}
        </span>
      </div>
      <div className={styles.field}>
        <Eyebrow as="label">Env</Eyebrow>
        <span className={styles.inlineRow}>
          {(mcp.env_keys ?? []).length === 0 ? (
            <span className={styles.muted}>{EMPTY.mcpEnv.title}</span>
          ) : (
            (mcp.env_keys ?? []).map((k) => (
              <Chip key={k} size="sm" state="on">{k}</Chip>
            ))
          )}
        </span>
      </div>
      <div className={styles.field}>
        <Eyebrow as="label">
          Tools{Array.isArray(tools) && tools.length ? ` · ${tools.length}` : ""}
        </Eyebrow>
        {tools === null ? (
          <span className={styles.muted}>handshaking with server…</span>
        ) : toolsError ? (
          <span role="alert" className={styles.error}>{toolsError}</span>
        ) : tools.length === 0 ? (
          <span className={styles.muted}>{EMPTY.mcpTools.title}</span>
        ) : (
          <div className={styles.mcpToolList}>
            {tools.map((t) => (
              <div key={t.name} className={styles.mcpTool}>
                <span className={styles.mono}>{t.name}</span>
                {t.description ? (
                  <span className={styles.mcpToolDesc}>{t.description}</span>
                ) : null}
              </div>
            ))}
          </div>
        )}
      </div>
      <div className={styles.muted} style={{ fontSize: "var(--text-meta)" }}>
        To edit, remove and add again. Env values are never read back from disk.
      </div>
      <DialogFooter
        leading={(
          <ConfirmDeleteAction
            label="Remove"
            title={`Remove MCP @${mcp.name}?`}
            consequence="The server is unregistered from this profile. Env values cannot be read back from disk afterwards."
            confirmLabel="Remove"
            loading={busy}
            onConfirm={remove}
          />
        )}
      />
    </Modal>
  );
}

function McpAddModal({ profile, connectionId, existingNames, onClose, onSaved }) {
  const nameErrorId = useId();
  const notify = useNotify();
  const [name, setName] = useState("");
  const [command, setCommand] = useState("");
  const [args, setArgs] = useState("");
  const [envText, setEnvText] = useState("");
  const [busy, setBusy] = useState(false);

  const trimmed = name.trim();
  const validName = trimmed !== "" && /^[a-z0-9_-]+$/.test(trimmed);
  const duplicate = existingNames.includes(trimmed);
  const validCommand = command.trim() !== "";
  const canSubmit = validName && validCommand && !duplicate && !busy;

  async function save() {
    if (!canSubmit) return;
    setBusy(true);
    try {
      const envPairs = envText
        .split("\n")
        .map((l) => l.trim())
        .filter((l) => l && l.includes("="));
      const added = await invoke("mcp_add", {
        profile: profile.name,
        connectionId,
        name: trimmed,
        command: command.trim(),
        args: args.trim(),
        env: envPairs,
      });
      notify(mcpAddedToast(trimmed, added));
      onSaved();
    } catch (e) {
      notify(toastFailed("Couldn’t add the MCP server", e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title="Add MCP server" onClose={onClose} closeOnBackdrop={!busy && ![name, command, args, envText].some((v) => v.trim())}>
      <div className={styles.muted} style={{ marginBottom: "var(--sp-8)" }}>
        Example — GitHub MCP: command <code>npx</code>, args{" "}
        <code>-y @modelcontextprotocol/server-github</code>, env{" "}
        <code>GITHUB_TOKEN=ghp_…</code>.
      </div>
      <div className={styles.field}>
        <Eyebrow as="label">Name</Eyebrow>
        <Field
          className={`${styles.input} ${styles.inputFull}`}
          value={name}
          onChange={(e) => setName(e.target.value.toLowerCase())}
          placeholder="github · notion · linear"
          aria-invalid={duplicate ? true : undefined}
          aria-describedby={duplicate ? nameErrorId : undefined}
          spellCheck={false}
          autoFocus
        />
        {duplicate && (
          <span id={nameErrorId} className={styles.error} style={{ marginTop: "var(--sp-8)" }}>
            @{trimmed} already exists
          </span>
        )}
      </div>
      <div className={styles.field}>
        <Eyebrow as="label">Command</Eyebrow>
        <Field
          className={`${styles.input} ${styles.inputFull}`}
          value={command}
          onChange={(e) => setCommand(e.target.value)}
          placeholder="npx · uvx · python · /path/to/server"
          spellCheck={false}
        />
      </div>
      <div className={styles.field}>
        <Eyebrow as="label">Args</Eyebrow>
        <Field
          className={`${styles.input} ${styles.inputFull}`}
          value={args}
          onChange={(e) => setArgs(e.target.value)}
          placeholder="space-separated · use quotes for grouping"
          spellCheck={false}
        />
      </div>
      <div className={styles.field}>
        <Eyebrow as="label">Env (KEY=VALUE per line)</Eyebrow>
        <Textarea
          className={`${styles.textarea} ${styles.inputFull}`}
          rows={3}
          value={envText}
          onChange={(e) => setEnvText(e.target.value)}
          placeholder={"GITHUB_TOKEN=ghp_xxx\nFOO=bar"}
          spellCheck={false}
        />
      </div>
      <DialogFooter
        onCancel={onClose}
        primaryLabel="Add"
        primaryDisabled={!canSubmit}
        primaryLoading={busy}
        onPrimary={save}
      />
    </Modal>
  );
}
