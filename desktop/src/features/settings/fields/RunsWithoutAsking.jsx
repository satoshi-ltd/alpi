import { useEffect, useState } from "react";
import { invoke } from "@tauri-apps/api/core";

import Button from "../../../primitives/Button.jsx";
import { useNotify } from "../../../primitives/Notification.jsx";
import { subscribeDaemonEvent } from "../../../lib/daemon-bus.js";
import { runsRows } from "../../../../../common/approval.mjs";
import { toastFailed } from "../../../../../common/toastSpec.mjs";
import { Row, Section } from "../primitives.jsx";

const RELOAD_COALESCE_MS = 300;

export default function RunsWithoutAsking({ profile, connectionId = null, refreshTick = 0 }) {
  const notify = useNotify();
  const [rows, setRows] = useState([]);
  const [busy, setBusy] = useState(null);
  const [reload, setReload] = useState(0);

  useEffect(() => { setRows([]); }, [profile, connectionId]);

  useEffect(() => {
    let cancelled = false;
    invoke("approval_allowlist", { profile, connectionId })
      .then((res) => { if (!cancelled) setRows(runsRows(res)); })
      .catch(() => { if (!cancelled) setRows([]); });
    return () => { cancelled = true; };
  }, [profile, connectionId, reload, refreshTick]);

  useEffect(() => {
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
  }, [profile, connectionId]);

  async function askAgain(entry) {
    setBusy(entry);
    try {
      await invoke("approval_ask_again", { profile, entry, connectionId });
      setRows((prev) => prev.filter((row) => row.entry !== entry));
      notify({ title: `alpi asks again before ${entry}`, kind: "success", subject: profile });
    } catch (e) {
      notify(toastFailed(`Couldn’t change ${entry}`, e, { subject: profile }));
    } finally {
      setBusy(null);
      setReload((n) => n + 1);
    }
  }

  if (!rows.length) return null;
  return (
    <Section title="Runs without asking" tooltip="commands you stopped approving">
      {rows.map((row) => (
        <Row key={row.entry} label={row.entry} keywords="approval allowlist permission command" helper={row.note || undefined}>
          <Button variant="ghost" size="sm" onClick={() => askAgain(row.entry)} disabled={!!busy} loading={busy === row.entry} aria-label={`Ask again before ${row.entry}`}>
            Ask again
          </Button>
        </Row>
      ))}
    </Section>
  );
}
