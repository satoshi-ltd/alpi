import EffortSlider from "../../../primitives/EffortSlider.jsx";
import { LEGACY_EFFORTS } from "../../../../../common/reasoningEfforts.mjs";

export function ReasoningEffortField({ value, onChange, levels = LEGACY_EFFORTS, label = "Reasoning", accent = null }) {
  return <EffortSlider value={value ?? ""} levels={levels} accent={accent} label={label} onChange={onChange} flush />;
}
