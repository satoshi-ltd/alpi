// Node-runnable test for src/lib/scheduleToast.js.
//   $ node mobile/tests/scheduleToast.test.mjs
import assert from 'node:assert/strict';

import { buildScheduleToast } from '../src/lib/scheduleToast.js';

let passed = 0;
let failed = 0;
function test(name, fn) {
  try {
    fn();
    console.log(`ok   ${name}`);
    passed++;
  } catch (err) {
    console.error(`FAIL ${name}\n     ${err.message}`);
    failed++;
  }
}

test('schedule.done success is NEVER toasted — schedule success is not an interrupt; jobs that want to notify call notify explicitly', () => {
  assert.equal(buildScheduleToast('schedule.done', {
    profile: 'abby', job_id: 'ab12',
    message: 'silent run ok: ⏰ comprar pan',
    reply: '⏰ comprar pan',
  }), null);
  assert.equal(buildScheduleToast('schedule.done', {
    profile: 'mirai', message: 'silent run ok', silent: true,
  }), null);
  assert.equal(buildScheduleToast('schedule.done', {
    profile: 'mirai', job_id: 'standup',
    message: 'agent delivered via notify',
    delivered_to: 'external',
  }), null);
});

test('schedule.failed always toasts — errors always need attention', () => {
  const t = buildScheduleToast('schedule.failed', {
    profile: 'doc', job_id: 'weekly', message: 'rc=1',
  });
  assert.notEqual(t, null);
  assert.equal(t.title, 'weekly failed');
  assert.equal(t.hint, 'rc=1');
  assert.equal(t.kind, 'danger');
  assert.equal(t.subject, 'doc');
});

test('schedule.failed with no message falls back to job_id only', () => {
  const t = buildScheduleToast('schedule.failed', {
    profile: 'doc', job_id: 'weekly',
  });
  assert.notEqual(t, null);
  assert.equal(t.title, 'weekly failed');
  assert.equal(t.hint, '');
});

test('schedule.failed prefers the human title and enriched body, flattening newlines', () => {
  const t = buildScheduleToast('schedule.failed', {
    profile: 'mirai', job_id: '6b7ad5d5',
    title: 'Monthly Lobby improvement backlog',
    body: 'agent timed out\ntimeout: timeout_1800s',
    message: 'agent timed out',
  });
  assert.equal(t.title, 'Monthly Lobby improvement backlog failed');
  assert.equal(t.hint, 'agent timed out · timeout: timeout_1800s');
  assert.equal(t.subject, 'mirai');
});

test('an alert the daemon files itself keeps its own words, once, without the profile in front', () => {
  const t = buildScheduleToast('schedule.failed', {
    profile: 'casa', job_id: '', kind: 'provider', title: 'casa: model provider paused',
    body: 'OpenRouter answered 429. Scheduled jobs and workgroup turns of this profile are paused.',
  });
  assert.equal(t.title, 'Model provider paused');
  assert.equal(t.subject, 'casa');
  assert.match(t.hint, /^OpenRouter answered 429/);
});

test('unknown event → null', () => {
  assert.equal(buildScheduleToast('wg.done', {}), null);
  assert.equal(buildScheduleToast('session_changed', {}), null);
  assert.equal(buildScheduleToast('agent.message', {}), null);
});

test('null/missing fields on failure tolerated', () => {
  const t = buildScheduleToast('schedule.failed', {});
  assert.notEqual(t, null);
  assert.equal(t.title, 'A scheduled job failed');
  assert.equal(t.subject, null);
});

test('schedule.failed with a reason but no title/job_id says a job failed and keeps the reason', () => {
  const t = buildScheduleToast('schedule.failed', { profile: 'doc', message: 'boom' });
  assert.equal(t.title, 'A scheduled job failed');
  assert.equal(t.hint, 'boom');
});

if (failed > 0) {
  console.error(`\n${failed} failed, ${passed} passed`);
  process.exit(1);
}
console.log(`\n${passed} passed`);
