import { describe, expect, it } from 'vitest';

import { MAX_TURN_TOOLS, applyTurnFrame, followedTurn } from './turnFrames';

const run = (frames, start = followedTurn({ user: 'do it', at: 5 }, 's1')) =>
  frames.reduce((turn, [frame, ts]) => applyTurnFrame(turn, frame, ts), start);

describe('followedTurn', () => {
  it('is a pending turn that carries the stub it replaces', () => {
    expect(followedTurn({ user: 'do it', at: 5, attachments: [{ name: 'a.png' }] }, 's1')).toEqual({
      req: 'follow:s1', at: 5, user: 'do it', attachments: [{ name: 'a.png' }], assistant: '', reasoning: '', tools: [], pending: true,
    });
  });
});

describe('applyTurnFrame', () => {
  it('rebuilds a turn frame by frame: thinking, a tool with its lead-in, then the answer', () => {
    const turn = run([
      [{ event: 'session_start', session_id: 's1', run_id: 'r1' }],
      [{ event: 'reasoning_delta', text: 'check ' }],
      [{ event: 'reasoning_delta', text: 'the log' }],
      [{ event: 'reasoning_done', seconds: 2 }],
      [{ event: 'assistant_delta', text: 'Looking.' }],
      [{ event: 'tool_calls_pending' }],
      [{ event: 'tool_start', tool_id: 't1', name: 'read_file', args: { path: 'a' } }, 100],
      [{ event: 'tool_state', tool_id: 't1', text: 'reading', ok: null }],
      [{ event: 'tool_end', tool_id: 't1', ok: true, output: 'ok' }, 103],
      [{ event: 'assistant_delta', text: 'Do' }],
      [{ event: 'assistant_delta', text: 'ne.' }],
    ]);
    expect(turn.runId).toBe('r1');
    expect(turn.tools).toHaveLength(1);
    expect(turn.tools[0]).toMatchObject({ tool_id: 't1', name: 'read_file', ok: true, output: 'ok', at: 100, duration_s: 3, text: 'reading' });
    expect(turn.tools[0].reasoning).toBe('check the log\n\nLooking.');
    expect(turn.assistant).toBe('Done.');
    expect(turn.reasoning).toBe('');
    expect(turn.reasoned_s).toBe(2);
    expect(turn.reasoning_spans).toEqual([{ seconds: 2, before_tool: 0 }]);
    expect(turn.pending).toBe(true);
  });

  it('opens the reasoning while it streams and closes it when the answer starts', () => {
    const thinking = run([[{ event: 'reasoning_delta', text: 'hm' }]]);
    expect(thinking.reasoningOpen).toBe(true);
    expect(applyTurnFrame(thinking, { event: 'assistant_delta', text: 'a' }).reasoningOpen).toBe(false);
  });

  it('takes the reply as the final text and a tool frame timing over the clock', () => {
    const turn = run([
      [{ event: 'tool_start', tool_id: 't', name: 'x', started_at: 50 }, 999],
      [{ event: 'tool_end', tool_id: 't', ok: false, duration_s: 1.5 }, 999],
      [{ event: 'assistant_delta', text: 'partial' }],
      [{ event: 'reply', text: 'final answer' }],
    ]);
    expect(turn.tools[0]).toMatchObject({ at: 50, ok: false, duration_s: 1.5 });
    expect(turn.assistant).toBe('final answer');
  });

  it('keeps the streamed answer when the stored reply was clipped', () => {
    const whole = 'word '.repeat(3000);
    const turn = run([[{ event: 'assistant_delta', text: whole }], [{ event: 'reply', text: `${whole.slice(0, 8000)}…` }]]);
    expect(turn.assistant).toBe(whole);
  });

  it('updates a tool that starts twice instead of listing it twice, and caps the list', () => {
    const twice = run([
      [{ event: 'tool_start', tool_id: 't', name: 'x' }, 1],
      [{ event: 'tool_start', tool_id: 't', name: 'x' }, 2],
    ]);
    expect(twice.tools).toHaveLength(1);
    const many = Array.from({ length: MAX_TURN_TOOLS + 5 }, (_, i) => [{ event: 'tool_start', tool_id: `t${i}`, name: 'x' }, i]);
    expect(run(many).tools).toHaveLength(MAX_TURN_TOOLS);
  });

  it('ignores heartbeats, unknown events and a missing turn', () => {
    const start = followedTurn({ user: 'u' }, 's');
    expect(applyTurnFrame(start, { event: 'heartbeat' })).toBe(start);
    expect(applyTurnFrame(start, { event: 'usage', tokens_in: 3 })).toBe(start);
    expect(applyTurnFrame(start, {})).toBe(start);
    expect(applyTurnFrame(null, { event: 'assistant_delta', text: 'x' })).toBeNull();
  });
});
