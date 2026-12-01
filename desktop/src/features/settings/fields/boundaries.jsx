import { useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import Button from "../../../primitives/Button.jsx";
import Chip from "../../../primitives/Chip.jsx";
import { useNotify } from "../../../primitives/Notification.jsx";
import { Row } from "../primitives.jsx";
import Field from "../../../primitives/Field.jsx";
import { BudgetEdit } from "../../../primitives/index.js";
import { saveOptimistic } from "../../../lib/optimisticProfiles.js";
import { PLAN_BUDGET_HINT, runsOnPlan } from "../../../lib/modelLabel.js";
import styles from "../Settings.module.css";

export function BudgetField({ profile, connectionId = null, onSaved }) {
  const notify = useNotify();
  const usd = profile.budget_daily_usd;
  const value = usd != null ? usd : "";

  async function save(v) {
    const { latest } = await saveOptimistic({
      connectionId,
      name: profile.name,
      patch: { budget_daily_usd: v == null ? null : Number(v) },
      run: () => (v == null
        ? invoke("unset_config_field", { profile: profile.name, key: "budget.daily_usd", connectionId })
        : invoke("set_config_field", { profile: profile.name, key: "budget.daily_usd", value: String(v), connectionId })),
      onFailed: (e) => notify({ message: `budget: ${String(e)}`, variant: "error", duration: 4000 }),
      refresh: onSaved,
    });
    if (latest) await onSaved?.();
  }

  const triggerLabel = usd != null ? `$${usd.toFixed(2)}/day` : "unlimited";

  return (
    <Row label="Budget" helper={runsOnPlan(profile.model) ? PLAN_BUDGET_HINT : undefined} stacked={runsOnPlan(profile.model)}>
      <BudgetEdit value={value} triggerLabel={triggerLabel} onSave={save} />
    </Row>
  );
}

export function WorkspaceField({ value, onChange, isLocal = true }) {
  async function browse() {
    try {
      const path = await invoke("pick_folder");
      if (path) onChange(path);
    } catch {}
  }
  return (
    <span
      className={styles.inlineRow}
      style={{ flex: 1, width: "100%", maxWidth: 520 }}
    >
      <Field
        className={`${styles.input} ${styles.inputFull} ${styles.flexFill}`}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="absolute path"
      />
      {isLocal && (
        <Button size="sm" onClick={browse}>
          Browse…
        </Button>
      )}
    </span>
  );
}

export function SandboxField({ profile, onSaved }) {
  const notify = useNotify();
  const [busy, setBusy] = useState(null);
  const sandbox = !!profile.sandbox;
  const network = !!profile.sandbox_allow_network;

  async function setSandbox(state) {
    setBusy("sandbox");
    try {
      await invoke("sandbox_set", { profile: profile.name, state });
      await onSaved?.();
    } catch (e) {
      notify({ message: `sandbox: ${String(e)}`, variant: "error", duration: 4000 });
    } finally {
      setBusy(null);
    }
  }

  async function setNetwork(state) {
    setBusy("network");
    try {
      await invoke("sandbox_network", { profile: profile.name, state });
      await onSaved?.();
    } catch (e) {
      notify({ message: `network: ${String(e)}`, variant: "error", duration: 4000 });
    } finally {
      setBusy(null);
    }
  }

  return (
    <>
      <Row label="Terminal">
        <span className={styles.inlineRow}>
          <Chip
            state={sandbox ? "on" : "off"}
            tooltip={
              <>
                <div>Wraps shell commands in sandbox-exec / bubblewrap</div>
                <div className={styles.tooltipStatus}>
                  blocks writes outside workspace + ~/.alpi
                </div>
              </>
            }
          >
            {sandbox ? "sandboxed" : "off"}
          </Chip>
          <Button
            size="sm"
            onClick={() => setSandbox(sandbox ? "off" : "on")}
            disabled={!!busy}
            loading={busy === "sandbox"}
          >
            {sandbox ? "Disable" : "Enable"}
          </Button>
        </span>
      </Row>
      <Row label="Network">
        <span className={styles.inlineRow}>
          <Chip
            state={!sandbox ? "off" : network ? "on" : "error"}
            tooltip={
              !sandbox
                ? "network rules apply only inside the sandbox"
                : network
                  ? "sub-processes can reach the internet (git push, pip install, …)"
                  : "denied — sub-processes can't open sockets (safest)"
            }
          >
            {!sandbox ? "needs the sandbox" : network ? "allowed" : "denied"}
          </Chip>
          {sandbox && (
            <Button
              size="sm"
              onClick={() => setNetwork(network ? "off" : "on")}
              disabled={!!busy}
              loading={busy === "network"}
            >
              {network ? "Deny" : "Allow"}
            </Button>
          )}
        </span>
      </Row>
    </>
  );
}
