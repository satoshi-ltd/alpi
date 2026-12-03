import React from 'react';
import { act, cleanup, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

vi.mock('react-native', () => ({
  View: ({ children, style, testID }) => React.createElement('div', { 'data-testid': testID ?? 'plain', 'data-style': JSON.stringify(style) }, children),
}));
vi.mock('../theme/ThemeContext', () => ({ useTheme: () => ({ colors: { bg: '#fff', bgSide: '#f6f6f6' } }) }));

import { radii } from '../theme/tokens';
import { state } from '../../tests/mocks/reanimated.js';
import { EXIT_SPRING } from '../lib/springs';
import { STEP_BACK_DROP, STEP_BACK_SCALE, StepBackProvider, StepBackSurface, stepBackAt, useStepBack, useStepBackSources } from './StepBack';

afterEach(cleanup);

const styleOf = () => Object.assign({}, ...[JSON.parse(screen.getByTestId('step-back').getAttribute('data-style'))].flat());

function Source({ value, active = true }) {
  const offset = React.useRef({ value }).current;
  offset.value = value;
  const range = React.useRef({ value: 100 }).current;
  useStepBack(offset, range, active);
  return null;
}

describe('the screen stepping back behind a sheet', () => {
  it('steps back to 93 %, 14 pt down, with the sheet radius at full depth and not at all at rest', () => {
    expect(STEP_BACK_SCALE).toBe(0.93);
    expect(STEP_BACK_DROP).toBe(14);
    expect(stepBackAt(1)).toEqual({ transform: [{ translateY: 14 }, { scale: 0.93 }], borderRadius: radii.sheet });
    expect(stepBackAt(0)).toEqual({ transform: [{ translateY: 0 }, { scale: 1 }], borderRadius: 0 });
    expect(stepBackAt(0.2).borderRadius).toBe(radii.sheet);
  });

  it('stands on the side tone, scaling from its top edge, and follows the deepest open sheet', () => {
    const { rerender } = render(
      <StepBackProvider>
        <StepBackSurface><span>app</span></StepBackSurface>
      </StepBackProvider>,
    );
    expect(styleOf().transform).toEqual([{ translateY: 0 }, { scale: 1 }]);
    expect(styleOf().transformOrigin).toBe('top');
    expect(styleOf().overflow).toBe('hidden');
    expect(JSON.parse(screen.getAllByTestId('plain')[0].getAttribute('data-style')).backgroundColor).toBe('#f6f6f6');
    act(() => {
      rerender(
        <StepBackProvider>
          <Source value={50} />
          <Source value={0} />
          <Source value={0} active={false} />
          <StepBackSurface><span>app</span></StepBackSurface>
        </StepBackProvider>,
      );
    });
    expect(styleOf().transform).toEqual([{ translateY: 14 }, { scale: 0.93 }]);
    expect(screen.getByText('app')).toBeTruthy();
  });

  it('springs the screen forward when a sheet’s owner leaves while the screen is still stepped back', () => {
    state.hold = true;
    state.pending.length = 0;
    state.mutables.length = 0;
    const seen = { sources: [] };
    function Spy() {
      seen.sources = useStepBackSources();
      return null;
    }
    const tree = (active) => (
      <StepBackProvider>
        <Spy />
        <Source value={0} active={active} />
      </StepBackProvider>
    );
    const { rerender } = render(tree(true));
    expect(seen.sources).toHaveLength(1);
    act(() => rerender(tree(false)));
    expect(state.mutables).toEqual([1]);
    expect(seen.sources).toHaveLength(1);
    expect(seen.sources[0].value).toBe(0);
    expect(state.timings.at(-1)).toEqual({ to: 0, spring: EXIT_SPRING });
    act(() => state.pending.splice(0).forEach((done) => done(true)));
    expect(seen.sources).toHaveLength(0);
    state.hold = false;
  });

  it('lets go at once of a sheet that had already gone', () => {
    state.hold = true;
    state.mutables.length = 0;
    state.timings.length = 0;
    const seen = { sources: [] };
    function Spy() {
      seen.sources = useStepBackSources();
      return null;
    }
    const tree = (active) => (
      <StepBackProvider>
        <Spy />
        <Source value={100} active={active} />
      </StepBackProvider>
    );
    const { rerender } = render(tree(true));
    act(() => rerender(tree(false)));
    expect(seen.sources).toHaveLength(0);
    expect(state.mutables).toEqual([]);
    expect(state.timings).toEqual([]);
    state.hold = false;
  });

  it('leaves the screen alone with no provider above it', () => {
    expect(() => render(<Source value={0} />)).not.toThrow();
  });
});
