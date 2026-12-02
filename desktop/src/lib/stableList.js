export function keepUnchanged(prev, next, keyOf = (item) => item?.name) {
  if (!Array.isArray(next) || !Array.isArray(prev) || !prev.length) return next;
  const known = new Map(prev.map((item) => [keyOf(item), item]));
  let same = next.length === prev.length;
  const out = next.map((item, i) => {
    const old = known.get(keyOf(item));
    const kept = old !== undefined && JSON.stringify(old) === JSON.stringify(item) ? old : item;
    if (kept !== prev[i]) same = false;
    return kept;
  });
  return same ? prev : out;
}
