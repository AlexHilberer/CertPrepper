import { api as defaultApi } from '../../shared/lib/api.js';

const BATCH = 10;

/** The numbers of every question that matches `filters`, from one request that carries no question text. */
export async function loadNumbers(examSlug, filters, { verifiedOnly = true, api = defaultApi } = {}) {
  const answer = await api.questions(examSlug, 1, 1, filters, verifiedOnly, 'hide', '', { numbers: true });
  return answer.numbers;
}

/**
 * Questions loaded a few at a time by number: `load(numbers)` fetches the ones not held yet in one request,
 * `get(number)` returns a held one. `prepare` turns each arrival into what is kept.
 */
export function createQuestionPool(examSlug, { verifiedOnly = true, prepare = item => item, api = defaultApi } = {}) {
  const held = new Map();
  const loading = new Map();

  async function fetchBatch(numbers) {
    const answer = await api.questions(examSlug, 1, BATCH, {}, verifiedOnly, 'hide', '', { only: numbers });
    for (const item of answer.results) held.set(item.number, prepare(item));
  }

  function load(numbers) {
    const missing = [...new Set(numbers)].filter(number => number != null && !held.has(number) && !loading.has(number));
    if (missing.length === 0) return Promise.all(numbers.map(number => loading.get(number))).then(() => undefined);
    const request = fetchBatch(missing.slice(0, BATCH)).finally(() =>
      missing.forEach(number => loading.delete(number)),
    );
    missing.forEach(number => loading.set(number, request));
    return request;
  }

  return { get: number => held.get(number), has: number => held.has(number), load };
}
