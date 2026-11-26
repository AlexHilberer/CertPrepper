import { describe, expect, it, vi } from 'vitest';
import { createLeader } from './loadingLeader.js';

describe('loading leader', () => {
  it('names the first spinner and hands over when it leaves', () => {
    const spinners = createLeader();
    spinners.join('a');
    spinners.join('b');
    spinners.join('a');
    expect(spinners.leader()).toBe('a');
    spinners.leave('a');
    expect(spinners.leader()).toBe('b');
    spinners.leave('b');
    expect(spinners.leader()).toBeUndefined();
  });

  it('tells listeners about changes only', () => {
    const spinners = createLeader();
    const listener = vi.fn();
    const stop = spinners.subscribe(listener);
    spinners.join('a');
    spinners.join('a');
    spinners.leave('x');
    expect(listener).toHaveBeenCalledTimes(1);
    stop();
    spinners.leave('a');
    expect(listener).toHaveBeenCalledTimes(1);
  });
});
