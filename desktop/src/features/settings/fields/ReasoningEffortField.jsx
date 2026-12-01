import Dropdown from "../../../primitives/Dropdown.jsx";
import { LEGACY_EFFORTS, effortLabel, effortOptions } from "../../../../../common/reasoningEfforts.mjs";

export function ReasoningEffortField({ value, onChange, levels = LEGACY_EFFORTS, label = "Reasoning" }) {
  const current = value ?? "";
  const options = effortOptions(levels);
  return (
    <Dropdown
      aria-label={`${label}: ${effortLabel(current)}`}
      trigger={{ label: effortLabel(current) }}
      direction="down"
      align="left"
      width={300}
      variant="field"
    >
      {({ close }) => (
        <>
          {options.map((opt) => (
            <Dropdown.Row
              key={opt.value || "off"}
              onClick={() => {
                onChange?.(opt.value);
                close?.();
              }}
              caption={opt.caption}
              active={opt.value === current}
            >
              {opt.label}
            </Dropdown.Row>
          ))}
        </>
      )}
    </Dropdown>
  );
}
