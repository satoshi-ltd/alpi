export const DEFAULT_PROFILE_NAME = "default";

export function isDefaultProfile(profile) {
  return !!profile && (profile.is_default === true || profile.name === DEFAULT_PROFILE_NAME);
}

export function splitDefaultProfile(list, profileOf = (entry) => entry) {
  const entries = Array.isArray(list) ? list : [];
  const front = entries.find((entry) => isDefaultProfile(profileOf(entry))) ?? null;
  return { front, rest: front ? entries.filter((entry) => entry !== front) : entries };
}

export function withoutDefaultPin(names) {
  return (Array.isArray(names) ? names : []).filter((name) => name !== DEFAULT_PROFILE_NAME);
}

export function recency(profile) {
  const ls = profile.latest_session;
  return ls?.updated_at ?? ls?.started_at ?? ls?.mtime ?? 0;
}

export function compareProfiles(a, b) {
  const aPaused = a.paused ? 1 : 0;
  const bPaused = b.paused ? 1 : 0;
  if (aPaused !== bPaused) return aPaused - bPaused;
  const aIncomplete = !a.model ? 1 : 0;
  const bIncomplete = !b.model ? 1 : 0;
  if (aIncomplete !== bIncomplete) return aIncomplete - bIncomplete;
  return recency(b) - recency(a);
}

export function orderedProfiles(profiles, pinnedNames = []) {
  const { front, rest: others } = splitDefaultProfile(profiles);
  const pins = withoutDefaultPin(pinnedNames);
  const pinnedSet = new Set(pins);
  const pinned = pins
    .map((name) => others.find((p) => p.name === name))
    .filter(Boolean);
  const rest = others.filter((p) => !pinnedSet.has(p.name));
  rest.sort(compareProfiles);
  return [...(front ? [front] : []), ...pinned, ...rest];
}
