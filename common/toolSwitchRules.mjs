export const RISKY_TOOL_OFF = ["skill", "ask_user"];
export const RISKY_TOOL_ON = ["terminal", "email", "db"];
export const SKILL_OFF_REASON = "turned off for this profile (skills.disabled in config.yaml)";

export function toolSwitch(tool) {
  const deniedBy = Array.isArray(tool?.denied_by) ? tool.denied_by : [];
  const off = deniedBy.length === 1 && deniedBy[0] === tool?.name;
  const denied = !!tool?.denied && !off;
  const canSwitch = tool?.switchable === true;
  return {
    word: off ? "off" : denied ? "denied" : null,
    action: canSwitch && !denied ? (off ? "Enable" : "Disable") : null,
    turningOff: !off,
    deniedBy: denied ? deniedBy : [],
  };
}

export function toolSwitchNeedsConfirm(name, turningOff) {
  return turningOff ? RISKY_TOOL_OFF.includes(name) : RISKY_TOOL_ON.includes(name);
}

export function skillSwitch(skill) {
  const known = typeof skill?.disabled === "boolean";
  const off = skill?.disabled === true;
  return {
    word: off ? "off" : null,
    action: known ? (off ? "Enable" : "Disable") : null,
    turningOff: !off,
    jobs: Number.isFinite(skill?.jobs) ? skill.jobs : 0,
  };
}
