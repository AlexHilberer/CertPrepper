import { describe, expect, it } from 'vitest';
import { contrastOnWhite, forLight } from './logoColors.js';

describe('logo colours on white', () => {
  it('darkens the pale cyan until it stands out on white', () => {
    expect(contrastOnWhite('#43ccfe')).toBeLessThan(2);
    expect(contrastOnWhite(forLight('#43ccfe'))).toBeGreaterThanOrEqual(3.4);
  });

  it('keeps colours that are dark enough already', () => {
    expect(forLight('#1661ef')).toBe('#1661ef');
  });
});
