import { safeStorage } from './storage.js';

const THEME_CHOICES = ['auto', 'dark', 'light'];

/** The saved choice, or auto (follow the browser or the system) when nothing valid was saved. */
export const choiceFrom = value => (THEME_CHOICES.includes(value) ? value : 'auto');

/** The theme to show: the explicit choice, or the system's preference when the choice is auto. */
export const resolveTheme = (choice, prefersLight) =>
  choice === 'light' || (choice === 'auto' && prefersLight) ? 'light' : 'dark';

export const LIGHT_QUERY = '(prefers-color-scheme: light)';

export const THEME_EVENT = 'theme:change';

/** The saved choice from `storage` (auto when nothing valid is saved or the storage is blocked). */
export const readChoice = storage => choiceFrom(safeStorage(storage).get('theme'));

/** Saves a choice; auto removes it. A blocked storage only means the choice is not remembered. */
export function writeChoice(storage, choice) {
  const saved = safeStorage(storage);
  if (choice === 'auto') saved.remove('theme');
  else saved.set('theme', choice);
}
