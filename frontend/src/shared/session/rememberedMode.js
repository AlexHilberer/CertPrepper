import { edition } from '../edition/index.js';
import { safeStorage } from '../lib/storage.js';

const KEY = 'certprepper-auth-mode';
const MODES = new Set(['local', 'authentik', edition.external?.mode].filter(Boolean));

/** The sign-in method this browser saw last (a deploy constant), so the next visit need not wait to ask for it. */
export function createRememberedMode(storage) {
  const store = safeStorage(storage);
  return {
    read: () => {
      const mode = store.get(KEY);
      return MODES.has(mode) ? mode : null;
    },
    write: mode => (MODES.has(mode) ? store.set(KEY, mode) : store.remove(KEY)),
    clear: () => store.remove(KEY),
  };
}

export const rememberedMode = createRememberedMode({
  getItem: key => globalThis.localStorage.getItem(key),
  setItem: (key, value) => globalThis.localStorage.setItem(key, value),
  removeItem: key => globalThis.localStorage.removeItem(key),
});
