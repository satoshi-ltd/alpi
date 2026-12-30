import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, renderHook } from '@testing-library/react';

let mockCall;
let streams;
let endpoint;

vi.mock('../lib/EndpointContext', () => ({
  useEndpoint: () => ({ endpoint, call: mockCall, callStream: (method, params, handlers) => {
    const handle = { method, params, handlers, detach: vi.fn(), cancel: vi.fn() };
    streams.push(handle);
    return handle;
  } }),
}));

const { useTurnFollow, _resetFollowSupport } = await import('./useTurnFollow.js');

const STUB = { user: 'do a long research', at: 7 };
const mount = (props = {}) => renderHook((p) => useTurnFollow(p), {
  initialProps: { profile: 'doc', sessionId: 's1', stub: STUB, active: true, ...props },
});
const tick = (ms = 20) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });
const feed = async (stream, frame) => { await act(async () => { stream.handlers.onFrame(frame); await vi.advanceTimersByTimeAsync(20); }); };

beforeEach(() => {
  vi.useFakeTimers();
  _resetFollowSupport();
  streams = [];
  endpoint = { id: 'e1' };
  mockCall = vi.fn(async () => ({ events: [] }));
});
afterEach(() => vi.useRealTimers());

describe('useTurnFollow', () => {
  it('does nothing while inactive', async () => {
    const { result } = mount({ active: false });
    await tick(3000);
    expect(result.current.turn).toBeNull();
    expect(streams).toHaveLength(0);
    expect(mockCall).not.toHaveBeenCalled();
  });

  it('shows the turn as working at once, before the first frame arrives', () => {
    const { result } = mount();
    expect(result.current.turn).toMatchObject({ user: 'do a long research', at: 7, pending: true, tools: [], assistant: '' });
    expect(streams[0].method).toBe('host.chat.follow');
    expect(streams[0].params).toEqual({ profile: 'doc', session_id: 's1', after_seq: 0 });
  });

  it('rebuilds the running turn from the followed frames', async () => {
    const { result } = mount();
    await feed(streams[0], { event: 'follow_start', request_id: 'rid-1' });
    await feed(streams[0], { event: 'tool_start', tool_id: 't1', name: 'terminal', seq: 1, ts: 10 });
    await feed(streams[0], { event: 'heartbeat' });
    await feed(streams[0], { event: 'tool_end', tool_id: 't1', ok: true, seq: 2, ts: 12 });
    await feed(streams[0], { event: 'assistant_delta', text: 'hi', seq: 3, ts: 12 });
    expect(result.current.turn.tools[0]).toMatchObject({ name: 'terminal', ok: true, duration_s: 2 });
    expect(result.current.turn.assistant).toBe('hi');
    expect(mockCall).not.toHaveBeenCalled();
  });

  it('retains a failed answer on the same unfinished stub without leaving Stop active', async () => {
    const { result, rerender } = mount();
    const { handlers } = streams[0];
    act(() => {
      handlers.onFrame({ event: 'follow_start', request_id: 'r' });
      handlers.onFrame({ event: 'reply', text: 'Recovered answer' });
      handlers.onError({ code: -32003, message: 'Not saved', data: { code: 'save_failed' } });
    });
    expect(result.current.turn).toMatchObject({ assistant: 'Recovered answer', error: 'Not saved', pending: false });
    expect(result.current.cancel()).toBe(false);
    await tick(2000);
    expect(streams).toHaveLength(1);
    const idle = { profile: 'doc', sessionId: 's1', active: false, stub: { ...STUB, unfinished: true } };
    rerender(idle);
    expect(result.current.turn?.assistant).toBe('Recovered answer');
    rerender({ ...idle, stub: { ...STUB, at: 9 } });
    expect(result.current.turn).toBeNull();
    rerender(idle);
    expect(result.current.turn).toBeNull();
  });

  it('starts fresh if the next prompt arrives before the session goes idle', () => {
    const { result, rerender } = mount();
    const { handlers } = streams[0];
    act(() => {
      handlers.onFrame({ event: 'reply', text: 'First answer' });
      handlers.onError({ code: -32003, message: 'Not saved', data: { code: 'save_failed' } });
    });
    const next = { user: 'Next question', at: 9 };
    rerender({ profile: 'doc', sessionId: 's1', active: true, stub: next });
    expect(result.current.turn).toMatchObject({ ...next, assistant: '', pending: true });
    expect(result.current.turn.error).toBeFalsy();
    expect(streams).toHaveLength(2);
  });

  it('drops a failed answer when another connection has an identical stub', () => {
    const { result, rerender } = mount();
    const { handlers } = streams[0];
    act(() => {
      handlers.onFrame({ event: 'reply', text: 'Private answer' });
      handlers.onError({ code: -32003, message: 'Not saved', data: { code: 'save_failed' } });
    });
    endpoint = { id: 'e2' };
    rerender({ profile: 'doc', sessionId: 's1', active: false, stub: STUB });
    expect(result.current.turn).toBeNull();
  });

  it('refreshes the session once when the turn is done, and stops there', async () => {
    const onDone = vi.fn();
    mount({ onDone });
    await feed(streams[0], { event: 'done', seq: 4 });
    await act(async () => { streams[0].handlers.onDone({ event: 'done' }); });
    await tick(5000);
    expect(onDone).toHaveBeenCalledTimes(1);
    expect(streams).toHaveLength(1);
  });

  it('refreshes when the daemon says nothing is running any more', async () => {
    const onDone = vi.fn();
    mount({ onDone });
    await feed(streams[0], { event: 'follow_end', in_flight: false });
    expect(onDone).toHaveBeenCalledTimes(1);
    expect(streams[0].detach).toHaveBeenCalled();
  });

  it('reopens a dropped stream after the last frame it has', async () => {
    const { result } = mount();
    await feed(streams[0], { event: 'assistant_delta', text: 'one ', seq: 6 });
    await act(async () => { streams[0].handlers.onError({ code: -32002, message: 'connection closed before done', transport: true }); });
    await tick(1600);
    expect(streams[1].params.after_seq).toBe(6);
    await feed(streams[1], { event: 'assistant_delta', text: 'two', seq: 7 });
    expect(result.current.turn.assistant).toBe('one two');
  });

  it('keeps following past a turn-level error frame and shows its text', async () => {
    const { result } = mount();
    await act(async () => { streams[0].handlers.onError({ code: -32003, message: 'provider down', data: { event: 'error', seq: 9 } }); });
    await tick(1600);
    expect(result.current.turn.error).toBe('provider down');
    expect(streams[1].params.after_seq).toBe(9);
  });

  it('starts the turn over when the session moved on to a new one', async () => {
    const { result } = mount();
    await feed(streams[0], { event: 'assistant_delta', text: 'old', seq: 3 });
    await feed(streams[0], { event: 'follow_end', in_flight: true });
    expect(result.current.turn.assistant).toBe('');
    await tick(1600);
    expect(streams[1].params.after_seq).toBe(0);
  });

  it('polls the sidecar page by page on a daemon without host.chat.follow, and remembers it per connection', async () => {
    const page = (from, count) => Array.from({ length: count }, (_, i) => ({ seq: from + i, ts: 1, frame: { event: 'assistant_delta', text: 'x' } }));
    mockCall = vi.fn(async (method, params) => {
      if (params.after_seq === 0) return { events: page(1, 1000) };
      if (params.after_seq === 1000) return { events: [...page(1001, 2), { seq: 1003, frame: { event: 'done' } }] };
      return { events: [] };
    });
    const onDone = vi.fn();
    const first = mount({ onDone });
    await act(async () => { streams[0].handlers.onError({ code: -32601, message: 'method-not-found' }); });
    await tick(50);
    expect(mockCall.mock.calls.map(([, p]) => p.after_seq)).toEqual([0, 1000]);
    expect(first.result.current.turn.assistant).toHaveLength(1002);
    expect(onDone).toHaveBeenCalledTimes(1);
    first.unmount();

    mount({ sessionId: 's2' });
    await tick(50);
    expect(streams).toHaveLength(1);

    endpoint = { id: 'e2' };
    mount({ sessionId: 's3' });
    expect(streams).toHaveLength(2);
  });

  it('stops the running turn through its request id, and only once it knows it', async () => {
    const { result } = mount();
    expect(result.current.cancel()).toBe(false);
    await feed(streams[0], { event: 'follow_start', request_id: 'rid-7' });
    expect(result.current.cancel()).toBe(true);
    expect(mockCall).toHaveBeenCalledWith('host.chat.cancel', { request_id: 'rid-7' });
  });

  it('lets go of the stream without cancelling the turn when the chat is left', async () => {
    const { unmount } = mount();
    unmount();
    expect(streams[0].detach).toHaveBeenCalled();
    expect(streams[0].cancel).not.toHaveBeenCalled();
    expect(mockCall).not.toHaveBeenCalledWith('host.chat.cancel', expect.anything());
  });

  it('names the turn it holds when it reopens, and starts clean when the daemon answers with another turn', async () => {
    const { result } = mount();
    await feed(streams[0], { event: 'follow_start', request_id: 'turn-a' });
    await feed(streams[0], { event: 'tool_start', tool_id: 'old', name: 'old-turn-tool', seq: 5 });
    await act(async () => { streams[0].handlers.onError({ code: -32002, message: 'closed', transport: true }); });
    await tick(1600);
    expect(streams[1].params).toEqual({ profile: 'doc', session_id: 's1', after_seq: 5, turn_request_id: 'turn-a' });
    await feed(streams[1], { event: 'follow_start', request_id: 'turn-b' });
    await feed(streams[1], { event: 'tool_start', tool_id: 'new', name: 'new-turn-tool', seq: 1 });
    expect(result.current.turn.tools.map((t) => t.name)).toEqual(['new-turn-tool']);
    result.current.cancel();
    expect(mockCall).toHaveBeenCalledWith('host.chat.cancel', { request_id: 'turn-b' });
  });

  it('reopens a stream that went silent, heartbeats included, from the last frame', async () => {
    mount();
    await feed(streams[0], { event: 'assistant_delta', text: 'x', seq: 2 });
    await tick(10000);
    await feed(streams[0], { event: 'heartbeat' });
    await tick(12000);
    expect(streams).toHaveLength(1);
    await tick(6000);
    expect(streams[0].detach).toHaveBeenCalled();
    expect(streams).toHaveLength(2);
    expect(streams[1].params.after_seq).toBe(2);
  });

  it('shows the prompt of the stub the transcript holds now, not the one it started with', async () => {
    const { result, rerender } = mount();
    rerender({ profile: 'doc', sessionId: 's1', stub: { user: 'second question', at: 9 }, active: true });
    expect(result.current.turn).toMatchObject({ user: 'second question', at: 9 });
    expect(streams).toHaveLength(1);
  });

  it('refreshes the transcript when the session moved on to another turn', async () => {
    const onDone = vi.fn();
    mount({ onDone });
    await feed(streams[0], { event: 'follow_end', in_flight: true });
    expect(onDone).toHaveBeenCalledTimes(1);
    await tick(1600);
    expect(streams).toHaveLength(2);
  });

  it('while polling an older daemon, Stop works and a turn that ended without done is refreshed', async () => {
    let round = 0;
    mockCall = vi.fn(async (method) => {
      if (method !== 'host.chat.events_since') return {};
      round += 1;
      return round === 1
        ? { in_flight: true, events: [{ seq: 1, request_id: 'rid-poll', frame: { event: 'assistant_delta', text: 'half' } }] }
        : { in_flight: false, events: [] };
    });
    const onDone = vi.fn();
    const { result } = mount({ onDone });
    await act(async () => { streams[0].handlers.onError({ code: -32601, message: 'method-not-found' }); });
    await tick(30);
    expect(result.current.cancel()).toBe(true);
    expect(mockCall).toHaveBeenCalledWith('host.chat.cancel', { request_id: 'rid-poll' });
    expect(onDone).not.toHaveBeenCalled();
    await tick(1300);
    expect(onDone).toHaveBeenCalledTimes(1);
  });

  it('waits longer between attempts while the daemon stays unreachable, and polls on a refusal that will not go away', async () => {
    mount();
    const drop = () => act(async () => { streams[streams.length - 1].handlers.onError({ code: -32001, message: 'connection failed', transport: true }); });
    await drop();
    await tick(1600);
    expect(streams).toHaveLength(2);
    await drop();
    await tick(1600);
    expect(streams).toHaveLength(2);
    await tick(1500);
    expect(streams).toHaveLength(3);
    await drop();
    await tick(5900);
    expect(streams).toHaveLength(3);
    await tick(200);
    expect(streams).toHaveLength(4);

    await act(async () => { streams[3].handlers.onError({ code: -32004, message: 'not-found' }); });
    await tick(30);
    expect(mockCall).toHaveBeenCalledWith('host.chat.events_since', expect.objectContaining({ session_id: 's1' }));
    await tick(20000);
    expect(streams).toHaveLength(4);
  });

  it('survives a stream that fails before it is even returned, and still retries', async () => {
    let failNext = true;
    const realStreams = streams;
    const original = vi.fn();
    const mod = await import('../lib/EndpointContext');
    const spy = vi.spyOn(mod, 'useEndpoint').mockImplementation(() => ({ endpoint, call: mockCall, callStream: (method, params, handlers) => {
      const handle = { method, params, handlers, detach: original, cancel: vi.fn() };
      realStreams.push(handle);
      if (failNext) {
        failNext = false;
        handlers.onError({ code: -32001, message: 'held', transport: true });
      }
      return handle;
    } }));
    try {
      const { result } = mount();
      expect(result.current.turn.pending).toBe(true);
      await tick(1600);
      expect(streams).toHaveLength(2);
      await feed(streams[1], { event: 'assistant_delta', text: 'ok', seq: 1 });
      expect(result.current.turn.assistant).toBe('ok');
    } finally {
      spy.mockRestore();
    }
  });

  it('ignores late frames of a stream it already replaced', async () => {
    const { result } = mount();
    await feed(streams[0], { event: 'assistant_delta', text: 'a', seq: 1 });
    await tick(16000);
    expect(streams).toHaveLength(2);
    await feed(streams[0], { event: 'assistant_delta', text: 'GHOST', seq: 2 });
    await act(async () => { streams[0].handlers.onError({ code: -32002, message: 'closed', transport: true }); });
    await tick(2000);
    expect(result.current.turn.assistant).toBe('a');
    expect(streams).toHaveLength(2);
  });

  it('keeps following after the turn is interrupted, until the daemon closes it', async () => {
    const onDone = vi.fn();
    mount({ onDone });
    await feed(streams[0], { event: 'interrupted', seq: 4 });
    await act(async () => { streams[0].handlers.onDone({ event: 'interrupted' }); });
    expect(onDone).not.toHaveBeenCalled();
    await tick(1600);
    expect(streams[1].params.after_seq).toBe(4);
    await feed(streams[1], { event: 'follow_end', in_flight: false });
    expect(onDone).toHaveBeenCalledTimes(1);
  });

  it('while polling, starts over when the records belong to a new turn and shows a turn error', async () => {
    let round = 0;
    mockCall = vi.fn(async (method, params) => {
      if (method !== 'host.chat.events_since') return {};
      round += 1;
      if (round === 1) return { in_flight: true, events: [{ seq: 5, request_id: 'turn-a', frame: { event: 'assistant_delta', text: 'old' } }] };
      if (round === 2) return { in_flight: true, events: [{ seq: 6, request_id: 'turn-b', frame: { event: 'assistant_delta', text: 'late' } }] };
      if (params.after_seq === 0) return { in_flight: true, events: [
        { seq: 1, request_id: 'turn-b', frame: { event: 'assistant_delta', text: 'new' } },
        { seq: 2, request_id: 'turn-b', frame: { event: 'error', text: 'provider down' } },
      ] };
      return { in_flight: true, events: [] };
    });
    const { result } = mount();
    await act(async () => { streams[0].handlers.onError({ code: -32601, message: 'method-not-found' }); });
    await tick(30);
    expect(result.current.turn.assistant).toBe('old');
    await tick(1300);
    expect(result.current.turn.assistant).toBe('new');
    expect(result.current.turn.error).toBe('provider down');
  });
});
