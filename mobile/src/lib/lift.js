export const LIFT_FROM = 2;

export function liftShadow(preset, lift) {
  'worklet';
  const k = Math.min(1, Math.max(0, lift));
  const out = {};
  const rest = preset?.shadowOffset?.height ?? 0;
  const reach = Math.abs(rest);
  const share = reach > LIFT_FROM ? (LIFT_FROM + (reach - LIFT_FROM) * k) / reach : 1;
  if (preset?.shadowOffset) {
    out.shadowOffset = reach > LIFT_FROM
      ? { width: preset.shadowOffset.width ?? 0, height: (rest < 0 ? -1 : 1) * reach * share }
      : preset.shadowOffset;
  }
  if (preset?.shadowOpacity != null) out.shadowOpacity = preset.shadowOpacity;
  if (preset?.elevation != null) out.elevation = preset.elevation * share;
  return out;
}

export function liftBehindFade(opacity) {
  'worklet';
  return Math.min(1, Math.max(0, opacity * 2 - 1));
}

export function liftWithFade(opacity, entering) {
  'worklet';
  return entering ? Math.min(1, Math.max(0, opacity)) : liftBehindFade(opacity);
}
