import { describe, expect, it } from 'vitest';
import { createRememberedMode } from './rememberedMode.js';
import { memoryStorage } from '../../testing/memoryStorage.js';

describe('rememberedMode', () => {
  it('gives back what it was given', () => {
    const remembered = createRememberedMode(memoryStorage());
    expect(remembered.read()).toBeNull();
    remembered.write('local');
    expect(remembered.read()).toBe('local');
    remembered.clear();
    expect(remembered.read()).toBeNull();
  });

  it('remembers the Authentik sign-in', () => {
    const remembered = createRememberedMode(memoryStorage());
    remembered.write('authentik');
    expect(remembered.read()).toBe('authentik');
  });

  it('ignores a value that is not a sign-in method', () => {
    const storage = memoryStorage();
    storage.setItem('certprepper-auth-mode', 'something else');
    expect(createRememberedMode(storage).read()).toBeNull();
    const remembered = createRememberedMode(storage);
    remembered.write('elsewhere');
    expect(remembered.read()).toBeNull();
    remembered.write('local');
    remembered.write(undefined);
    expect(remembered.read()).toBeNull();
  });

  it('survives storage that throws', () => {
    const broken = {
      getItem: () => {
        throw new Error('blocked');
      },
      setItem: () => {
        throw new Error('blocked');
      },
      removeItem: () => {
        throw new Error('blocked');
      },
    };
    const remembered = createRememberedMode(broken);
    expect(remembered.read()).toBeNull();
    expect(() => remembered.write('local')).not.toThrow();
    expect(() => remembered.clear()).not.toThrow();
  });
});
