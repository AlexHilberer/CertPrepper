// The loading screen hands its logo over to the start page hero: it flies to the hero's spot, then the hero shows its own.
export const ARRIVED_EVENT = 'brand:arrived';
export const SKIPPED_EVENT = 'brand:skipped';

/** The transform that moves a box from `from` to `to` (both rects), scaled around its top-left corner. */
export function flipTransform(from, to) {
  const scale = to.width / from.width;
  return `translate(${to.left - from.left}px, ${to.top - from.top}px) scale(${scale})`;
}

/** Where the loading screen's logo should land: the rect of the visible `[data-brand-target]`, or null. */
export function handoffTarget(doc = document) {
  const rect = doc.querySelector('[data-brand-target]')?.getBoundingClientRect();
  return rect && rect.width > 0 ? rect : null;
}

let loaderShown = false;

/** The loading screen says it is on screen (it renders before the page, so a hero logo can ask while rendering). */
export const setLoaderShown = isShown => {
  loaderShown = isShown;
};

/** Whether the loading screen is still on screen, so a hero logo should wait for it. */
export const isLoaderShown = () => loaderShown;
