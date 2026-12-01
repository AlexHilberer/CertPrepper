import { describe, expect, it } from 'vitest';
import { createCardsStore } from './cardsStore.js';
import { memoryStorage } from '../../testing/memoryStorage.js';

const SESSION = {
  selected: { tag: ['vnet'] },
  number: 7,
  answered: true,
  counts: { seen: 3, good: 2, partial: 0, wrong: 1 },
};

describe('cardsStore', () => {
  it('gives back what was saved, per person and exam, until it is cleared', () => {
    const store = createCardsStore(memoryStorage());
    expect(store.load('u1', 'az-900')).toBeNull();
    store.save('u1', 'az-900', SESSION);
    expect(store.load('u1', 'az-900')).toEqual(SESSION);
    expect(store.load('u2', 'az-900')).toBeNull();
    expect(store.load('u1', 'az-104')).toBeNull();
    store.clear('u1', 'az-900');
    expect(store.load('u1', 'az-900')).toBeNull();
  });

  it('ignores damaged or foreign content', () => {
    const storage = memoryStorage();
    const store = createCardsStore(storage);
    for (const text of ['not json', '{}', '{"selected":{},"counts":{"seen":-1}}', 'null', '[1]']) {
      storage.setItem('certprepper.cards.u1.az-900', text);
      expect(store.load('u1', 'az-900')).toBeNull();
    }
  });

  it('survives a storage that throws', () => {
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
    const store = createCardsStore(broken);
    expect(() => store.save('u1', 'x', SESSION)).not.toThrow();
    expect(store.load('u1', 'x')).toBeNull();
  });
});
