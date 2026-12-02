import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, renderHook, waitFor } from '@testing-library/react';

vi.mock('../theme/ThemeContext', () => ({ useTheme: () => ({ colors: { accent: '#14110c' } }) }));

import { unlandedPosts } from '../features/chat/optimisticPosts';
import { EndpointContext } from '../lib/EndpointContext';
import {
  FRESH_MS, RECONCILE_MS, TRANSCRIPT_CATCH_UP_PAGES, TRANSCRIPT_LIMIT, _resetDaemonDataCache, useWorkgroupTranscript,
} from './useDaemonData';

const TAIL = { profile: 'doc', wg_id: 'alpha', tail: true, limit: TRANSCRIPT_LIMIT };
const after = (seq) => ({ profile: 'doc', wg_id: 'alpha', after_seq: seq, limit: TRANSCRIPT_LIMIT });
const post = (seq, body = `post ${seq}`) => ({ seq, from: '@doc', from_pubkey: 'pk-doc', body, at: seq });
const run = (from, to) => Array.from({ length: to - from + 1 }, (_, i) => post(from + i));
const reply = (posts, cursor) => ({ posts, next_seq: posts.length ? posts[posts.length - 1].seq : cursor, limit: TRANSCRIPT_LIMIT });

function mount(call) {
  const wrapper = ({ children }) => (
    <EndpointContext.Provider value={{ endpoint: { id: 'ep', name: 'ep' }, call }}>{children}</EndpointContext.Provider>
  );
  return renderHook(() => useWorkgroupTranscript('doc', 'alpha'), { wrapper });
}

async function opened(daemon) {
  const call = vi.fn(async (_method, params) => daemon(params));
  const view = mount(call);
  await waitFor(() => expect(view.result.current.data?.posts?.length).toBeGreaterThan(0));
  await waitFor(() => expect(view.result.current.loading).toBe(false));
  return { call, ...view };
}

const paramsOf = (call) => call.mock.calls.map((c) => c[1]);

beforeEach(() => {
  _resetDaemonDataCache();
});

describe('an open workgroup reads only the posts it does not have', () => {
  it('opens on the tail and then asks for what follows the last post', async () => {
    const log = run(1, 3);
    const daemon = (params) => (params.after_seq == null ? reply([...log]) : reply(log.filter((p) => p.seq > params.after_seq), params.after_seq));
    const { call, result } = await opened(daemon);
    expect(paramsOf(call)).toEqual([TAIL]);
    const before = result.current.data.posts;

    log.push(post(4));
    let read;
    await act(async () => { read = await result.current.invalidate(); });

    expect(paramsOf(call)).toEqual([TAIL, after(3)]);
    expect(result.current.data.posts.map((p) => p.seq)).toEqual([1, 2, 3, 4]);
    before.forEach((known, i) => expect(result.current.data.posts[i]).toBe(known));
    expect(read.posts.map((p) => p.seq)).toEqual([1, 2, 3, 4]);
  });

  it('hands the whole transcript to the optimistic prune, so a post that landed earlier still clears', async () => {
    const log = [post(1, 'hello'), post(2, 'mine')];
    const daemon = (params) => (params.after_seq == null ? reply([...log]) : reply(log.filter((p) => p.seq > params.after_seq), params.after_seq));
    const { result } = await opened(daemon);
    const optimistic = [{ seq: -1, from_pubkey: 'pk-doc', body: 'mine', pending: true }, { seq: -2, from_pubkey: 'pk-doc', body: 'not yet', pending: true }];

    log.push(post(3, 'other'));
    let read;
    await act(async () => { read = await result.current.refresh(); });

    expect(unlandedPosts(optimistic, read).map((p) => p.body)).toEqual(['not yet']);
  });

  it('keeps the same transcript object when nothing new was posted', async () => {
    const daemon = (params) => (params.after_seq == null ? reply(run(1, 3)) : reply([], params.after_seq));
    const { result } = await opened(daemon);
    const before = result.current.data;

    await act(async () => { await result.current.invalidate(); });

    expect(result.current.data).toBe(before);
  });

  it('reads the whole tail again when the daemon ignores after_seq, keeping the posts that did not change', async () => {
    const log = run(1, 3);
    const daemon = () => reply(log.map((p) => ({ ...p })));
    const { call, result } = await opened(daemon);
    const before = result.current.data.posts;

    log[1] = post(2, 'edited');
    log.push(post(4));
    await act(async () => { await result.current.invalidate(); });

    expect(paramsOf(call)).toEqual([TAIL, after(3), TAIL]);
    expect(result.current.data.posts.map((p) => p.body)).toEqual(['post 1', 'edited', 'post 3', 'post 4']);
    expect(result.current.data.posts[0]).toBe(before[0]);
    expect(result.current.data.posts[2]).toBe(before[2]);
  });

  it('reads the whole tail again when the reply carries no next_seq', async () => {
    const daemon = (params) => (params.after_seq == null ? reply(run(1, 4)) : { posts: [post(4)] });
    const { call, result } = await opened(daemon);

    await act(async () => { await result.current.invalidate(); });

    expect(paramsOf(call)).toEqual([TAIL, after(4), TAIL]);
    expect(result.current.data.posts.map((p) => p.seq)).toEqual([1, 2, 3, 4]);
  });

  it('reads the whole tail when the daemon refuses the parameters', async () => {
    const daemon = (params) => {
      if (params.after_seq != null) throw Object.assign(new Error('invalid-params'), { code: -32602 });
      return reply(run(1, 2));
    };
    const { call, result } = await opened(daemon);

    await act(async () => { await result.current.invalidate(); });

    expect(paramsOf(call)).toEqual([TAIL, after(2), TAIL]);
    expect(result.current.error).toBe(null);
  });

  it('pages until it has caught up with a gap larger than one reply', async () => {
    const log = run(1, 3);
    const daemon = (params) => (params.after_seq == null
      ? reply(log.slice(-TRANSCRIPT_LIMIT))
      : reply(log.filter((p) => p.seq > params.after_seq).slice(0, TRANSCRIPT_LIMIT), params.after_seq));
    const { call, result } = await opened(daemon);

    log.push(...run(4, 3 + TRANSCRIPT_LIMIT + 50));
    await act(async () => { await result.current.invalidate(); });

    expect(paramsOf(call)).toEqual([TAIL, after(3), after(3 + TRANSCRIPT_LIMIT)]);
    expect(result.current.data.posts.map((p) => p.seq)).toEqual(log.map((p) => p.seq));
  });

  it('gives up paging and reads the tail when the gap is too large', async () => {
    const log = run(1, 3);
    const daemon = (params) => (params.after_seq == null
      ? reply(log.slice(-TRANSCRIPT_LIMIT))
      : reply(log.filter((p) => p.seq > params.after_seq).slice(0, TRANSCRIPT_LIMIT), params.after_seq));
    const { call, result } = await opened(daemon);

    log.push(...run(4, 3 + TRANSCRIPT_LIMIT * (TRANSCRIPT_CATCH_UP_PAGES + 1)));
    await act(async () => { await result.current.invalidate(); });

    const asked = paramsOf(call);
    expect(asked).toHaveLength(1 + TRANSCRIPT_CATCH_UP_PAGES + 1);
    expect(asked[asked.length - 1]).toEqual(TAIL);
    expect(result.current.data.posts).toHaveLength(TRANSCRIPT_LIMIT);
    expect(result.current.data.posts[TRANSCRIPT_LIMIT - 1].seq).toBe(log[log.length - 1].seq);
  });

  it('reload reads the whole tail, so an edit to a known post is not lost', async () => {
    const log = run(1, 3);
    const daemon = (params) => (params.after_seq == null ? reply(log.map((p) => ({ ...p }))) : reply([], params.after_seq));
    const { call, result } = await opened(daemon);
    const before = result.current.data.posts;

    log[0] = post(1, 'rewritten');
    await act(async () => { await result.current.reload(); });

    expect(paramsOf(call)).toEqual([TAIL, TAIL]);
    expect(result.current.data.posts[0].body).toBe('rewritten');
    expect(result.current.data.posts[1]).toBe(before[1]);
  });

  it('reopening the workgroup reads the whole tail over the cached transcript', async () => {
    const daemon = (params) => (params.after_seq == null ? reply(run(1, 3)) : reply([], params.after_seq));
    const first = await opened(daemon);
    first.unmount();

    const clock = vi.spyOn(Date, 'now').mockReturnValue(Date.now() + FRESH_MS + 1);
    try {
      const call = vi.fn(async (_method, params) => daemon(params));
      const second = mount(call);
      expect(second.result.current.data.posts).toHaveLength(3);
      await waitFor(() => expect(call).toHaveBeenCalledTimes(1));
      expect(paramsOf(call)).toEqual([TAIL]);
    } finally {
      clock.mockRestore();
    }
  });
});

describe('a read no event asked for re-reads the posts already loaded', () => {
  afterEach(() => vi.useRealTimers());

  it('the minute reconcile reads the whole tail, so a post that failed to decrypt heals', async () => {
    vi.useFakeTimers();
    const log = [post(1), post(2, '[decrypt failed: no key]')];
    const call = vi.fn(async (_method, params) => (params.after_seq == null ? reply(log.map((p) => ({ ...p }))) : reply([], params.after_seq)));
    const { result } = mount(call);
    await act(async () => { await vi.advanceTimersByTimeAsync(0); });
    const before = result.current.data.posts;
    expect(before[1].body).toBe('[decrypt failed: no key]');

    log[1] = post(2, 'readable now');
    await act(async () => { await vi.advanceTimersByTimeAsync(RECONCILE_MS); });

    expect(paramsOf(call)).toEqual([TAIL, TAIL]);
    expect(result.current.data.posts[1].body).toBe('readable now');
    expect(result.current.data.posts[0]).toBe(before[0]);
  });
});
