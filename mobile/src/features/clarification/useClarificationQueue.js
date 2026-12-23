import { useCallback } from 'react';

import { useAnswering } from '../../hooks/useAnswering';
import { deadlineFor, useRequestQueue } from '../../hooks/useRequestQueue';
import { dismissRequestNotifications } from '../aln/dismiss';
import { describeError } from '../../lib/rpc.js';
import { SKIP_QUESTION, parkedFields } from '../../../../common/approval.mjs';

function enqueueRequest(q, req) {
  if (!req?.request_id) return q;
  const choices = Array.isArray(req.choices) ? req.choices : [];
  const cleanedChoices = choices
    .filter((c) => c && typeof c.label === 'string' && c.label.trim())
    .map((c) => ({
      label: String(c.label),
      description: typeof c.description === 'string' ? c.description : '',
    }));
  if (cleanedChoices.length < 2) return q;
  if (q.some((r) => r.request_id === req.request_id)) return q;
  const multi = !!req.multi;
  return [
    ...q,
    {
      request_id: req.request_id,
      profile: req.profile || null,
      question: req.question || '',
      choices: cleanedChoices,
      allow_other: !!req.allow_other && !multi,
      multi,
      ...parkedFields(req),
      deadline: deadlineFor(req),
    },
  ];
}

export function useClarificationQueue() {
  const { call, queue, open, later, setQueue } = useRequestQueue('clarification', enqueueRequest);
  const current = open[0] ?? null;
  const { busy, error, refuse, start } = useAnswering(current?.request_id ?? null);

  const respond = useCallback(async (choice) => {
    if (!current || busy) return;
    const text = (choice || '').trim();
    if (!text) {
      refuse('answer cannot be empty');
      return;
    }
    const done = start();
    try {
      const res = await call('host.clarification.respond', {
        request_id: current.request_id,
        choice: text,
      });
      if (res && res.ok === false) {
        refuse(res.reason || 'request no longer pending');
        return;
      }
      setQueue((q) => q.filter((r) => r.request_id !== current.request_id));
      dismissRequestNotifications(current.request_id);
    } catch (e) {
      refuse(describeError(e));
    } finally {
      done();
    }
  }, [busy, call, current, refuse, setQueue, start]);

  const cancel = useCallback(() => respond(SKIP_QUESTION), [respond]);

  const leave = useCallback(() => {
    refuse(null);
    later();
  }, [later, refuse]);

  return { current, queue, busy, error, respond, cancel, later: leave };
}
