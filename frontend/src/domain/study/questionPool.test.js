import { describe, expect, it } from 'vitest';
import { createQuestionPool, loadNumbers } from './questionPool.js';

function fakeApi(missing = []) {
  const calls = [];
  return {
    calls,
    questions: async (slug, page, size, filters, verifiedOnly, retired, seed, extra) => {
      calls.push({ slug, page, size, filters, verifiedOnly, extra });
      if (extra.numbers) return { count: 3, numbers: [4, 2, 9], results: [] };
      return { count: 0, results: extra.only.filter(n => !missing.includes(n)).map(number => ({ number })) };
    },
  };
}

describe('loadNumbers', () => {
  it('asks for the numbers with a one-item page', async () => {
    const api = fakeApi();
    expect(await loadNumbers('az-900', { tag: ['x'] }, { api, verifiedOnly: false })).toEqual([4, 2, 9]);
    expect(api.calls).toHaveLength(1);
    expect(api.calls[0]).toMatchObject({
      size: 1,
      filters: { tag: ['x'] },
      verifiedOnly: false,
      extra: { numbers: true },
    });
  });
});

describe('createQuestionPool', () => {
  it('loads the missing numbers in one request and keeps them', async () => {
    const api = fakeApi();
    const pool = createQuestionPool('az-900', { api });
    await pool.load([3, 5]);
    expect(pool.get(3)).toEqual({ number: 3 });
    expect(api.calls).toHaveLength(1);
    expect(api.calls[0].extra.only).toEqual([3, 5]);
    await pool.load([3, 5, null]);
    expect(api.calls).toHaveLength(1);
  });

  it('asks only for what is not held and shares a request in flight', async () => {
    const api = fakeApi();
    const pool = createQuestionPool('az-900', { api });
    await Promise.all([pool.load([1, 2]), pool.load([2, 3])]);
    expect(api.calls.map(call => call.extra.only)).toEqual([[1, 2], [3]]);
    expect(pool.has(3)).toBe(true);
  });

  it('prepares each arrival and leaves out a question that no longer exists', async () => {
    const pool = createQuestionPool('az-900', { api: fakeApi([7]), prepare: item => ({ ...item, mixed: true }) });
    await pool.load([6, 7]);
    expect(pool.get(6)).toEqual({ number: 6, mixed: true });
    expect(pool.has(7)).toBe(false);
  });

  it('can try again after a failed request', async () => {
    let fail = true;
    const api = { questions: async () => (fail ? Promise.reject(new Error('down')) : { results: [{ number: 1 }] }) };
    const pool = createQuestionPool('az-900', { api });
    await expect(pool.load([1])).rejects.toThrow('down');
    fail = false;
    await pool.load([1]);
    expect(pool.has(1)).toBe(true);
  });
});
