import { describe, expect, it } from 'vitest';
import { choiceFrom, readChoice, resolveTheme, writeChoice } from './theme.js';
import { memoryStorage } from '../../testing/memoryStorage.js';

describe('theme', () => {
  it('reads a saved choice and falls back to auto for anything else', () => {
    expect(choiceFrom('dark')).toBe('dark');
    expect(choiceFrom('light')).toBe('light');
    for (const value of [null, undefined, '', 'blue', 'auto']) expect(choiceFrom(value)).toBe('auto');
  });

  it('follows the system only while the choice is auto', () => {
    expect(resolveTheme('auto', true)).toBe('light');
    expect(resolveTheme('auto', false)).toBe('dark');
    expect(resolveTheme('dark', true)).toBe('dark');
    expect(resolveTheme('light', false)).toBe('light');
  });
});

describe('saved choice', () => {
  it('remembers dark and light and forgets the choice for auto', () => {
    const storage = memoryStorage();
    expect(readChoice(storage)).toBe('auto');
    writeChoice(storage, 'light');
    expect(readChoice(storage)).toBe('light');
    writeChoice(storage, 'auto');
    expect(storage.data.has('theme')).toBe(false);
  });

  it('survives a storage that throws', () => {
    const blocked = {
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
    expect(readChoice(blocked)).toBe('auto');
    expect(() => writeChoice(blocked, 'dark')).not.toThrow();
  });
});
