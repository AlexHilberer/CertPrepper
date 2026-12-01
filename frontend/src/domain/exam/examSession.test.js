import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { clearSession, loadSession, saveSession } from './examSession.js';
import { memoryStorage } from '../../testing/memoryStorage.js';

let store;
beforeEach(() => {
  store = memoryStorage();
  vi.stubGlobal('localStorage', store);
  vi.spyOn(console, 'warn').mockImplementation(() => {});
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

const SESSION = { phase: 'running', questions: [{ number: 1 }], index: 0 };

describe('examSession', () => {
  it('stores and loads a session per user and exam', () => {
    saveSession('u1', 'az-900', SESSION);
    expect(loadSession('u1', 'az-900')).toEqual(SESSION);
    expect(loadSession('u2', 'az-900')).toBeNull();
    expect(loadSession('u1', 'az-104')).toBeNull();
  });

  it('clears a stored session', () => {
    saveSession('u1', 'az-900', SESSION);
    clearSession('u1', 'az-900');
    expect(loadSession('u1', 'az-900')).toBeNull();
  });

  it('treats corrupt or foreign JSON as no session', () => {
    store.setItem('certprepper.exam.u1.az-900', '{not json');
    expect(loadSession('u1', 'az-900')).toBeNull();
    store.setItem('certprepper.exam.u1.az-900', '5');
    expect(loadSession('u1', 'az-900')).toBeNull();
    store.setItem('certprepper.exam.u1.az-900', JSON.stringify({ phase: 'running' }));
    expect(loadSession('u1', 'az-900')).toBeNull();
  });

  it('survives storage that throws', () => {
    vi.stubGlobal('localStorage', {
      getItem: () => {
        throw new Error('blocked');
      },
      setItem: () => {
        throw new Error('full');
      },
      removeItem: () => {
        throw new Error('blocked');
      },
    });
    expect(loadSession('u1', 'az-900')).toBeNull();
    expect(() => saveSession('u1', 'az-900', SESSION)).not.toThrow();
    expect(() => clearSession('u1', 'az-900')).not.toThrow();
    expect(console.warn).toHaveBeenCalledTimes(3);
  });
});
