import { invoke } from "@tauri-apps/api/core";
import { useNotify } from "../../../primitives/Notification.jsx";
import ModelPicker from "../../ModelPicker.jsx";
import { ReasoningEffortField } from "./ReasoningEffortField.jsx";
import { effortLevels } from "../../../../../common/reasoningEfforts.mjs";
import { PROFILE_MODEL } from "../../../lib/modelLabel.js";
import { saveOptimistic } from "../../../lib/optimisticProfiles.js";
import styles from "../Settings.module.css";

export function TierField({ profile, name, connectionId = null, onSaved }) {
  const notify = useNotify();
  const tier = profile.tiers?.[name] ?? { model: "", effort: "", reasoning_supported: false };
  const fail = (e) =>
    notify({ message: `${name} tier: ${String(e)}`, variant: "error", duration: 4000 });
  const save = (patch, run) =>
    saveOptimistic({ connectionId, name: profile.name, patch, run, onFailed: fail, refresh: onSaved })
      .then(({ latest }) => {
        if (latest) onSaved?.();
      }, () => {});
  const persist = (key, value) =>
    save({ [key]: value }, () => invoke("set_config_field", { profile: profile.name, key, value, connectionId }));
  const clear = () =>
    save(
      { [`tiers.${name}`]: { model: "", effort: "", reasoning_supported: false } },
      () => invoke("unset_config_field", { profile: profile.name, key: `tiers.${name}`, connectionId }),
    );
  return (
    <span className={styles.inlineRow}>
      <ModelPicker
        profile={profile.name}
        models={profile.models ?? []}
        defaultModel={tier.model}
        value={tier.model}
        accent={profile.accent ?? null}
        mode="default"
        variant="field"
        inherit={{ label: PROFILE_MODEL, model: profile.model ?? "" }}
        onChange={(id) => (id ? persist(`tiers.${name}.model`, id) : clear())}
      />
      {tier.model && tier.reasoning_supported && (
        <ReasoningEffortField
          value={tier.effort}
          levels={effortLevels(profile)}
          onChange={(v) => persist(`tiers.${name}.effort`, v)}
        />
      )}
    </span>
  );
}
