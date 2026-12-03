import { iconSizes, mobile, space } from '../theme/tokens';

export const SIDEBAR_W = 280;
export const MIN_W = 600;
export const MIN_H = 500;
export const HYSTERESIS = 24;
export const SIDEBAR_OPEN_MIN_W = 800;
export const MASTER_DETAIL_MIN_W = 760;
export const LIST_COLUMN_W = 300;
export const ROW_STACK_MAX_W = 360;
export const SETTINGS_COLUMN_MAX_W = 560;

export const CONTENT_MAX_W = 720;
// Desktop --pane-pad-x: header, transcript rows and composer share it; Bubble rows carry this same token, so the capped column adds none.
export const PANE_PAD_X = space.s7;
export const BUBBLE_MAX_PANE = '76%';

export const CHROME_H = mobile.tap;
export const CHROME_BTN = mobile.iconBtn;
export const BACK_BLEED = (CHROME_BTN - iconSizes.md) / 2;
export const BACK_INK_INSET = (5.25 / 16) * iconSizes.md;
export const TOGGLE_BLEED = BACK_BLEED;
export const CONN_EDGE_NUDGE = 0.5 + space.s5 - BACK_BLEED;
export function backMargins(leading = true) {
  const ink = leading ? BACK_INK_INSET : 0;
  return { marginLeft: -(BACK_BLEED + ink), marginRight: ink };
}
export const COMPOSER_PAD_Y = space.s3;
export const COMPOSER_CTRL = mobile.tap;
export const tapSlop = (size) => (mobile.tap - size) / 2;

// The height gate is what keeps every phone single-pane: no iPhone clears 500pt in landscape (17 Pro Max is 956x440).
export function isTwoPane(width, height) {
  return height >= MIN_H && width >= MIN_W;
}

export function nextTwoPane(prev, width, height) {
  if (height < MIN_H) return false;
  return prev ? width >= MIN_W - HYSTERESIS : width >= MIN_W;
}

// A fold open in portrait (690) starts with the roster hidden; landscape from MIN_W or any 800+ window starts with it shown.
export function sidebarOpenByDefault(width, height = 0) {
  if (width >= SIDEBAR_OPEN_MIN_W) return true;
  return height > 0 && width >= MIN_W && width > height;
}

export function settingsContentStyle(twoPane, alignSelf = 'flex-start') {
  if (!twoPane) return { paddingBottom: space.s10 };
  return { paddingTop: space.s9, paddingBottom: space.s11, maxWidth: SETTINGS_COLUMN_MAX_W, width: '100%', alignSelf };
}

export function stacksRow(width) {
  return width > 0 && width < ROW_STACK_MAX_W;
}

export const SETTINGS_PATH = '/settings';
export const OUTPUTS_PATH = '/outputs';
export const ACTIVITY_PATH = '/activity';
export const WORKGROUPS_PATH = '/workgroups';

const FULL_BLEED = ['/onboarding', '/pair', '/paired', '/biometric'];
// Shell destinations own the detail pane, so they are roots not drills
const PANE_ROOT_PATHS = ['/', SETTINGS_PATH, OUTPUTS_PATH, ACTIVITY_PATH, WORKGROUPS_PATH];
const PANE_ROOT_KINDS = ['chat', 'wg'];
const SELECTION_KINDS = ['chat', 'wg', 'profile'];
const PROFILE_SECTIONS = ['brain/memory', 'brain/skills', 'brain/tools', 'email', 'mcp', 'peers', 'providers', 'schedule'];

function normalize(pathname) {
  const path = String(pathname || '').split('?')[0].split('#')[0].replace(/\/+$/, '');
  return path || '/';
}

function segments(pathname) {
  return normalize(pathname).split('/').filter(Boolean);
}

export function isFullBleed(pathname) {
  const path = normalize(pathname);
  if (FULL_BLEED.includes(path)) return true;
  return path === '/debug' || path.startsWith('/debug/');
}

export function isPaneRoot(pathname) {
  const path = normalize(pathname);
  if (PANE_ROOT_PATHS.includes(path)) return true;
  const parts = segments(path);
  return parts.length === 2 && PANE_ROOT_KINDS.includes(parts[0]);
}

export function sidebarSelection(pathname) {
  const [kind, id] = segments(pathname);
  if (!SELECTION_KINDS.includes(kind) || !id || id === 'new') return null;
  return { kind, id };
}

export function isHome(pathname) {
  return normalize(pathname) === '/';
}

export function subjectPath(item) {
  if (!item?.id) return null;
  return item.kind === 'workgroup' ? `/wg/${item.id}` : `/chat/${item.id}`;
}

function hasHistory(item) {
  return !!item?.id && item.sortKey > 0;
}

export function resumePath(items) {
  return subjectPath((items ?? []).find(hasHistory));
}

export function openVerb({ twoPane, pathname } = {}) {
  if (!twoPane) return 'push';
  return isPaneRoot(pathname) ? 'replace' : 'push';
}

export function backFallback(pathname) {
  const parts = segments(pathname);
  if (parts.length < 2 || isPaneRoot(pathname)) return '/';
  const [kind, id, ...rest] = parts;
  if (kind === 'outputs') return OUTPUTS_PATH;
  if (kind === 'wg') return `/wg/${id}`;
  if (kind !== 'profile') return '/';
  if (rest.join('/') === 'brain/skill-file') return `/profile/${id}/brain/skills`;
  const section = rest.slice(0, -1).join('/');
  return PROFILE_SECTIONS.includes(section) ? `/profile/${id}/${section}` : `/chat/${id}`;
}

export const PANE_FADE_MS = 120;

export function stackAnimation(twoPane) {
  return twoPane ? 'none' : 'slide_from_right';
}

export function handoffAnimation(twoPane, reduceMotion = false) {
  return twoPane || reduceMotion ? {} : { animation: 'fade', animationMatchesGesture: true };
}

export function paneAnimation(twoPane, reduceMotion = false) {
  if (!twoPane) return stackAnimation(false);
  return reduceMotion ? 'none' : 'fade';
}

export function paneWidth(width, twoPane, sidebarOpen) {
  return twoPane && sidebarOpen ? width - SIDEBAR_W : width;
}

export function isMasterDetail(width, twoPane, sidebarOpen) {
  return twoPane && paneWidth(width, twoPane, sidebarOpen) >= MASTER_DETAIL_MIN_W;
}
