import { describe, expect, it, vi } from 'vitest';
import { safeStorage } from './storage.js';
import { memoryStorage } from '../../testing/memoryStorage.js';

const blocked = () => {
  throw new Error('blocked');
};

describe('safeStorage', () => {
  it('reads, writes and removes like the storage it wraps', () => {
    const storage = safeStorage(memoryStorage());
    storage.set('a', '1');
    expect(storage.get('a')).toBe('1');
    storage.remove('a');
    expect(storage.get('a')).toBeNull();
  });

  it('never throws and reports each failure', () => {
    const onError = vi.fn();
    const storage = safeStorage({ getItem: blocked, setItem: blocked, removeItem: blocked }, onError);
    expect(storage.get('a')).toBeNull();
    expect(() => storage.set('a', '1')).not.toThrow();
    expect(() => storage.remove('a')).not.toThrow();
    expect(onError.mock.calls.map(([operation]) => operation)).toEqual(['get', 'set', 'remove']);
  });
});
