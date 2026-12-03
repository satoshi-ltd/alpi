import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';

import { modelFactsLine } from '../../../../common/modelFacts.mjs';

describe('model sheet second line', () => {
  it('carries context, input and price from the bundled catalog, and nothing for an unknown model', () => {
    expect(modelFactsLine('openrouter/z-ai/glm-5.3-flash')).toMatch(/^1M · text, image, video · \$[\d.]+ · \$[\d.]+ \/ 1M$/);
    expect(modelFactsLine('casa/llama3:8b')).toBe('');
  });

  it('is what the model sheet shows under each model, with no note pill', () => {
    const src = readFileSync(join(import.meta.dirname, 'ProfileFieldSheets.jsx'), 'utf8');
    expect(src).toMatch(/const facts = modelFactsLine\(m\);/);
    expect(src).toMatch(/helper=\{facts \|\| undefined\}/);
    expect(src).not.toMatch(/noteFor/);
  });
});
