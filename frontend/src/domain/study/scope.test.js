import { describe, expect, it } from 'vitest';
import { practiceScope } from './scope.js';

describe('practiceScope', () => {
  it('asks for every question when verified-only is off, whatever the own switch says', () => {
    expect(practiceScope({ isVerifiedOnly: false, isOwnUnverified: true })).toBe(false);
    expect(practiceScope({ isVerifiedOnly: false, isOwnUnverified: false })).toBe(false);
  });

  it('asks for the verified ones, plus the own unverified ones when that is on', () => {
    expect(practiceScope({ isVerifiedOnly: true, isOwnUnverified: false })).toBe(true);
    expect(practiceScope({ isVerifiedOnly: true, isOwnUnverified: true })).toBe('own');
  });
});
