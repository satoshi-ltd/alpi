import { describe, expect, it, vi } from 'vitest';

vi.mock('../../hooks/useDaemonData', () => ({ useProfileSummaries: () => ({ data: null }) }));
vi.mock('../shell/ActivityList', () => ({ ActivityRow: () => null, failedJobRow: () => null, needsYouRow: () => null, rowOwner: () => null }));

const { growOpen, collapse } = await import('./NeedsYouBand');
const { SURFACE_SPRING } = await import('../../lib/springs');
const { state } = await import('../../../tests/mocks/reanimated.js');

describe('NeedsYouBand motion', () => {
  it('grows open from nothing to its own height on the surface spring', () => {
    state.timings.length = 0;
    const out = growOpen({ targetHeight: 132 });
    expect(out.initialValues).toEqual({ height: 0, opacity: 0 });
    expect(out.animations.height).toBe(132);
    expect(state.timings[0]).toEqual({ to: 132, spring: SURFACE_SPRING });
  });

  it('collapses to nothing when the last row is answered', () => {
    const out = collapse({ currentHeight: 88 });
    expect(out.initialValues.height).toBe(88);
    expect(out.animations).toEqual({ height: 0, opacity: 0 });
  });
});
