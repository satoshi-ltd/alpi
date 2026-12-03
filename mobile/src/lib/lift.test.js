import { describe, expect, it } from 'vitest';

import { shadows } from '../theme/tokens';
import { LIFT_FROM, liftBehindFade, liftShadow, liftWithFade } from './lift';

describe('lifting a raised surface off the page, as desktop does', () => {
  it('rests on the preset exactly, in every preset of both modes', () => {
    for (const mode of ['light', 'dark']) {
      for (const name of ['sheet', 'dialog', 'popover', 'toast']) {
        const preset = shadows[mode][name];
        expect(liftShadow(preset, 1), `${mode} ${name}`).toEqual({ shadowOffset: preset.shadowOffset, shadowOpacity: preset.shadowOpacity, elevation: preset.elevation });
      }
    }
  });

  it('starts 2 pt off the page with the full tint, the Android elevation in the same share of its rest', () => {
    for (const mode of ['light', 'dark']) {
      for (const name of ['sheet', 'dialog', 'popover', 'toast']) {
        const preset = shadows[mode][name];
        const low = liftShadow(preset, 0);
        expect(Math.abs(low.shadowOffset.height), `${mode} ${name}`).toBe(LIFT_FROM);
        expect(Math.sign(low.shadowOffset.height)).toBe(Math.sign(preset.shadowOffset.height));
        expect(low.shadowOpacity).toBe(preset.shadowOpacity);
        expect(low.elevation).toBeCloseTo(preset.elevation * (LIFT_FROM / Math.abs(preset.shadowOffset.height)), 6);
      }
    }
  });

  it('lifts in proportion and never past rest or below the page', () => {
    const preset = shadows.light.dialog;
    expect(liftShadow(preset, 0.5).shadowOffset.height).toBeCloseTo(LIFT_FROM + (preset.shadowOffset.height - LIFT_FROM) / 2, 6);
    expect(liftShadow(preset, 2)).toEqual(liftShadow(preset, 1));
    expect(liftShadow(preset, -1)).toEqual(liftShadow(preset, 0));
  });

  it('keeps the light sheet casting upward all the way', () => {
    expect(liftShadow(shadows.light.sheet, 0).shadowOffset.height).toBe(-LIFT_FROM);
    expect(liftShadow(shadows.light.sheet, 1).shadowOffset.height).toBe(shadows.light.sheet.shadowOffset.height);
  });

  it('rests on a preset whose offset is already within 2 pt, at any lift', () => {
    for (const height of [0, 1, -2]) {
      const preset = { shadowOffset: { width: 0, height }, shadowOpacity: 0.2, elevation: 3 };
      expect(liftShadow(preset, 0)).toEqual(preset);
      expect(liftShadow(preset, 1)).toEqual(preset);
    }
  });

  it('adds nothing a preset does not cast', () => {
    expect(liftShadow({ borderWidth: 1 }, 0.5)).toEqual({});
  });

  it('rises with the fade on the way in and lies down before it ends on the way out', () => {
    expect(liftWithFade(0.3, true)).toBe(0.3);
    expect(liftWithFade(1, true)).toBe(1);
    expect(liftWithFade(0.5, false)).toBe(0);
    expect(liftWithFade(0.75, false)).toBe(0.5);
    expect(liftBehindFade(1)).toBe(1);
  });
});
