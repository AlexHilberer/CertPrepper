import { describe, expect, it } from 'vitest';
import { createCache, createPrimed, invalidates, isCacheable } from './requestCache.js';

describe('isCacheable', () => {
  it('covers the stable reads', () => {
    for (const path of [
      '/api/providers/',
      '/api/providers/microsoft/exams/',
      '/api/exams/',
      '/api/exams/az-900/',
      '/api/exams/az-900/?verified_only=1',
      '/api/exams/az-900/questions/?page=2&page_size=10&area=3',
    ]) {
      expect(isCacheable(path), path).toBe(true);
    }
  });

  it('leaves user-specific, admin and fast-changing reads alone', () => {
    for (const path of [
      '/api/auth/me/',
      '/api/auth/config/',
      '/api/questions/browse/?preset=problems',
      '/api/admin/stats/',
      '/api/users/',
      '/api/exams/az-900/exports/',
      '/api/exams/az-900/progress/?size=5',
      '/api/exams/az-900/attempts/',
      '/api/exams/az-900/areas/',
      '/api/questions/az-900.1/',
      '/api/exams/az-900/questions/similar/',
      '/api/exams/az-900/study/',
      '/api/exams/az-900/questions/?page=1&tag=vnet',
      '/api/exams/az-900/questions/?marked=1',
      '/api/exams/az-900/questions/?area=3&memory=poor',
    ]) {
      expect(isCacheable(path), path).toBe(false);
    }
  });
});

describe('invalidates', () => {
  it('drops the cache for writes that change shared content', () => {
    expect(invalidates('/api/questions/az-900.1/', 'PATCH')).toBe(true);
    expect(invalidates('/api/questions/az-900.1/verify/', 'POST')).toBe(true);
    expect(invalidates('/api/exams/az-900/', 'PATCH')).toBe(true);
    expect(invalidates('/api/exams/az-900/areas/', 'PUT')).toBe(true);
    expect(invalidates('/api/exams/az-900/study/hidden/', 'PUT')).toBe(true);
    expect(invalidates('/api/providers/', 'POST')).toBe(true);
    expect(invalidates('/api/auth/login/', 'POST')).toBe(true);
    expect(invalidates('/api/auth/logout/', 'POST')).toBe(true);
  });

  it('keeps it for reads and for writes that change nothing it holds', () => {
    expect(invalidates('/api/exams/az-900/', 'GET')).toBe(false);
    expect(invalidates('/api/exams/az-900/progress/', 'PUT')).toBe(false);
    expect(invalidates('/api/exams/az-900/study/results/', 'POST')).toBe(false);
    expect(invalidates('/api/exams/az-900/study/tags/', 'PUT')).toBe(false);
    expect(invalidates('/api/exams/az-900/checks/', 'POST')).toBe(false);
    expect(invalidates('/api/questions/az-900.1/check/', 'POST')).toBe(false);
    for (const path of [
      '/api/imports/',
      '/api/imports/ab12/start/',
      '/api/imports/ab12/bulk/',
      '/api/imports/ab12/items/3/decision/',
    ])
      expect(invalidates(path, 'POST')).toBe(false);
    for (const path of ['/api/imports/ab12/commit/']) expect(invalidates(path, 'POST')).toBe(true);
    expect(invalidates('/api/imports/ab12/', 'DELETE')).toBe(true);
    expect(invalidates('/api/exams/az-900/attempts/', 'POST')).toBe(false);
    expect(invalidates('/api/exams/az-900/exam/', 'POST')).toBe(false);
    expect(invalidates('/api/exams/az-900/exports/', 'POST')).toBe(false);
    expect(invalidates('/api/exams/az-900/questions/similar/', 'POST')).toBe(false);
    expect(invalidates('/api/exams/az-900/questions/', 'POST')).toBe(true);
    expect(invalidates('/api/auth/preferences/', 'PATCH')).toBe(false);
    expect(invalidates('/api/users/local-ann/', 'PATCH')).toBe(false);
  });
});

describe('createCache', () => {
  it('returns what was stored, as a copy', () => {
    const cache = createCache();
    cache.set('/api/exams/', [{ code: 'AZ-900' }]);
    const first = cache.get('/api/exams/');
    first[0].code = 'changed';
    expect(cache.get('/api/exams/')).toEqual([{ code: 'AZ-900' }]);
    expect(cache.get('/api/exams/other/')).toBeUndefined();
  });

  it('forgets entries after the time to live and on clear', () => {
    let time = 0;
    const cache = createCache({ ttl: 1000, now: () => time });
    cache.set('/a', 1);
    time = 999;
    expect(cache.get('/a')).toBe(1);
    time = 1001;
    expect(cache.get('/a')).toBeUndefined();
    cache.set('/b', 2);
    cache.clear();
    expect(cache.get('/b')).toBeUndefined();
  });

  it('ignores a set from a read that started before a clear', () => {
    const cache = createCache();
    const generation = cache.generation();
    cache.clear();
    cache.set('/a', 'stale', generation);
    expect(cache.get('/a')).toBeUndefined();
    cache.set('/a', 'fresh', cache.generation());
    expect(cache.get('/a')).toBe('fresh');
  });
});

describe('createPrimed', () => {
  it('hands an entry out once, also while it is still on its way', async () => {
    const primed = createPrimed();
    primed.set('/a', Promise.resolve(1));
    expect(await primed.take('/a')).toBe(1);
    expect(primed.take('/a')).toBeUndefined();
  });

  it('drops an entry that was not taken soon after it arrived', async () => {
    let time = 0;
    const primed = createPrimed({ ttl: 100, now: () => time });
    primed.set('/a', Promise.resolve(1));
    await Promise.resolve();
    time = 101;
    expect(primed.take('/a')).toBeUndefined();
  });

  it('forgets a failed entry and everything on a clear', async () => {
    const primed = createPrimed();
    primed.set('/a', Promise.reject(new Error('x')));
    primed.set('/b', Promise.resolve(2));
    await new Promise(resolve => setTimeout(resolve));
    expect(primed.take('/a')).toBeUndefined();
    primed.clear();
    expect(primed.take('/b')).toBeUndefined();
  });
});
