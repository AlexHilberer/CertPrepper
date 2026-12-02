import { describe, expect, it } from 'vitest';
import {
  activeOptionCount,
  newSeed,
  parseFocus,
  parseRetired,
  parseSeed,
  runnerQuery,
  runnerSettings,
} from './preferences.js';

const PREFERENCES = { page_size: 10, verified_only: true, own_unverified_practice: false, reveal_solutions: true };

describe('runnerSettings', () => {
  it('falls back to the saved practice defaults', () => {
    expect(runnerSettings(new URLSearchParams(''), PREFERENCES)).toEqual({
      page: 1,
      pageSize: 10,
      isVerifiedOnly: true,
      isOwnUnverified: false,
    });
  });

  it('lets the URL override the defaults', () => {
    expect(runnerSettings(new URLSearchParams('page=3&size=50&own=1&verified=0'), PREFERENCES)).toEqual({
      page: 3,
      pageSize: 50,
      isVerifiedOnly: false,
      isOwnUnverified: true,
    });
    expect(
      runnerSettings(new URLSearchParams('own=0'), { ...PREFERENCES, own_unverified_practice: true }).isOwnUnverified,
    ).toBe(false);
  });

  it('ignores invalid page and size values', () => {
    expect(runnerSettings(new URLSearchParams('page=0&size=7'), PREFERENCES)).toMatchObject({ page: 1, pageSize: 10 });
    expect(runnerSettings(new URLSearchParams('page=abc&size=-5'), { ...PREFERENCES, page_size: 25 })).toMatchObject({
      page: 1,
      pageSize: 25,
    });
  });
});

describe('runnerQuery', () => {
  it('writes page, size and the filters', () => {
    const query = runnerQuery(
      {
        page: 2,
        size: 25,
        filters: { area: ['1', '3'], context: ['scenario'] },
        verifiedOnly: true,
        ownUnverified: false,
        retired: 'hide',
      },
      PREFERENCES,
    );
    expect(query.toString()).toBe('page=2&size=25&area=1&area=3&context=scenario');
  });

  it('only writes own-unverified and retired when they differ from the defaults', () => {
    const query = runnerQuery(
      {
        page: 1,
        size: 10,
        filters: { area: [], context: [] },
        verifiedOnly: true,
        ownUnverified: true,
        retired: 'only',
      },
      PREFERENCES,
    );
    expect(query.toString()).toBe('page=1&size=10&own=1&retired=only');
  });

  it('keeps the question to focus on when it is given', () => {
    const base = {
      page: 2,
      size: 10,
      filters: { area: [] },
      verifiedOnly: true,
      ownUnverified: false,
      retired: 'hide',
    };
    expect(runnerQuery({ ...base, focus: 21 }, PREFERENCES).toString()).toBe('page=2&size=10&focus=21');
    expect(runnerQuery(base, PREFERENCES).toString()).toBe('page=2&size=10');
  });

  it('keeps the single question that is shown alone', () => {
    const base = {
      page: 1,
      size: 10,
      filters: { area: [] },
      verifiedOnly: true,
      ownUnverified: false,
      retired: 'hide',
    };
    expect(runnerQuery({ ...base, question: 7 }, PREFERENCES).toString()).toBe('page=1&size=10&question=7');
  });
});

describe('parseRetired', () => {
  it('accepts show and only, everything else hides', () => {
    expect([parseRetired('show'), parseRetired('only'), parseRetired('x'), parseRetired(null)]).toEqual([
      'show',
      'only',
      'hide',
      'hide',
    ]);
  });
});

describe('the two shuffles', () => {
  const query = changes =>
    runnerQuery(
      {
        page: 1,
        size: 10,
        filters: { area: [], context: [] },
        verifiedOnly: true,
        ownUnverified: false,
        retired: 'hide',
        random: '',
        mix: '',
        ...changes,
      },
      PREFERENCES,
    ).toString();

  it('are separate URL values, written only when on', () => {
    expect(query({})).toBe('page=1&size=10');
    expect(query({ random: '123' })).toBe('page=1&size=10&random=123');
    expect(query({ mix: '456' })).toBe('page=1&size=10&mix=456');
    expect(query({ random: '123', mix: '456' })).toBe('page=1&size=10&random=123&mix=456');
  });

  it('read only whole digits as a seed', () => {
    expect(parseSeed('42')).toBe('42');
    for (const bad of ['', 'abc', '1e9', '12345678901', '-5', null, undefined]) expect(parseSeed(bad)).toBe('');
  });

  it('make a fresh numeric seed', () => {
    expect(newSeed()).toMatch(/^\d{1,9}$/);
  });
});

describe('activeOptionCount', () => {
  const base = {
    filters: { area: [], context: [] },
    retired: 'hide',
    isOwnUnverified: false,
    isRevealed: false,
    random: '',
    mix: '',
  };

  it('counts each option that is on, a filter group once', () => {
    expect(activeOptionCount(base)).toBe(0);
    expect(activeOptionCount({ ...base, filters: { area: ['1', '2'], context: ['none'] } })).toBe(1);
    expect(
      activeOptionCount({
        ...base,
        retired: 'only',
        isOwnUnverified: true,
        isRevealed: true,
        random: '1',
        mix: '2',
        filters: { area: ['1'], context: [] },
      }),
    ).toBe(6);
  });
});

describe('parseFocus', () => {
  it('accepts a question number only', () => {
    expect(parseFocus('4')).toBe(4);
    expect(parseFocus('0x4')).toBeNull();
    expect(parseFocus('-1')).toBeNull();
    expect(parseFocus(null)).toBeNull();
  });
});
