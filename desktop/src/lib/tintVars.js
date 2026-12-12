import { liftOf } from "../../../common/lift.mjs";

const LEGACY = { "--lift-weight": "0%", "--tint-space": "srgb", "--t11": "11%", "--t14": "14%", "--t18": "18%", "--t24": "24%" };

export function tintVars(colour, key = "--c", liftKey = "--c-lift") {
  const lift = liftOf(colour);
  return lift ? { [key]: colour, [liftKey]: lift } : { [key]: colour, [liftKey]: colour, ...LEGACY };
}
