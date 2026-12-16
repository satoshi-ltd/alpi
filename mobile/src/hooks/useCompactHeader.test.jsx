import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render } from '@testing-library/react';

const h = vi.hoisted(() => ({ os: 'ios', visible: false, dims: { width: 390, height: 844, fontScale: 1 }, subs: [], removed: 0 }));

vi.mock('react-native', () => {
  const listen = (source) => (event, fn) => {
    const sub = { event: `${source}:${event}`, fn, remove: () => { h.removed += 1; } };
    h.subs.push(sub);
    return sub;
  };
  return {
    Keyboard: { addListener: listen('keyboard'), isVisible: () => h.visible },
    AppState: { addEventListener: listen('app') },
    Dimensions: { addEventListener: listen('dims') },
    Platform: { get OS() { return h.os; } },
    useWindowDimensions: () => h.dims,
  };
});

import { useCompactHeader } from './useCompactHeader';

function Probe({ scale }) {
  return <span data-testid="form">{useCompactHeader(scale) ? 'row' : 'stack'}</span>;
}

const emit = (event, arg) => act(() => h.subs.filter((s) => s.event === event).forEach((s) => s.fn(arg)));

beforeEach(() => {
  h.os = 'ios';
  h.visible = false;
  h.dims = { width: 390, height: 844, fontScale: 1 };
  h.subs = [];
  h.removed = 0;
});
afterEach(cleanup);

describe('useCompactHeader', () => {
  it.each([
    ['ios', 'keyboardWillShow', 'keyboardWillHide'],
    ['android', 'keyboardDidShow', 'keyboardDidHide'],
  ])('follows the keyboard on %s', (os, show, hide) => {
    h.os = os;
    const { getByTestId } = render(<Probe />);
    expect(getByTestId('form').textContent).toBe('stack');
    emit(`keyboard:${show}`);
    expect(getByTestId('form').textContent).toBe('row');
    emit(`keyboard:${hide}`);
    expect(getByTestId('form').textContent).toBe('stack');
  });

  it('starts condensed when the keyboard is already up, and resyncs on resume and on a size change', () => {
    h.visible = true;
    const { getByTestId } = render(<Probe />);
    expect(getByTestId('form').textContent).toBe('row');
    h.visible = false;
    emit('app:change', 'background');
    expect(getByTestId('form').textContent).toBe('row');
    emit('app:change', 'active');
    expect(getByTestId('form').textContent).toBe('stack');
    h.visible = true;
    emit('dims:change');
    expect(getByTestId('form').textContent).toBe('row');
  });

  it('condenses in landscape and at accessibility sizes, counting the app text size too', () => {
    h.dims = { width: 844, height: 390, fontScale: 1 };
    const landscape = render(<Probe />);
    expect(landscape.getByTestId('form').textContent).toBe('row');
    landscape.unmount();
    h.dims = { width: 390, height: 844, fontScale: 1.2 };
    const app = render(<Probe scale={1.2} />);
    expect(app.getByTestId('form').textContent).toBe('row');
  });

  it('settles on the did events on iOS, so a size change read between will and did cannot leave the wrong form', () => {
    const { getByTestId } = render(<Probe />);
    emit('keyboard:keyboardWillShow');
    emit('dims:change');
    expect(getByTestId('form').textContent).toBe('stack');
    emit('keyboard:keyboardDidShow');
    expect(getByTestId('form').textContent).toBe('row');
    h.visible = true;
    emit('keyboard:keyboardWillHide');
    emit('dims:change');
    expect(getByTestId('form').textContent).toBe('row');
    emit('keyboard:keyboardDidHide');
    expect(getByTestId('form').textContent).toBe('stack');
  });

  it.each([['ios', 6], ['android', 4]])('removes its listeners on unmount on %s', (os, expected) => {
    h.os = os;
    const view = render(<Probe />);
    const count = h.subs.length;
    view.unmount();
    expect(count).toBe(expected);
    expect(h.removed).toBe(expected);
  });
});
