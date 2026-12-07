import { beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('expo-notifications', () => ({
  getLastNotificationResponseAsync: vi.fn(async () => null),
  addNotificationResponseReceivedListener: vi.fn(() => ({ remove: vi.fn() })),
}));

vi.mock('../../components/Toast', () => ({ useToast: () => () => {} }));
vi.mock('../../lib/appLock', () => ({ unlockForAction: async () => true }));

import { APPROVAL_ACTIONS } from './kinds';
import {
  applyResponse,
  isForeignConnection,
  isRootLink,
  requestFromResponse,
  resolveConnection,
  respondFromNotification,
  routeFromResponse,
  STALE_REQUEST_TOAST,
} from './deeplink';

function responseWith(data) {
  return { notification: { request: { content: { data } } } };
}

describe('routeFromResponse', () => {
  it('extracts link + connectionId from notification data', () => {
    expect(routeFromResponse(responseWith({ link: '/wg/abc', connectionId: 'c2' }))).toEqual({
      link: '/wg/abc',
      connectionId: 'c2',
    });
  });

  it('falls back to root link and empty connectionId when missing', () => {
    expect(routeFromResponse(responseWith({}))).toEqual({ link: '/', connectionId: '' });
    expect(routeFromResponse(null)).toEqual({ link: '/', connectionId: '' });
  });

  it('ignores non-string link/connectionId', () => {
    expect(routeFromResponse(responseWith({ link: 42, connectionId: {} }))).toEqual({
      link: '/',
      connectionId: '',
    });
  });
});

describe('isForeignConnection', () => {
  it('is true only when both ids are set and differ', () => {
    expect(isForeignConnection('a', 'b')).toBe(true);
    expect(isForeignConnection('a', 'a')).toBe(false);
    expect(isForeignConnection('a', '')).toBe(false);
    expect(isForeignConnection(null, 'b')).toBe(false);
    expect(isForeignConnection(undefined, undefined)).toBe(false);
  });
});

describe('applyResponse', () => {
  let setActive;
  let push;
  beforeEach(() => {
    setActive = vi.fn(async () => {});
    push = vi.fn();
  });

  it('switches the originating connection before navigating', async () => {
    const order = [];
    setActive = vi.fn(async () => { order.push('setActive'); });
    push = vi.fn(() => { order.push('push'); });
    await applyResponse(responseWith({ link: '/chat/vera', connectionId: 'c2' }), { setActive, push });
    expect(setActive).toHaveBeenCalledWith('c2');
    expect(push).toHaveBeenCalledWith('/chat/vera?connectionId=c2');
    expect(order).toEqual(['setActive', 'push']);
  });

  it('navigates without switching when no connectionId', async () => {
    await applyResponse(responseWith({ link: '/outputs' }), { setActive, push });
    expect(setActive).not.toHaveBeenCalled();
    expect(push).toHaveBeenCalledWith('/outputs');
  });

  it('fails closed: does NOT navigate when setActive rejects (connection gone)', async () => {
    setActive = vi.fn(async () => { throw new Error('unknown connection'); });
    await applyResponse(responseWith({ link: '/chat/x', connectionId: 'gone' }), { setActive, push });
    expect(setActive).toHaveBeenCalledWith('gone');
    expect(push).not.toHaveBeenCalled();
  });

  it('fails closed: does NOT navigate to a connection-scoped link with no way to switch', async () => {
    await applyResponse(responseWith({ link: '/chat/x', connectionId: 'c9' }), { setActive: undefined, push });
    expect(push).not.toHaveBeenCalled();
  });
});

function approvalResponse(actionIdentifier, data = {}) {
  return {
    actionIdentifier,
    notification: { request: { content: { data: { link: '/', connectionId: 'c2', kind: 'approval.request', requestId: 'req-1', ...data } } } },
  };
}

describe('requestFromResponse', () => {
  it('maps the two approval actions to their choices and a plain tap to none', () => {
    expect(requestFromResponse(approvalResponse('deny'))).toEqual({ domain: 'approval', requestId: 'req-1', choice: 'deny' });
    expect(requestFromResponse(approvalResponse('allow_once'))).toEqual({ domain: 'approval', requestId: 'req-1', choice: 'once' });
    expect(requestFromResponse(approvalResponse('expo.modules.notifications.actions.DEFAULT')).choice).toBeNull();
    expect(requestFromResponse(approvalResponse('constructor')).choice).toBeNull();
  });

  it('reads a clarification as a request with no inline answer', () => {
    const res = approvalResponse('allow_once', { kind: 'clarification.request', requestId: '', rawData: { request_id: 'ask-1' } });
    expect(requestFromResponse(res)).toEqual({ domain: 'clarification', requestId: 'ask-1', choice: null });
  });

  it('ignores every other kind', () => {
    expect(requestFromResponse(responseWith({ kind: 'wg.done', requestId: 'x' }))).toBeNull();
  });
});

describe('applyResponse with an actionable approval', () => {
  it('answers on the originating connection without opening a screen', async () => {
    const respond = vi.fn(async () => ({ ok: true }));
    const setActive = vi.fn(async () => {});
    const push = vi.fn();
    const focus = vi.fn();
    await applyResponse(approvalResponse('allow_once'), { setActive, push, respond, focus });
    expect(respond).toHaveBeenCalledWith('c2', 'req-1', 'once');
    expect(setActive).not.toHaveBeenCalled();
    expect(push).not.toHaveBeenCalled();
  });

  it('falls back to the sheet when the answer cannot be delivered', async () => {
    const respond = vi.fn(async () => { throw new Error('offline'); });
    const push = vi.fn();
    const focus = vi.fn();
    await applyResponse(approvalResponse('deny'), { setActive: vi.fn(async () => {}), push, respond, focus });
    expect(push).toHaveBeenCalledWith('/?connectionId=c2');
    expect(focus).toHaveBeenCalledWith('approval', 'req-1', 'c2');
  });

  it('opens the right sheet on a plain tap, after switching to its connection', async () => {
    const order = [];
    const setActive = vi.fn(async () => { order.push('setActive'); });
    const push = vi.fn(() => order.push('push'));
    const focus = vi.fn(() => order.push('focus'));
    await applyResponse(approvalResponse(undefined, { kind: 'clarification.request', requestId: 'ask-1' }), { setActive, push, focus, respond: vi.fn() });
    expect(focus).toHaveBeenCalledWith('clarification', 'ask-1', 'c2');
    expect(order).toEqual(['setActive', 'push', 'focus']);
  });
});

describe('an approval answered too late', () => {
  it('says so and opens the app where the user can see what happened', async () => {
    const notify = vi.fn();
    const push = vi.fn();
    const focus = vi.fn();
    const respond = vi.fn(async () => ({ ok: false, reason: 'request no longer pending' }));
    await applyResponse(approvalResponse('allow_once'), { setActive: vi.fn(async () => {}), push, respond, focus, notify });
    expect(notify).toHaveBeenCalledWith(STALE_REQUEST_TOAST);
    expect(push).toHaveBeenCalledWith('/?connectionId=c2');
    expect(focus).toHaveBeenCalledWith('approval', 'req-1', 'c2');
  });

  it('stays quiet on a delivered answer', async () => {
    const notify = vi.fn();
    await applyResponse(approvalResponse('deny'), { setActive: vi.fn(), push: vi.fn(), respond: vi.fn(async () => ({ ok: true })), notify });
    expect(notify).not.toHaveBeenCalled();
  });
});

describe('answering from a cold start', () => {
  const stored = { connections: [{ id: 'c2', name: 'casa' }] };

  it('reads the stored connections when the provider has not loaded them yet', async () => {
    const load = vi.fn(async () => stored);
    expect(await resolveConnection('c2', { connections: [], load })).toEqual({ id: 'c2', name: 'casa' });
    expect(load).toHaveBeenCalledTimes(1);
  });

  it('skips the store once the provider knows the connection', async () => {
    const load = vi.fn(async () => stored);
    expect(await resolveConnection('c2', { connections: [{ id: 'c2', name: 'live' }], load })).toEqual({ id: 'c2', name: 'live' });
    expect(load).not.toHaveBeenCalled();
  });

  it('answers on the stored connection, clears the banner and hands back the daemon reply', async () => {
    const call = vi.fn(async () => ({ ok: true }));
    const dismiss = vi.fn();
    const res = await respondFromNotification('c2', 'req-1', 'once', { connections: [], endpoint: null }, { call, load: async () => stored, dismiss });
    expect(call).toHaveBeenCalledWith({ id: 'c2', name: 'casa' }, 'host.approval.respond', { request_id: 'req-1', choice: 'once' });
    expect(dismiss).toHaveBeenCalledWith('req-1');
    expect(res).toEqual({ ok: true });
  });

  it('answers nothing when the app lock refuses, so a locked phone cannot approve from a notification', async () => {
    const call = vi.fn(async () => ({ ok: true }));
    const dismiss = vi.fn();
    await expect(respondFromNotification('c2', 'req-1', 'once', { connections: [], endpoint: null }, { call, load: async () => stored, dismiss, gate: async () => false }))
      .rejects.toThrow('locked');
    expect(call).not.toHaveBeenCalled();
    expect(dismiss).not.toHaveBeenCalled();
  });

  it('a refused unlock still opens the request behind the lock instead of answering it', async () => {
    const respond = vi.fn(async () => { throw new Error('locked'); });
    const push = vi.fn();
    const focus = vi.fn();
    const response = { actionIdentifier: Object.keys(APPROVAL_ACTIONS)[0], notification: { request: { content: { data: { kind: 'approval.request', requestId: 'r9', link: '/' } } } } };
    await applyResponse(response, { setActive: vi.fn(), push, respond, focus });
    expect(respond).toHaveBeenCalledTimes(1);
    expect(push).toHaveBeenCalled();
    expect(focus).toHaveBeenCalledWith('approval', 'r9', null);
  });

  it('fails loudly for a connection that no longer exists, so the sheet takes over', async () => {
    await expect(respondFromNotification('gone', 'req-1', 'deny', { connections: [] }, { call: vi.fn(), load: async () => stored, dismiss: vi.fn() }))
      .rejects.toThrow('unknown connection');
  });
});

describe('isRootLink', () => {
  it('recognises the inbox, with or without a connection, so a tap does not stack a second inbox', () => {
    expect(isRootLink('/')).toBe(true);
    expect(isRootLink('/?connectionId=c2')).toBe(true);
    expect(isRootLink('/chat/vera')).toBe(false);
    expect(isRootLink('/outputs/vera/abc')).toBe(false);
  });
});


describe('routeFromResponse re-checks the stored link on tap', () => {
  it('drops an external or query-carrying link saved in an older notification', async () => {
    const { routeFromResponse } = await import('./deeplink');
    const response = (link) => ({ notification: { request: { content: { data: { link, connectionId: 'c1' } } } } });
    expect(routeFromResponse(response('https://evil.example/')).link).toBe('/');
    expect(routeFromResponse(response('/pair?token=X')).link).toBe('/');
    expect(routeFromResponse(response('/chat/doc')).link).toBe('/chat/doc');
  });
});
