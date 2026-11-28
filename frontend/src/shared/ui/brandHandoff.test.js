import { describe, expect, it } from 'vitest';
import { flipTransform, handoffTarget, isLoaderShown, setLoaderShown } from './brandHandoff.js';

const fakeDoc = found => ({ querySelector: () => found });

describe('brand hand-over', () => {
  it('moves and scales from one box to another', () => {
    expect(flipTransform({ left: 100, top: 200, width: 400 }, { left: 700, top: 120, width: 200 })).toBe(
      'translate(600px, -80px) scale(0.5)',
    );
  });

  it('has a target only when the spot is on the page and has a size', () => {
    expect(handoffTarget(fakeDoc(null))).toBeNull();
    expect(handoffTarget(fakeDoc({ getBoundingClientRect: () => ({ width: 0 }) }))).toBeNull();
    expect(handoffTarget(fakeDoc({ getBoundingClientRect: () => ({ width: 300, left: 1 }) }))).toEqual({
      width: 300,
      left: 1,
    });
  });

  it('remembers whether the loading screen is shown', () => {
    setLoaderShown(true);
    expect(isLoaderShown()).toBe(true);
    setLoaderShown(false);
    expect(isLoaderShown()).toBe(false);
  });
});
