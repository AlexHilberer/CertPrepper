import { describe, expect, it } from 'vitest';
import { enterFocusZone } from './focusZone.js';

describe('focus zone', () => {
  it('marks the root while entered and clears it when left', () => {
    const root = { dataset: {} };
    const leave = enterFocusZone(root);
    expect(root.dataset.zone).toBe('focus');
    leave();
    expect(root.dataset.zone).toBeUndefined();
  });

  it('stays until the last holder leaves, and leaving twice counts once', () => {
    const root = { dataset: {} };
    const first = enterFocusZone(root);
    const second = enterFocusZone(root);
    first();
    first();
    expect(root.dataset.zone).toBe('focus');
    second();
    expect(root.dataset.zone).toBeUndefined();
  });
});
