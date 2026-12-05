/**
 * Banners shown on top of every page: a success fades away, a failure stays until it is closed, and
 * a slow action says so.
 */
const SUCCESS_MS = 6000;
export const SLOW_AFTER_MS = 4000;

const TONES = ['success', 'error', 'slow', 'info'];

/** Adds a banner, or replaces the one with the same id in place (so a "taking long" notice turns into the result). */
export function showBanner(banners, banner) {
  const tone = TONES.includes(banner.tone) ? banner.tone : 'info';
  const next = { ...banner, tone };
  return banners.some(item => item.id === banner.id)
    ? banners.map(item => (item.id === banner.id ? next : item))
    : [...banners, next];
}

export const dismissBanner = (banners, id) => banners.filter(item => item.id !== id);

/** How long a banner stays before it closes itself; null means until it is closed or replaced. */
export const lifetimeOf = banner => (banner.tone === 'success' ? SUCCESS_MS : null);

/** The wording of a failure: what was being done and why it did not work. */
export const failureText = (label, error) =>
  `${label ? `${label} failed` : 'That did not work'}: ${error?.message || 'Something went wrong. Try again.'}`;

export const slowText = label =>
  `${label} is taking longer than usual. You can wait or leave this page; it carries on.`;

/**
 * When and what the "taking long" banner of an action says: nothing without a label or with
 * `slowAfter: null`; `slowText` (text or function) replaces the generic wording.
 */
export function slowNotice({ label, slowAfter, slowText: custom }) {
  if (!label || slowAfter === null) return null;
  return {
    delay: slowAfter ?? SLOW_AFTER_MS,
    text: typeof custom === 'function' ? custom() : (custom ?? slowText(label)),
  };
}
