import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render } from '@testing-library/react';

vi.mock('react-native', () => ({
  Modal: ({ visible, children }) => (visible ? React.createElement('div', { 'data-modal': true }, children) : null),
  StyleSheet: { absoluteFill: {} },
  View: () => React.createElement('i', { 'data-cover': true }),
}));

import { Modal } from './lockedModal';
import { setLockState } from './lockState';

afterEach(() => {
  cleanup();
  setLockState({ enabled: false, locked: false, covered: false });
});

describe('lockedModal', () => {
  it('closes an open sheet while locked and brings it back after', () => {
    const { queryByText } = render(<Modal visible><span>allow once</span></Modal>);
    expect(queryByText('allow once')).toBeTruthy();
    act(() => setLockState({ locked: true }));
    expect(queryByText('allow once')).toBeNull();
    act(() => setLockState({ locked: false }));
    expect(queryByText('allow once')).toBeTruthy();
  });

  it('only covers an open sheet while the app is inactive, so its content and input survive', () => {
    const { queryByText, container } = render(<Modal visible><span>draft</span></Modal>);
    act(() => setLockState({ covered: true }));
    expect(queryByText('draft')).toBeTruthy();
    expect(container.querySelector('[data-cover]')).toBeTruthy();
    act(() => setLockState({ covered: false }));
    expect(container.querySelector('[data-cover]')).toBeNull();
  });

  it('never opens a closed one', () => {
    const { queryByText } = render(<Modal visible={false}><span>x</span></Modal>);
    expect(queryByText('x')).toBeNull();
  });
});

describe('every screen goes through lockedModal', () => {
  it('imports no Modal straight from react-native, so no sheet stays above the lock', async () => {
    const { readdirSync, readFileSync, statSync } = await import('node:fs');
    const { join } = await import('node:path');
    const root = join(__dirname, '..', '..');
    const offenders = [];
    const walk = (dir) => {
      for (const name of readdirSync(dir)) {
        if (name === 'node_modules') continue;
        const p = join(dir, name);
        if (statSync(p).isDirectory()) walk(p);
        else if (/\.jsx?$/.test(name) && !/\.test\./.test(name) && !p.endsWith('lockedModal.jsx')) {
          const src = readFileSync(p, 'utf8');
          const named = [...src.matchAll(/import\s*\{([^}]*)\}\s*from\s*['"]react-native['"]/g)].some((m) => /\bModal\b/.test(m[1]));
          const viaNamespace = /import\s+\*\s+as\s+(\w+)\s+from\s+['"]react-native['"]/.exec(src);
          if (named || (viaNamespace && new RegExp(`\\b${viaNamespace[1]}\\.Modal\\b`).test(src))) offenders.push(p);
        }
      }
    };
    walk(join(root, 'src'));
    walk(join(root, 'app'));
    expect(offenders).toEqual([]);
  });
});
