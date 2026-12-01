import { pageCountOf } from '../../shared/lib/pagination.js';
import { api as defaultApi } from '../../shared/lib/api.js';

const PAGE_SIZE = 50;

/**
 * Every question of an exam that matches `filters` (the keys of `FILTER_KEYS`), the first page, then the other pages at the same time, for screens that
 * work on the whole set at once (index cards, statistics). `api` can be replaced in tests.
 */
export async function loadAllQuestions(examSlug, filters, { verifiedOnly = true, api = defaultApi } = {}) {
  const first = await api.questions(examSlug, 1, PAGE_SIZE, filters, verifiedOnly);
  if (!first.next || first.results.length === 0) return first.results;
  const pages = pageCountOf(first.count, PAGE_SIZE);
  const rest = await Promise.all(
    Array.from({ length: pages - 1 }, (_, index) =>
      api.questions(examSlug, index + 2, PAGE_SIZE, filters, verifiedOnly),
    ),
  );
  return [...first.results, ...rest.flatMap(answer => answer.results)];
}
