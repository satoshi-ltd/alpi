import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, renderHook, screen } from '@testing-library/react';

vi.unmock('./Pressable.jsx');

const h = vi.hoisted(() => ({ reduce: false, timings: [] }));

vi.mock('react-native', () => {
  const Pressable = ({ children, style, onPressIn, onPressOut, disabled, accessibilityLabel, unstable_pressDelay }) =>
    React.createElement('div', {
      role: 'button',
      'aria-disabled': disabled ? 'true' : undefined,
      'aria-label': accessibilityLabel,
      'data-delay': unstable_pressDelay ?? '',
      'data-style': JSON.stringify(style),
      onMouseDown: onPressIn,
      onMouseUp: onPressOut,
    }, children);
  return { Pressable };
});

vi.mock('react-native-reanimated', () => ({
  default: { createAnimatedComponent: (C) => C },
  useSharedValue: (v) => React.useRef({ value: v }).current,
  useAnimatedStyle: (fn) => fn(),
  withTiming: (to, config) => { h.timings.push({ kind: 'timing', to, config }); return to; },
  withSpring: (to, config) => { h.timings.push({ kind: 'spring', to, config }); return to; },
}));

vi.mock('../lib/reduceMotion', () => ({ useReduceMotion: () => h.reduce }));

import { PRESS_DELAY_MS, Pressable, useSquash } from './Pressable';
import { POP_SPRING } from '../lib/springs';
import { motion } from '../theme/tokens';
import { motionTokens } from '../../../common/tokens.mjs';

beforeEach(() => {
  h.reduce = false;
  h.timings.length = 0;
});
afterEach(cleanup);

const styleOf = () => JSON.parse(screen.getByRole('button').getAttribute('data-style'));

describe('the shared Pressable', () => {
  it('reads its press from the shared tokens', () => {
    expect(motion.press).toEqual(motionTokens.press);
    expect(motion.press.scale).toBe(0.98);
  });

  it('sinks on the press curve and springs back on the pop spring', () => {
    render(<Pressable accessibilityLabel="Save" onPress={() => {}} />);
    act(() => fireEvent.mouseDown(screen.getByRole('button')));
    expect(h.timings.at(-1)).toEqual({ kind: 'timing', to: 1, config: { duration: motion.press.ms } });
    act(() => fireEvent.mouseUp(screen.getByRole('button')));
    expect(h.timings.at(-1)).toEqual({ kind: 'spring', to: 0, config: POP_SPRING });
  });

  it('resolves a style function with the pressed state and adds the scale after its own transform', () => {
    render(<Pressable accessibilityLabel="Save" onPress={() => {}} style={({ pressed }) => ({ backgroundColor: pressed ? 'grey' : 'white', transform: [{ rotate: '90deg' }] })} />);
    let [own, sink] = styleOf();
    expect(own.backgroundColor).toBe('white');
    expect(sink.transform).toEqual([{ rotate: '90deg' }, { scale: 1 }]);
    act(() => fireEvent.mouseDown(screen.getByRole('button')));
    [own, sink] = styleOf();
    expect(own.backgroundColor).toBe('grey');
    expect(sink.transform.at(-1).scale).toBeCloseTo(motion.press.scale, 5);
  });

  it('still calls the caller’s own press handlers', () => {
    const onPressIn = vi.fn();
    const onPressOut = vi.fn();
    render(<Pressable accessibilityLabel="Save" onPressIn={onPressIn} onPressOut={onPressOut} />);
    act(() => fireEvent.mouseDown(screen.getByRole('button')));
    act(() => fireEvent.mouseUp(screen.getByRole('button')));
    expect(onPressIn).toHaveBeenCalledTimes(1);
    expect(onPressOut).toHaveBeenCalledTimes(1);
  });

  it('stays still under reduced motion', () => {
    h.reduce = true;
    render(<Pressable accessibilityLabel="Save" onPress={() => {}} />);
    act(() => fireEvent.mouseDown(screen.getByRole('button')));
    expect(h.timings.filter((t) => t.kind === 'timing')).toHaveLength(0);
    expect(styleOf()[1].transform.at(-1).scale).toBe(1);
  });

  it('stays still when disabled even if a press reaches it', () => {
    render(<Pressable accessibilityLabel="Off" onPress={() => {}} disabled />);
    act(() => fireEvent.mouseDown(screen.getByRole('button')));
    expect(h.timings.filter((t) => t.kind === 'timing')).toHaveLength(0);
    expect(styleOf()[1].transform.at(-1).scale).toBe(1);
  });

  it('waits a beat before sinking so a scroll start does not sink the row under the finger', () => {
    render(<Pressable accessibilityLabel="Save" onPress={() => {}} />);
    expect(screen.getByRole('button').getAttribute('data-delay')).toBe(String(PRESS_DELAY_MS));
    cleanup();
    render(<Pressable accessibilityLabel="Save" onPress={() => {}} unstable_pressDelay={0} />);
    expect(screen.getByRole('button').getAttribute('data-delay')).toBe('0');
  });

  it.each([
    ['a long-press-only surface', { onLongPress: () => {} }],
    ['a veil hidden from accessibility', { onPress: () => {}, accessible: false }],
    ['an explicit opt-out', { onPress: () => {}, sink: false }],
  ])('does not sink %s', (_, props) => {
    render(<Pressable accessibilityLabel="Surface" {...props} />);
    act(() => fireEvent.mouseDown(screen.getByRole('button')));
    expect(h.timings.filter((t) => t.kind === 'timing')).toHaveLength(0);
    expect(styleOf()[1]).toEqual({});
    expect(screen.getByRole('button').getAttribute('data-delay')).toBe('');
  });

  it('keeps the pressed state for a surface that does not sink', () => {
    render(<Pressable accessibilityLabel="Bubble" sink={false} onLongPress={() => {}} style={({ pressed }) => ({ opacity: pressed ? 0.5 : 1 })} />);
    act(() => fireEvent.mouseDown(screen.getByRole('button')));
    expect(styleOf()[0].opacity).toBe(0.5);
  });
});

describe('the tile squash', () => {
  it('squashes onto its base by the shared amounts and springs back on pop', () => {
    const { result, rerender } = renderHook(() => useSquash());
    expect(result.current.style.transformOrigin).toBe('bottom');
    expect(result.current.style.transform).toEqual([{ scaleX: 1 }, { scaleY: 1 }]);
    act(() => result.current.pressIn());
    rerender();
    const [x, y] = result.current.style.transform;
    expect(x.scaleX).toBeCloseTo(motion.press.squash.x, 5);
    expect(y.scaleY).toBeCloseTo(motion.press.squash.y, 5);
    act(() => result.current.pressOut());
    expect(h.timings.at(-1)).toEqual({ kind: 'spring', to: 0, config: POP_SPRING });
  });
});

describe('one press on every pressable', () => {
  it('leaves no file importing React Native’s own Pressable', async () => {
    const { readdirSync, readFileSync, statSync } = await import('node:fs');
    const { join } = await import('node:path');
    const root = join(import.meta.dirname, '..', '..');
    const walk = (dir) => readdirSync(dir).flatMap((name) => {
      const path = join(dir, name);
      if (statSync(path).isDirectory()) return name === 'node_modules' ? [] : walk(path);
      return /\.jsx?$/.test(name) && !/\.test\./.test(name) ? [path] : [];
    });
    const offenders = [...walk(join(root, 'src')), ...walk(join(root, 'app'))]
      .filter((f) => !f.endsWith('components/Pressable.jsx'))
      .filter((f) => {
        const src = readFileSync(f, 'utf8');
        return /import\s*\{[^}]*\bPressable\b[^}]*\}\s*from\s*'react-native'/.test(src) || /createAnimatedComponent\(\s*Pressable\s*\)/.test(src);
      })
      .map((f) => f.slice(root.length + 1));
    expect(offenders).toEqual([]);
  });
});
