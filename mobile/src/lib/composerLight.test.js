import { describe, expect, it } from 'vitest';

import { ACCENTS } from '../../../common/accents.mjs';
import { composerLightMode, composerLightTones } from '../../../common/composerLight.mjs';
import { LIFTS } from '../../../common/lift.mjs';
import { contrastRatio } from '../../../common/name.mjs';
import { palettes } from '../../../common/tokens.mjs';

describe('composer light on the phone', () => {
  it('maps the header mark to the light the same way the desktop does', () => {
    expect(composerLightMode({ markState: 'working' })).toEqual({ kind: 'travel', warm: false });
    expect(composerLightMode({ markState: 'needs' })).toEqual({ kind: 'steady', warm: true });
    expect(composerLightMode({ markState: 'idle', listening: true })).toEqual({ kind: 'breathe', warm: false });
    for (const markState of ['idle', 'done', 'failed', 'paused', 'offline']) expect(composerLightMode({ markState })).toBeNull();
  });

  it.each(ACCENTS)('holds 3:1 for %s against the phone bg and the pill fill in both themes', (_, accent) => {
    for (const theme of ['light', 'dark']) {
      const { core } = composerLightTones(accent, theme);
      expect(contrastRatio(core, palettes[theme].bg)).toBeGreaterThanOrEqual(3);
      expect(contrastRatio(core, palettes[theme].fill)).toBeGreaterThanOrEqual(3);
    }
    expect(composerLightTones(accent, 'dark').core).toBe(LIFTS[accent]);
  });
});
