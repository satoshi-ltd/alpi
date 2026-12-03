import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { motion } from '../theme/tokens';
import { springConfig, springEnergyAtSettle } from '../../../common/springs.mjs';
import { EXIT_SPRING, POP_SPRING, SURFACE_SPRING } from './springs';

const ROOT = join(import.meta.dirname, '..', '..');

function walk(dir, out = []) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) walk(path, out);
    else if (/\.jsx?$/.test(name) && !/\.test\./.test(name)) out.push(path);
  }
  return out;
}

const sources = [...walk(join(ROOT, 'src')), ...walk(join(ROOT, 'app'))].map((path) => [path.slice(ROOT.length + 1), readFileSync(path, 'utf8')]);

describe('one motion vocabulary', () => {
  it('exits shorter than it enters', () => {
    expect(motion.enter).toBe(180);
    expect(motion.exit).toBe(130);
    expect(motion.exit).toBeLessThan(motion.enter);
  });

  it('moves every surface on the shared springs, never the old timing curve', () => {
    for (const file of ['src/components/useSheetGesture.js', 'src/components/ConfirmDialog.jsx', 'src/lib/usePresence.js', 'src/components/Toast.jsx']) {
      const text = sources.find(([f]) => f === file)[1];
      expect(text, file).toMatch(/SURFACE_SPRING[\s\S]*EXIT_SPRING/);
      expect(text, file).not.toMatch(/withTiming|Animated\.timing\(|motion\.(enter|exit)/);
    }
  });

  it('takes its springs from common/springs.mjs, the same presets desktop samples', () => {
    expect(SURFACE_SPRING).toEqual(springConfig('surface'));
    expect(POP_SPRING).toEqual(springConfig('pop'));
    expect(EXIT_SPRING).toEqual({ ...springConfig('exit'), energyThreshold: springEnergyAtSettle('exit') });
  });

  it('writes no hand-set duration literal in a timing call', () => {
    const hits = [];
    for (const [file, text] of sources) {
      for (const m of text.matchAll(/(?:timing|withTiming)\([^)]*?duration:\s*(\d+)/g)) {
        if (Number(m[1]) !== 0) hits.push(`${file}:${m[1]}`);
      }
    }
    expect(hits).toEqual([]);
  });

  it('uses the easing pair, never a hand-written bezier outside the token', () => {
    const hits = sources.filter(([file, text]) => /Easing\.bezier\(\s*\d/.test(text) && !file.endsWith('theme/tokens.js')).map(([file]) => file);
    expect(hits).toEqual([]);
  });

  it('runs every pulse on the shared half cadence', () => {
    for (const file of ['components/Dot.jsx', 'components/SkeletonBar.jsx', 'features/chat/ThinkingDots.jsx', 'features/chat/ToolCallRow.jsx', 'components/Toast.jsx', 'features/chat/SoundWave.jsx']) {
      const text = sources.find(([f]) => f === `src/${file}`)[1];
      expect(text, file).toMatch(/pulseSteps|PULSE_HALF_MS|motion\.pulse/);
    }
  });

  it('runs the marks on the shared agent-mark sequences, never a local cadence', () => {
    const text = sources.find(([f]) => f === 'src/components/Fold.jsx')[1];
    expect(text).not.toMatch(/pulseSteps|PULSE_HALF_MS|motion\.pulse/);
    expect(sources.find(([f]) => f === 'src/lib/agentMark.js')[1]).toMatch(/SEQUENCE[\s\S]*TURN_CSS/);
  });
});
