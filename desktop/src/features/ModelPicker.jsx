import { useEffect, useMemo, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import DsModelPicker from "../primitives/ModelPicker.jsx";
import ModelCard from "./ModelCard.jsx";
import { distinctModelLabels } from "../../../common/modelLabel.mjs";

export function shortLabels(groups) {
  const out = {};
  for (const [provider, rows] of Object.entries(groups)) {
    const labels = distinctModelLabels(rows.map((r) => r.id));
    out[provider] = rows.map((r) => ({ ...r, label: labels[r.id] }));
  }
  return out;
}

export default function ModelPicker({
  profile,
  models,
  defaultModel,
  value,
  onChange,
  onSetDefault,
  accent,
  mode = "override",
  variant = "ghost",
  effort = "",
  effortSupported = false,
  effortLevels,
  onEffortChange,
  exclude = null,
  placeholder = null,
  inherit = null,
}) {
  const [ollamaModels, setOllamaModels] = useState([]);
  const [ollamaLoaded, setOllamaLoaded] = useState(false);

  useEffect(() => {
    setOllamaModels([]);
    setOllamaLoaded(false);
  }, [profile]);

  useEffect(() => {
    if (!profile || ollamaLoaded) return;
    let cancelled = false;
    invoke("ollama_models", { profile })
      .then((rows) => {
        if (cancelled) return;
        const list = Array.isArray(rows) ? rows : Array.isArray(rows?.models) ? rows.models : [];
        setOllamaModels(list);
        setOllamaLoaded(true);
      })
      .catch(() => {
        if (!cancelled) setOllamaLoaded(true);
      });
    return () => {
      cancelled = true;
    };
  }, [profile, ollamaLoaded]);

  const ollamaModelSet = useMemo(() => new Set(ollamaModels), [ollamaModels]);

  const groupedModels = useMemo(() => {
    const seen = new Set();
    const groups = {};
    for (const m of [...(models ?? []), ...ollamaModels]) {
      if (!m || seen.has(m) || exclude?.includes(m)) continue;
      seen.add(m);
      const i = m.indexOf("/");
      const rawProvider = i === -1 ? "other" : m.slice(0, i);
      const provider = ollamaModelSet.has(m) ? `ollama/${rawProvider}` : rawProvider;
      const label = i === -1 ? m : m.slice(i + 1);
      if (!groups[provider]) groups[provider] = [];
      groups[provider].push({ id: m, label });
    }
    return shortLabels(groups);
  }, [models, ollamaModels, ollamaModelSet, exclude]);

  const active = value ?? defaultModel ?? null;
  const isOverride = mode === "override" && value != null && value !== defaultModel;
  const flatCount = Object.values(groupedModels).reduce(
    (n, list) => n + list.length,
    0,
  );
  if (mode === "override" && flatCount <= 1) return null;
  if (flatCount === 0 && inherit == null) return null;

  return (
    <DsModelPicker
      currentModel={active}
      override={isOverride}
      accent={accent ?? null}
      models={groupedModels}
      mode={mode}
      variant={variant}
      effort={effort}
      effortSupported={effortSupported}
      effortLevels={effortLevels}
      onEffortChange={onEffortChange}
      onSetDefault={onSetDefault}
      placeholder={placeholder}
      inherit={inherit}
      renderCard={(m, provider) => <ModelCard model={m} provider={provider} />}
      onPick={(id) => {
        if (mode === "default") onChange?.(id);
        else onChange?.(id === defaultModel ? null : id);
      }}
    />
  );
}
