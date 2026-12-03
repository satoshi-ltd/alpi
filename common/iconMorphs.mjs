import { ICONS, ICON_ALIASES } from './iconPaths.mjs';

export const MORPH_MS = 240;

const CHECK_LEN = 22.63;
const SLASH_LEN = 28.28;

export const MORPHS = {
  'copy>check': { leaveScale: 0.6, enterScale: 1, draw: { 0: CHECK_LEN } },
  'pin>pin-off': { leaveScale: 1, enterScale: 1, draw: { 2: SLASH_LEN } },
  'sun>moon': { leaveScale: 0.5, enterScale: 0.6 },
  'moon>sun-moon': { leaveScale: 0.8, enterScale: 0.8 },
  'sun-moon>sun': { leaveScale: 0.7, enterScale: 0.7 },
  'volume-2>spinner': { leaveScale: 0.7, enterScale: 0.8 },
  'spinner>square': { leaveScale: 0.8, enterScale: 0.6 },
  'arrow-up>square': { leaveScale: 0.7, leaveRotate: 35, enterScale: 0.7, spring: 'pop' },
  'square>arrow-up': { leaveScale: 0.7, enterScale: 0.7, enterRotate: 35, spring: 'pop' },
};

const PLAIN = { leaveScale: 0.8, enterScale: 0.8 };

export const SPINNING = new Set(['spinner']);

export const canonicalIcon = (name) => ICON_ALIASES[name] ?? name;

export function iconElements(name) {
  const def = ICONS[canonicalIcon(name)];
  if (!def) return null;
  return Array.isArray(def) ? def : def.els;
}

export function morphFor(from, to) {
  const a = canonicalIcon(from);
  const b = canonicalIcon(to);
  const spec = MORPHS[`${a}>${b}`] ?? PLAIN;
  return { leaveScale: 1, enterScale: 1, leaveRotate: 0, enterRotate: 0, spring: 'surface', draw: {}, ...spec };
}
