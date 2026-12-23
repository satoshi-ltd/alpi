export function belongsToChat(req, scope) {
  if (!req || req.parked || !scope?.profile || req.profile !== scope.profile) return false;
  const ids = (scope.sessionIds ?? []).filter(Boolean);
  if (req.session_id) return ids.includes(req.session_id);
  return !!scope.live;
}

export function splitInline(queue, scope) {
  const inline = [];
  const modal = [];
  for (const req of queue ?? []) (belongsToChat(req, scope) ? inline : modal).push(req);
  return { inline, modal };
}

// A live request is answered in seconds, so a parked one under review leaves the screen while any live one asks, even in the chat below.
export function modalRequests(approvals, clarifications) {
  const live = [approvals, clarifications].some(({ inline, modal }) => [...inline, ...modal].some((req) => !req.parked));
  const shown = ({ modal }) => (live ? modal.filter((req) => !req.parked) : modal);
  return { approvals: shown(approvals), clarifications: shown(clarifications) };
}
