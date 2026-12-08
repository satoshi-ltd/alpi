import { Fragment, useEffect, useMemo, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { Button, ConfirmDelete, Eyebrow } from "../primitives/index.js";
import { useNotify } from "../primitives/Notification.jsx";
import { subscribeDaemonEvent } from "../lib/daemon-bus.js";
import { toastFailed } from "../../../common/toastSpec.mjs";
import { toolSwitch, toolSwitchNeedsConfirm } from "../../../common/toolSwitchRules.mjs";
import shell from "../primitives/BrowseModal.module.css";
import { BrowseBody, BrowseDetailHead, BrowseRow, BrowseShell, FactTable } from "../primitives/BrowseModal.jsx";
import { useSettled } from "../hooks/useSettled.js";
import { PROFILE_PANELS } from "../lib/profilePanels.js";
import { SkeletonReader, SkeletonRows } from "../primitives/Skeleton.jsx";
import MarkdownBody from "../primitives/MarkdownBody.jsx";
import styles from "./ToolsModal.module.css";
import { EMPTY } from "../../../common/emptyCopy.mjs";
import { firstSentence } from "../../../common/panelRow.mjs";
import { TOOL_CATEGORY_ORDER } from "../../../common/toolCategories.mjs";

const RELOAD_COALESCE_MS = 300;

export function formatType(schema) {
  if (!schema) return "any";
  if (schema.enum) return `enum: ${schema.enum.join(" | ")}`;
  if (schema.type === "array" && schema.items?.type) return `${schema.items.type}[]`;
  return schema.type || "any";
}

export function matchesTool(tool, query) {
  const needle = String(query || "").trim().toLowerCase();
  if (!needle) return true;
  return [tool.name, tool.category, tool.description].filter(Boolean).join(" ").toLowerCase().includes(needle);
}

export function groupTools(tools, order = TOOL_CATEGORY_ORDER) {
  const byCat = new Map();
  for (const t of tools) {
    const cat = t.category || "Other";
    if (!byCat.has(cat)) byCat.set(cat, []);
    byCat.get(cat).push(t);
  }
  const rank = (c) => { const i = order.indexOf(c); return i === -1 ? order.length : i; };
  return [...byCat.keys()]
    .sort((a, b) => rank(a) - rank(b) || a.localeCompare(b))
    .map((cat) => ({ cat, tools: byCat.get(cat) }));
}

export function ToolsPanel({ open = true, profile, connectionId, owner = null, onSection = null }) {
  const [tools, setTools] = useState([]);
  const [loading, setLoading] = useState(false);
  const settled = useSettled(loading, profile);
  const [error, setError] = useState(null);
  const [query, setQuery] = useState("");
  const [selected, setSelected] = useState(null);

  const [reload, setReload] = useState(0);
  const [switching, setSwitching] = useState(false);
  const notify = useNotify();

  useEffect(() => {
    if (!open || !profile) return undefined;
    let cancelled = false;
    if (!reload) {
      setTools([]);
      setSelected(null);
    }
    setLoading(!reload);
    invoke("profile_tools", { profile, connectionId })
      .then((rows) => {
        if (cancelled) return;
        setError(null);
        setTools(Array.isArray(rows) ? rows : []);
      })
      .catch((e) => {
        if (!cancelled && !reload) {
          setTools([]);
          setError(String(e));
        }
      })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [open, profile, connectionId, reload]);

  useEffect(() => {
    if (!open || !profile) return undefined;
    let timer = null;
    const unsubscribe = subscribeDaemonEvent((event) => {
      const frame = event?.payload?.frame ?? event?.payload ?? {};
      const conn = event?.payload?.connection_id;
      if (frame?.event !== "config_changed" || frame?.data?.profile !== profile || (conn && connectionId && conn !== connectionId)) return;
      clearTimeout(timer);
      timer = setTimeout(() => setReload((n) => n + 1), RELOAD_COALESCE_MS);
    });
    return () => {
      clearTimeout(timer);
      unsubscribe();
    };
  }, [open, profile, connectionId]);

  async function switchTool(tool, denied) {
    setSwitching(true);
    try {
      await invoke("tools_set_denied", { profile, connectionId, name: tool.name, denied });
      notify({ title: `${tool.name} ${denied ? "off" : "on"} — applies from the next turn`, kind: "success", subject: profile });
    } catch (e) {
      notify(toastFailed(`Could not turn ${tool.name} ${denied ? "off" : "on"}`, e, { subject: profile }));
    } finally {
      setSwitching(false);
      setReload((n) => n + 1);
    }
  }

  useEffect(() => {
    if (!tools.length) { if (selected) setSelected(null); return; }
    if (!tools.some((t) => t.name === selected?.name)) setSelected(tools[0]);
  }, [tools, selected]);

  const filtered = useMemo(() => tools.filter((t) => matchesTool(t, query)), [tools, query]);
  const groups = useMemo(() => groupTools(filtered), [filtered]);
  const active = tools.find((t) => t.name === selected?.name) || null;

  const list = (
    <ul className={shell.list} role="listbox">
      {loading ? (
        <SkeletonRows as="li" mark={false} />
      ) : error ? (
        <li className={shell.empty}>
          <span className={shell.emptyTitle}>Could not load tools</span>
          <span className={shell.emptyHint}>{error}</span>
        </li>
      ) : tools.length === 0 ? (
        <li className={shell.empty}>
          <span className={shell.emptyTitle}>{EMPTY.tools.title}</span>
          <span className={shell.emptyHint}>{EMPTY.tools.hint}</span>
        </li>
      ) : filtered.length === 0 ? (
        <li className={shell.empty}>
          <span className={shell.emptyTitle}>{EMPTY.matches.title}</span>
          <span className={shell.emptyHint}>{EMPTY.matches.hint}</span>
        </li>
      ) : groups.map((g) => (
        <Fragment key={g.cat}>
          <Eyebrow as="li" className={shell.groupHeader} role="presentation">{g.cat}</Eyebrow>
          {g.tools.map((t) => (
            <BrowseRow
              key={t.name}
              title={t.name}
              sub={firstSentence(t.description)}
              meta={toolSwitch(t).word}
              off={!!t.denied}
              active={t.name === selected?.name}
              onSelect={() => setSelected(t)}
            />
          ))}
        </Fragment>
      ))}
    </ul>
  );

  return (
    <BrowseBody
      owner={owner}
      sections={owner ? PROFILE_PANELS : null}
      section="tools"
      onSection={onSection}
      title="tools"
      count={tools.length}
      kicker="native callable functions"
      empty={settled && !error && tools.length === 0 && !query ? EMPTY.tools : null}
      search={{ value: query, onChange: setQuery, placeholder: "Search tools…", label: "Search tools" }}
      list={list}
      loading={loading}
      loadingLabel="Loading tools"
    >
      {active ? (
        <ToolDetail tool={active} onSwitch={switchTool} busy={switching} />
      ) : loading ? (
        <SkeletonReader />
      ) : (
        <div className={shell.detailEmpty}>Select a tool.</div>
      )}
    </BrowseBody>
  );
}

function ToolDetail({ tool, onSwitch, busy = false }) {
  const [confirm, setConfirm] = useState(false);
  const props = tool.parameters?.properties || {};
  const required = new Set(tool.parameters?.required || []);
  const rows = Object.entries(props);
  const sw = toolSwitch(tool);
  const flip = () => (toolSwitchNeedsConfirm(tool.name, sw.turningOff) ? setConfirm(true) : onSwitch(tool, sw.turningOff));
  const actions = sw.action ? (
    <>
      <Button size="sm" variant={sw.turningOff ? "ghost" : "secondary"} onClick={flip} disabled={busy} aria-label={`${sw.action} ${tool.name}`}>{sw.action}</Button>
      <ConfirmDelete
        anchored={false}
        open={confirm}
        onClose={() => setConfirm(false)}
        onConfirm={() => onSwitch(tool, sw.turningOff)}
        title={`Turn ${tool.name} ${sw.turningOff ? "off" : "on"} for this profile?`}
        consequence={sw.turningOff ? `The agent stops seeing ${tool.name} from its next turn.` : `The agent can use ${tool.name} from its next turn.`}
        confirmLabel={sw.turningOff ? "Turn off" : "Turn on"}
      />
    </>
  ) : null;
  return (
    <>
      <BrowseDetailHead
        title={tool.name}
        state={sw.word}
        id={tool.name}
        actions={actions}
      />
      <div className={shell.detailBody}>

        <FactTable
          rows={[
            { label: "About", value: tool.description ? <MarkdownBody source={tool.description} className={shell.factMd} /> : null },
            { label: "Category", value: tool.category || null },
            sw.word === "off" ? { label: "State", value: "Off for this profile. Applies from the next turn." } : null,
            sw.word === "denied" ? { label: "State", value: <>Denied by {sw.deniedBy.length ? sw.deniedBy.map((e, i) => <Fragment key={e}>{i ? ", " : ""}<code>{e}</code></Fragment>) : <code>tools.deny</code>} in <code>config.yaml</code>; change it there.</> } : null,
          ]}
        />
        {rows.length > 0 ? (
          <table className={styles.params}>
            <thead>
              <tr><th>Parameter</th><th>Type</th><th>Required</th><th>Default</th></tr>
            </thead>
            <tbody>
              {rows.map(([key, schema]) => (
                <tr key={key}>
                  <td className={styles.paramName}>{key}</td>
                  <td className={styles.paramType}>{formatType(schema)}</td>
                  <td className={styles.paramReq}>{required.has(key) ? "yes" : "—"}</td>
                  <td className={styles.paramDef}>{schema?.default !== undefined ? String(schema.default) : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <div className={styles.noParams}>No parameters</div>
        )}
      </div>
    </>
  );
}

export default function ToolsModal({ open, onClose, ...panel }) {
  return (
    <BrowseShell open={open} onClose={onClose} label="Tools">
      <ToolsPanel {...panel} />
    </BrowseShell>
  );
}
