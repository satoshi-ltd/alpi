import { mixHex } from "./color.mjs";
import { liftTint } from "./lift.mjs";

export function accentTint(accent, ground, amount, theme) {
  const lifted = theme === "light" ? liftTint(accent, ground, amount) : null;
  return lifted ?? mixHex(accent, amount, ground);
}
