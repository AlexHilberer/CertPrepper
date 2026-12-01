export const GAP = '…';

export function pageNumbers(page, pageCount) {
  const pages = new Set([1, pageCount, page - 1, page, page + 1].filter(number => number >= 1 && number <= pageCount));
  const sorted = [...pages].sort((a, b) => a - b);
  return sorted.flatMap((number, index) => (index > 0 && number - sorted[index - 1] > 1 ? [GAP, number] : [number]));
}

export const PAGE_SIZES = [1, 5, 10, 25, 50];
export const DEFAULT_PAGE_SIZE = 10;

/** The number of pages for `count` items, at least 1. */
export const pageCountOf = (count, pageSize) => Math.max(1, Math.ceil((count ?? 0) / pageSize));

/** A page number from the URL: a whole number from 1, else the first page. */
export function parsePage(text) {
  const number = Number(text);
  return Number.isInteger(number) && number >= 1 ? number : 1;
}

/** A page size from the URL or the saved defaults; only the offered sizes count. */
export function parsePageSize(text, fallback = DEFAULT_PAGE_SIZE) {
  const number = Number(text);
  if (text !== null && text !== undefined && PAGE_SIZES.includes(number)) return number;
  return PAGE_SIZES.includes(fallback) ? fallback : DEFAULT_PAGE_SIZE;
}

/** The last page when `page` is past it (a stale link, or items were deleted). */
export const clampPage = (page, pageCount) => Math.min(page, Math.max(1, pageCount));
