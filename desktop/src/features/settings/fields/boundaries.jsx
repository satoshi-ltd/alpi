import { invoke } from "@tauri-apps/api/core";
import Button from "../../../primitives/Button.jsx";
import Switch from "../../../primitives/Switch.jsx";
import { useNotify } from "../../../primitives/Notification.jsx";
import { Row } from "../primitives.jsx";
import Field from "../../../primitives/Field.jsx";
import { BudgetEdit } from "../../../primitives/index.js";
import { saveOptimistic } from "../../../lib/optimisticProfiles.js";
import { PLAN_BUDGET_HINT, runsOnPlan } from "../../../lib/modelLabel.js";
import styles from "../Settings.module.css";
import { toastFailed } from "../../../../../common/toastSpec.mjs";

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
      onFailed: (e) => notify(toastFailed("Couldn’t save the budget", e)),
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
  const sandbox = !!profile.sandbox;

  async function change(command, on, title) {
    try {
      await invoke(command, { profile: profile.name, state: on ? "on" : "off" });
    } catch (e) {
      notify(toastFailed(title, e));
      return false;
    }
    await Promise.resolve(onSaved?.()).catch(() => {});
    return true;
  }

  return (
    <>
      <Row label="Terminal sandbox" helper="Shell commands run isolated and write only in the workspace and ~/.alpi.">
        <Switch on={sandbox} label="Terminal sandbox" onChange={(on) => change("sandbox_set", on, "Couldn’t change the sandbox")} />
      </Row>
      <Row label="Sandbox network" helper="Lets isolated commands reach the internet, for git push or pip install.">
        {sandbox ? (
          <Switch on={!!profile.sandbox_allow_network} label="Sandbox network" onChange={(on) => change("sandbox_network", on, "Couldn’t change the network access")} />
        ) : (
          <span className={styles.muted}>needs the sandbox</span>
        )}
      </Row>
    </>
  );
}
