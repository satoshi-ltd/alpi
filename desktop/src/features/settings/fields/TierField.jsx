import { invoke } from "@tauri-apps/api/core";
import { useNotify } from "../../../primitives/Notification.jsx";
import ModelPicker from "../../ModelPicker.jsx";
import { ReasoningEffortField } from "./ReasoningEffortField.jsx";
import { effortLevels } from "../../../../../common/reasoningEfforts.mjs";
import { PROFILE_MODEL } from "../../../lib/modelLabel.js";
import { saveOptimistic } from "../../../lib/optimisticProfiles.js";
import { toastFailed } from "../../../../../common/toastSpec.mjs";

function useTierSave(profile, name, connectionId, onSaved) {
  const notify = useNotify();
  const fail = (e) =>
    notify(toastFailed(`Couldn’t change the ${name} tier`, e));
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
  return { persist, clear };
}

function tierOf(profile, name) {
  return profile.tiers?.[name] ?? { model: "", effort: "", reasoning_supported: false };
}

export function TierField({ profile, name, connectionId = null, onSaved }) {
  const tier = tierOf(profile, name);
  const { persist, clear } = useTierSave(profile, name, connectionId, onSaved);
  return (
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
  );
}

export function TierEffortField({ profile, name, connectionId = null, onSaved }) {
  const tier = tierOf(profile, name);
  const { persist } = useTierSave(profile, name, connectionId, onSaved);
  return (
    <ReasoningEffortField
      label={`${name === "fast" ? "Fast" : "Deep"} reasoning`}
      accent={profile.accent ?? null}
      value={tier.effort}
      levels={effortLevels(profile)}
      onChange={(v) => persist(`tiers.${name}.effort`, v)}
    />
  );
}
