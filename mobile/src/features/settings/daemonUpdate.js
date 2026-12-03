import { updateHint } from '../../../../common/updateHint.mjs';

export function updateOutcome(result) {
  const r = result ?? {};
  if (r.updated) {
    return { title: r.latest ? `Updating to alpi ${r.latest}` : 'Update started', hint: 'The daemon restarts on its own' };
  }
  switch (r.reason) {
    case 'up-to-date':
      return { title: 'Already on the latest version', hint: r.current ? `alpi ${r.current}` : undefined };
    case 'manual':
      return { title: 'Can’t update this installation itself', hint: updateHint(r.installer, r.latest), kind: 'warning', persistent: true };
    case 'offline':
      return { title: 'Couldn’t check for updates', hint: 'The daemon couldn’t reach PyPI', kind: 'danger' };
    default:
      return { title: 'Couldn’t update the daemon', hint: r.reason ? String(r.reason) : 'unknown reason', kind: 'danger' };
  }
}
