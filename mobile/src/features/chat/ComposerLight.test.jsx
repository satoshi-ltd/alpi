import React from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, render } from '@testing-library/react';

const h = vi.hoisted(() => ({ reduceMotion: false, appActive: true, mode: 'light', layout: null }));

vi.mock('../../lib/reduceMotion', () => ({ useReduceMotion: () => h.reduceMotion }));
vi.mock('../../lib/appActive', () => ({ useAppActive: () => h.appActive }));
vi.mock('../../theme/ThemeContext', () => ({ useTheme: () => ({ mode: h.mode, colors: { accent: '#14110c', ink3: '#6b6b6b' } }) }));
vi.mock('react-native-reanimated', async () => {
  const mock = await import('../../../tests/mocks/reanimated.js');
  const View = (props) => {
    if (props.testID === 'composer-light') h.layout = props.onLayout;
    return mock.default.View(props);
  };
  return { ...mock, default: { ...mock.default, View } };
});

import { state as motion } from '../../../tests/mocks/reanimated.js';
import { COMPOSER_LIGHT } from '../../../../common/composerLight.mjs';
import { LIFTS } from '../../../../common/lift.mjs';
import { radii } from '../../theme/tokens';
import { ComposerLight, HALO_PAD, HALO_WIDTH, LightRing, ringGeometry } from './ComposerLight';

const BLUE = '#3899e2';
const rects = (container) => [...container.querySelectorAll('rect')];
const node = (container, id) => container.querySelector(`[testid="${id}"]`);
const strokes = (container) => rects(container).map((r) => r.getAttribute('stroke'));
const measure = (width, height) => act(() => h.layout({ nativeEvent: { layout: { width, height } } }));
const TRAVEL = { kind: 'travel', warm: false };

beforeEach(() => {
  h.reduceMotion = false;
  h.appActive = true;
  h.mode = 'light';
  h.layout = null;
  motion.timings.length = 0;
});

afterEach(cleanup);

describe('ringGeometry', () => {
  it('follows the sheet radius on a one-line pill and the perimeter of the rounded rectangle', () => {
    const g = ringGeometry(358, 56);
    expect(g.rx).toBe(radii.sheet - COMPOSER_LIGHT.width / 2);
    expect(g.rw).toBe(358 - COMPOSER_LIGHT.width);
    expect(g.rh).toBe(56 - COMPOSER_LIGHT.width);
    const expected = 2 * (g.rw - 2 * g.rx) + 2 * (g.rh - 2 * g.rx) + 2 * Math.PI * g.rx;
    expect(g.perimeter).toBeCloseTo(expected, 6);
  });

  it('never rounds more than half of the shorter side, and stays finite for a tiny box', () => {
    const g = ringGeometry(40, 20);
    expect(g.rx).toBeLessThanOrEqual((20 - COMPOSER_LIGHT.width) / 2);
    expect(Number.isFinite(g.perimeter)).toBe(true);
    expect(ringGeometry(2, 2).rx).toBeGreaterThanOrEqual(0);
  });
});

describe('LightRing', () => {
  const ring = (props) => render(<LightRing width={358} height={56} kind="travel" core="#3590d4" wash="#88b1fa" still={false} {...props} />);

  it('draws the wash, the dim track and the travelling arc with its glow for travel', () => {
    const { container } = ring();
    const all = rects(container);
    expect(all).toHaveLength(4);
    expect(all.filter((r) => r.getAttribute('stroke-dasharray'))).toHaveLength(2);
    expect(strokes(container)).toEqual(['#88b1fa', '#3590d4', '#3590d4', '#3590d4']);
  });

  it('draws the wash once, outside the rim, as wide as the desktop shadow', () => {
    const { container } = ring();
    const halo = rects(container)[0];
    expect(Number(halo.getAttribute('stroke-width'))).toBe(HALO_WIDTH);
    expect(Number(halo.getAttribute('x'))).toBe(HALO_PAD - HALO_WIDTH / 2);
    expect(Number(halo.getAttribute('width'))).toBe(358 + HALO_WIDTH);
    const rim = rects(container)[1];
    expect(Number(rim.getAttribute('x'))).toBe(HALO_PAD + COMPOSER_LIGHT.width / 2);
    expect(Number(rim.getAttribute('width'))).toBe(ringGeometry(358, 56).rw);
  });

  it('sizes the arc as the stated share of the way round, whatever the pill', () => {
    for (const [w, hgt] of [[358, 56], [358, 112], [520, 56]]) {
      const { container, unmount } = ring({ width: w, height: hgt });
      const arc = rects(container).find((r) => r.getAttribute('stroke-dasharray'));
      const [on, off] = arc.getAttribute('stroke-dasharray').split(' ').map(Number);
      expect(on + off).toBeCloseTo(ringGeometry(w, hgt).perimeter, 4);
      expect(on / (on + off)).toBeCloseTo(COMPOSER_LIGHT.arc, 6);
      unmount();
    }
  });

  it('leaves room around the pill, so the wash is not clipped', () => {
    const { container } = ring();
    expect(container.querySelector('svg').getAttribute('width')).toBe(String(358 + HALO_PAD * 2));
    expect(container.querySelector('svg').getAttribute('height')).toBe(String(56 + HALO_PAD * 2));
  });

  it('runs one lap per loop for travel and nothing for a steady ring', () => {
    ring();
    expect(motion.timings).toEqual([{ to: 1, duration: COMPOSER_LIGHT.lapMs }]);
    cleanup();
    motion.timings.length = 0;
    ring({ kind: 'steady' });
    expect(motion.timings).toEqual([]);
  });

  it('keeps its place in the lap when the pill changes size', () => {
    const { rerender } = ring();
    expect(motion.timings).toHaveLength(1);
    rerender(<LightRing width={358} height={96} kind="travel" core="#3590d4" wash="#88b1fa" still={false} />);
    rerender(<LightRing width={300} height={96} kind="travel" core="#3590d4" wash="#88b1fa" still={false} />);
    expect(motion.timings).toHaveLength(1);
  });

  it('breathes between the low opacity and 1 for listening', () => {
    const { container } = ring({ kind: 'breathe' });
    expect(motion.timings.map((t) => t.to)).toEqual([COMPOSER_LIGHT.low, 1]);
    expect(motion.timings.every((t) => t.duration === COMPOSER_LIGHT.breatheMs / 2)).toBe(true);
    expect(rects(container)).toHaveLength(2);
  });

  it('draws the still form, a full ring and no animation, when asked', () => {
    for (const kind of ['travel', 'breathe']) {
      motion.timings.length = 0;
      const { container, unmount } = ring({ kind, still: true });
      expect(rects(container)).toHaveLength(2);
      expect(rects(container).some((r) => r.getAttribute('stroke-dasharray'))).toBe(false);
      expect(motion.timings).toEqual([]);
      unmount();
    }
  });
});

describe('ComposerLight', () => {
  it('is an overlay that takes no touch and is hidden from assistive tech', () => {
    const { container } = render(<ComposerLight light={TRAVEL} accent={BLUE} />);
    const overlay = node(container, 'composer-light');
    expect(overlay.getAttribute('pointer-events')).toBe('none');
    expect(overlay.getAttribute('importantforaccessibility')).toBe('no-hide-descendants');
  });

  it('fades in over the enter time, and not at all in the still form', () => {
    const live = render(<ComposerLight light={TRAVEL} accent={BLUE} />);
    expect(node(live.container, 'composer-light').getAttribute('data-entering')).toBe(`FadeIn:${COMPOSER_LIGHT.enterMs}`);
    live.unmount();
    h.reduceMotion = true;
    const still = render(<ComposerLight light={TRAVEL} accent={BLUE} />);
    expect(node(still.container, 'composer-light').getAttribute('data-entering')).toBeNull();
    still.unmount();
    h.reduceMotion = false;
    h.appActive = false;
    const inactive = render(<ComposerLight light={TRAVEL} accent={BLUE} />);
    expect(node(inactive.container, 'composer-light').getAttribute('data-entering')).toBeNull();
  });

  it('draws nothing until the pill has been measured, then the ring at the pill size', () => {
    const { container } = render(<ComposerLight light={TRAVEL} accent={BLUE} />);
    expect(node(container, 'composer-light-ring')).toBeNull();
    measure(358, 56);
    expect(node(container, 'composer-light-ring')).not.toBeNull();
    expect(container.querySelector('svg').getAttribute('width')).toBe(String(358 + HALO_PAD * 2));
  });

  it('follows the pill when it grows to a second line, without restarting the lap', () => {
    const { container } = render(<ComposerLight light={TRAVEL} accent={BLUE} />);
    measure(358, 56);
    const laps = motion.timings.length;
    measure(358, 96);
    expect(container.querySelector('svg').getAttribute('height')).toBe(String(96 + HALO_PAD * 2));
    expect(motion.timings).toHaveLength(laps);
  });

  it('rings with the deepened accent in light and the lift in dark, the other as the wash', () => {
    const light = render(<ComposerLight light={{ kind: 'steady', warm: false }} accent={BLUE} />);
    measure(358, 56);
    expect(strokes(light.container)).toEqual([LIFTS[BLUE], '#3590d4']);
    light.unmount();
    h.mode = 'dark';
    const dark = render(<ComposerLight light={{ kind: 'steady', warm: false }} accent={BLUE} />);
    measure(358, 56);
    expect(strokes(dark.container)).toEqual([BLUE, LIFTS[BLUE]]);
  });

  it('rings in the warning orange, its text tone in light, for a waiting question', () => {
    const light = render(<ComposerLight light={{ kind: 'steady', warm: true }} accent={BLUE} />);
    measure(358, 56);
    expect(strokes(light.container)).toEqual(['#e08a3c', '#b3470e']);
    light.unmount();
    h.mode = 'dark';
    const dark = render(<ComposerLight light={{ kind: 'steady', warm: true }} accent={BLUE} />);
    measure(358, 56);
    expect(strokes(dark.container)).toEqual(['#e08a3c', '#e08a3c']);
  });

  it('stays neutral for a profile with no accent', () => {
    const view = render(<ComposerLight light={{ kind: 'steady', warm: false }} accent={null} />);
    measure(358, 56);
    expect(strokes(view.container)).toEqual(['#6b6b6b', '#454545']);
  });

  it('stays neutral for the default profile, whose accent is the theme\'s own, and for the ink fallback', () => {
    for (const accent of ['#14110c', '#6b6b6b']) {
      const view = render(<ComposerLight light={{ kind: 'steady', warm: false }} accent={accent} />);
      measure(358, 56);
      expect(strokes(view.container)).toEqual(['#6b6b6b', '#454545']);
      view.unmount();
    }
  });
});
