import { parsePage, parsePageSize } from '../../shared/lib/pagination.js';

/** Page, page size, verified-only and whether the person's own unverified questions come in, for the runner: explicit URL values win over saved defaults. */
export function runnerSettings(searchParams, preferences) {
  const own = searchParams.get('own');
  const verified = searchParams.get('verified');
  return {
    page: parsePage(searchParams.get('page')),
    pageSize: parsePageSize(searchParams.get('size'), preferences.page_size),
    isVerifiedOnly: verified === null ? preferences.verified_only : verified === '1',
    isOwnUnverified: own === null ? preferences.own_unverified_practice : own === '1',
  };
}

/**
 * The runner URL for a settings change; values equal to the saved defaults are left out of the URL
 * where the defaults apply.
 */
export function runnerQuery(
  { page, size, filters, verifiedOnly, ownUnverified, retired, random, mix, focus = null, question = null },
  preferences,
) {
  const params = new URLSearchParams({ page, size });
  if (random) params.set('random', random);
  if (mix) params.set('mix', mix);
  for (const [key, values] of Object.entries(filters)) for (const value of values) params.append(key, value);
  if (verifiedOnly !== preferences.verified_only) params.set('verified', verifiedOnly ? '1' : '0');
  if (ownUnverified !== preferences.own_unverified_practice) params.set('own', ownUnverified ? '1' : '0');
  if (retired !== 'hide') params.set('retired', retired);
  if (focus !== null) params.set('focus', focus);
  if (question !== null) params.set('question', question);
  return params;
}

export const parseRetired = text => (text === 'show' || text === 'only' ? text : 'hide');

const isWholeNumber = text => /^\d{1,9}$/.test(text ?? '');

/** A shuffle seed from the URL: whole digits only, else none. */
export const parseSeed = text => (isWholeNumber(text) ? text : '');

/** The question number to scroll to from the URL: whole digits only, else none. */
export const parseFocus = text => (isWholeNumber(text) ? Number(text) : null);

export { newSeed } from '../../domain/question/shuffleOptions.js';

/** How many of the practice options are on, for the badge of the options button. */
export const activeOptionCount = ({ filters, retired, isVerifiedOnly, isOwnUnverified, isRevealed, random, mix }) =>
  [
    Object.values(filters).some(values => values.length > 0),
    retired !== 'hide',
    isVerifiedOnly,
    isOwnUnverified,
    isRevealed,
    Boolean(random),
    Boolean(mix),
  ].filter(Boolean).length;
