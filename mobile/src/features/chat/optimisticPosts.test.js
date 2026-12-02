import { describe, expect, it } from 'vitest';

import { LANDED_WINDOW, postsOf, unlandedPosts } from './optimisticPosts.js';

const mine = { seq: -1, from_pubkey: 'local:doc', body: 'hola', pending: true };
const landed = { seq: 7, from_pubkey: 'local:doc', body: 'hola' };

describe('postsOf', () => {
  it('reads either transcript shape and tolerates a failed read', () => {
    expect(postsOf({ posts: [landed] })).toEqual([landed]);
    expect(postsOf({ messages: [landed] })).toEqual([landed]);
    expect(postsOf(null)).toEqual([]);
    expect(postsOf({ posts: 'nope' })).toEqual([]);
  });
});

describe('unlandedPosts', () => {
  it('keeps an optimistic post the transcript does not carry yet', () => {
    expect(unlandedPosts([mine], { posts: [] })).toEqual([mine]);
  });

  it('keeps everything when the refresh failed or never resolved', () => {
    expect(unlandedPosts([mine], null)).toEqual([mine]);
  });

  it('drops the optimistic copy once the same author and body are persisted', () => {
    expect(unlandedPosts([mine], { posts: [landed] })).toEqual([]);
  });

  it('keeps a same-body post from another author', () => {
    expect(unlandedPosts([mine], { posts: [{ ...landed, from_pubkey: 'peer' }] })).toEqual([mine]);
  });
});

describe('unlandedPosts over a long transcript', () => {
  const filler = (count) => Array.from({ length: count }, (_, i) => ({ seq: 100 + i, from_pubkey: 'pk-other', body: `post ${i}` }));

  it('keeps the echo of a body the author already posted beyond the newest window', () => {
    const old = { seq: 1, from_pubkey: 'local:doc', body: 'ok' };
    const again = { seq: -5, from_pubkey: 'local:doc', body: 'ok', pending: true };
    expect(unlandedPosts([again], { posts: [old, ...filler(LANDED_WINDOW)] })).toEqual([again]);
  });

  it('drops the echo once the post lands inside the newest window', () => {
    const again = { seq: -5, from_pubkey: 'local:doc', body: 'ok', pending: true };
    const landedNow = { seq: 999, from_pubkey: 'local:doc', body: 'ok' };
    expect(unlandedPosts([again], { posts: [...filler(LANDED_WINDOW), landedNow] })).toEqual([]);
  });
});
