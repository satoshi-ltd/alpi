import { compareProfiles, recency, splitDefaultProfile, withoutDefaultPin } from "../../../common/rosterOrder.mjs";

export { compareProfiles, orderedProfiles as orderedSidebarProfiles } from "../../../common/rosterOrder.mjs";

export function orderPinnedItems(pinnedProfiles = [], pinnedWorkgroups = []) {
  const items = [
    ...pinnedProfiles.map((p) => ({
      kind: "profile",
      item: p,
      ts: recency(p),
      bad: p.paused || !p.model ? 1 : 0,
    })),
    ...pinnedWorkgroups.map((w) => ({
      kind: "workgroup",
      item: w,
      ts: w.mtime ?? 0,
      bad: w.paused ? 1 : 0,
    })),
  ];
  items.sort((a, b) => (a.bad !== b.bad ? a.bad - b.bad : b.ts - a.ts));
  return items;
}

export function orderedJumpTargets({
  profiles,
  workgroups,
  pinnedProfiles = [],
  pinnedWorkgroups = [],
}) {
  const { front, rest: others } = splitDefaultProfile(profiles);
  const pins = withoutDefaultPin(pinnedProfiles);
  const pinnedProfileSet = new Set(pins);

  const frontItems = front ? [{ kind: "profile", target: front }] : [];

  const pinnedItems = orderPinnedItems(
    pins.map((name) => others.find((p) => p.name === name)).filter(Boolean),
    pinnedWorkgroups.map((key) => workgroups.find((w) => `${w.profile}/${w.id}` === key)).filter(Boolean),
  ).map(({ kind, item }) => ({ kind, target: item }));

  const restProfiles = others
    .filter((p) => !pinnedProfileSet.has(p.name))
    .sort(compareProfiles)
    .map((p) => ({ kind: "profile", target: p }));

  return [...frontItems, ...pinnedItems, ...restProfiles];
}
