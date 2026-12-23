import { useCallback, useRef } from 'react';

import { useAnswering } from '../../hooks/useAnswering';
import { deadlineFor, useRequestQueue } from '../../hooks/useRequestQueue';
import { dismissRequestNotifications } from '../aln/dismiss';
import { describeError } from '../../lib/rpc.js';
import { parkedFields } from '../../../../common/approval.mjs';

function enqueueRequest(q, req) {
  if (!req?.request_id) return q;
  if (q.some((r) => r.request_id === req.request_id)) return q;
  return [
    ...q,
    {
      request_id: req.request_id,
      command: req.command || '',
      severity: req.severity || 'caution',
      pattern: req.pattern || '',
      profile: req.profile || null,
      cwd: req.cwd || null,
      grants: Array.isArray(req.grants) ? req.grants : null,
      ...parkedFields(req),
      deadline: deadlineFor(req),
    },
  ];
}

export function useApprovalQueue({ onRejected } = {}) {
  const { call, queue, open, later, setQueue } = useRequestQueue('approval', enqueueRequest);
  const current = open[0] ?? null;
  const currentId = current?.request_id ?? null;
  const rejectedRef = useRef(onRejected);
  rejectedRef.current = onRejected;
  const { busy, error, refuse, start } = useAnswering(currentId);

  const respond = useCallback(async (choice) => {
    if (!current || busy) return false;
    const done = start();
    try {
      const res = await call('host.approval.respond', {
        request_id: current.request_id,
        choice,
      });
      if (res && res.ok === false) {
        const reason = res.reason || 'request no longer pending';
        refuse(reason);
        rejectedRef.current?.(reason, current);
      }
      setQueue((q) => q.filter((r) => r.request_id !== current.request_id));
      dismissRequestNotifications(current.request_id);
      return true;
    } catch (e) {
      refuse(describeError(e));
      return false;
    } finally {
      done();
    }
  }, [busy, call, current, refuse, setQueue, start]);

  const leave = useCallback(() => {
    refuse(null);
    later();
  }, [later, refuse]);

  return { current, queue, busy, error, respond, later: leave };
}
