import { describe, expect, it } from 'vitest';
import { loadAllQuestions } from './loadQuestions.js';

function fakeApi(total, pageSize = 50) {
  const calls = [];
  return {
    calls,
    questions: async (slug, page, size, filters, verifiedOnly) => {
      calls.push({ slug, page, size, filters, verifiedOnly });
      const start = (page - 1) * pageSize;
      const results = Array.from({ length: Math.max(0, Math.min(pageSize, total - start)) }, (_, index) => ({
        number: start + index + 1,
      }));
      return { count: total, next: start + pageSize < total ? `?page=${page + 1}` : null, results };
    },
  };
}

describe('loadAllQuestions', () => {
  it('reads every page and passes the filters and the verified-only choice on', async () => {
    const api = fakeApi(120);
    const questions = await loadAllQuestions('az-900', { tag: ['vnet'] }, { api });
    expect(questions).toHaveLength(120);
    expect(questions[119].number).toBe(120);
    expect(api.calls.map(call => call.page).sort()).toEqual([1, 2, 3]);
    expect(api.calls[0]).toMatchObject({ slug: 'az-900', size: 50, filters: { tag: ['vnet'] }, verifiedOnly: true });
  });

  it('answers an empty list for an empty scope with one request', async () => {
    const api = fakeApi(0);
    expect(await loadAllQuestions('az-900', {}, { api, verifiedOnly: false })).toEqual([]);
    expect(api.calls).toHaveLength(1);
    expect(api.calls[0].verifiedOnly).toBe(false);
  });
});
