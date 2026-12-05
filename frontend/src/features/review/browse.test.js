import { describe, expect, it } from 'vitest';
import {
  browseRequest,
  emptyText,
  headProblems,
  overviewRequest,
  migrateKind,
  presetOf,
  rowQuestion,
  searchHint,
  verifierStateOf,
  visiblePresets,
} from './browse.js';

const params = text => new URLSearchParams(text);
const request = text => {
  const found = params(text);
  return browseRequest({ get: key => found.get(key) ?? '', getAll: key => found.getAll(key), page: 1 });
};

describe('presetOf', () => {
  it('falls back to the review list for an unknown preset', () => {
    expect(presetOf('retired')).toBe('retired');
    expect(presetOf('nope')).toBe('unverified');
    expect(presetOf('')).toBe('unverified');
  });
  it('maps the old verifier presets and the verifier itself to the verifier', () => {
    expect(presetOf('unchecked')).toBe('verifier');
    expect(presetOf('findings')).toBe('verifier');
    expect(presetOf('verifier')).toBe('verifier');
  });
});

describe('visiblePresets', () => {
  const ids = list => list.map(item => item.id);
  it('hides the check presets when nothing in the scope can be checked', () => {
    expect(ids(visiblePresets({ unchecked: 0, findings: 0 }, null, 'unverified'))).toEqual([
      'unverified',
      'problems',
      'retired',
      'all',
    ]);
  });
  it('offers them for a checkable exam, for counts above 0 or while one is open', () => {
    expect(visiblePresets({ unchecked: 0, findings: 0 }, { checkable: true }, 'all')).toHaveLength(5);
    expect(visiblePresets({ unchecked: 4, findings: 0 }, null, 'all')).toHaveLength(5);
    expect(ids(visiblePresets({ unchecked: 0, findings: 0 }, null, 'verifier'))).toContain('verifier');
  });
});

describe('verifierStateOf', () => {
  it('reads old preset links, the check param and falls back to needs a look', () => {
    expect(verifierStateOf('unchecked', '')).toBe('unchecked');
    expect(verifierStateOf('findings', 'ok')).toBe('findings');
    expect(verifierStateOf('verifier', 'ok')).toBe('ok');
    expect(verifierStateOf('verifier', 'nope')).toBe('findings');
    expect(verifierStateOf('', '')).toBe('findings');
  });
});

describe('emptyText', () => {
  it('has a line for every preset and verifier state', () => {
    expect(emptyText('retired', 'findings')).toBe('No retired questions.');
    expect(emptyText('verifier', 'unchecked')).toBe('Every question is checked.');
    expect(emptyText('verifier', 'ok')).toMatch(/still correct/);
    expect(emptyText('retired', 'findings', true)).toMatch(/Clear the search/);
  });
});

describe('overviewRequest', () => {
  const params = values => ({ get: key => values[key] ?? '', getAll: key => [].concat(values[key] ?? []) });

  it('asks for the scope of the counts: the exam, its areas, types and check results', () => {
    expect(overviewRequest(params({ exam: 'az-900', area: ['1', '2'], type: ['dropdown'], verdict: ['ok'] }))).toEqual({
      exam: 'az-900',
      area: ['1', '2'],
      type: ['dropdown'],
      verdict: ['ok'],
    });
  });

  it('leaves areas out without an exam, since areas belong to one exam', () => {
    expect(overviewRequest(params({ area: ['1'] })).area).toEqual([]);
  });
});

describe('searchHint', () => {
  it('asks for 3 characters only across exams', () => {
    expect(searchHint('ab', '')).toMatch(/at least 3/);
    expect(searchHint('ab', 'az-900')).toBe('');
    expect(searchHint('abc', '')).toBe('');
    expect(searchHint('  ', '')).toBe('');
  });
});

describe('browseRequest', () => {
  it('reads the filters from the address', () => {
    expect(request('exam=az-900&q=sky&preset=findings&area=1&area=2&type=dropdown&verdict=outdated')).toEqual({
      exam: 'az-900',
      q: 'sky',
      preset: 'findings',
      area: ['1', '2'],
      type: ['dropdown'],
      verdict: ['outdated'],
      page: 1,
      pageSize: 10,
    });
  });
  it('drops areas without an exam and a too short search over all exams', () => {
    const found = request('q=ab&area=1');
    expect(found.q).toBe('');
    expect(found.area).toEqual([]);
  });
  it('maps the verifier states onto the backend presets and verdicts', () => {
    expect(request('preset=verifier')).toMatchObject({ preset: 'findings', verdict: [] });
    expect(request('preset=verifier&check=unchecked&verdict=failed')).toMatchObject({
      preset: 'unchecked',
      verdict: ['failed'],
    });
    expect(request('preset=verifier&check=ok&verdict=failed')).toMatchObject({ preset: 'all', verdict: ['ok'] });
    expect(request('preset=verifier&check=all&verdict=outdated')).toMatchObject({
      preset: 'all',
      verdict: ['outdated'],
    });
  });
  it('keeps old preset links working', () => {
    expect(request('preset=unchecked')).toMatchObject({ preset: 'unchecked' });
    expect(request('preset=findings')).toMatchObject({ preset: 'findings' });
  });
  it('sends the problem filter and its state only for the problems preset', () => {
    expect(request('preset=problems&problem=no_area&state=bogus')).toMatchObject({ problem: 'no_area', state: 'open' });
    expect(request('preset=all&problem=no_area')).not.toHaveProperty('problem');
  });
});

describe('rowQuestion', () => {
  it('puts the exam and the problems on the question', () => {
    const result = {
      exam_slug: 'az-900',
      exam_code: 'AZ-900',
      provider_slug: 'microsoft',
      question: { id: 'az-900.1', number: 1 },
      problems: [{ id: 'no_area' }],
    };
    expect(rowQuestion(result)).toMatchObject({ id: 'az-900.1', exam_code: 'AZ-900', problems: [{ id: 'no_area' }] });
    expect(rowQuestion({ ...result, problems: undefined }).problems).toEqual([]);
  });
});

describe('migrateKind', () => {
  it('maps the old list kinds to the Questions tab with a preset', () => {
    expect(migrateKind(params('kind=problems&exam=az-900&state=all')).toString()).toBe(
      'kind=questions&exam=az-900&state=all&preset=problems',
    );
    expect(migrateKind(params('kind=checks')).toString()).toBe('kind=questions&preset=verifier&check=unchecked');
    expect(migrateKind(params('kind=retired')).get('preset')).toBe('retired');
  });
  it('drops the preset for the default one and leaves other tabs alone', () => {
    expect(migrateKind(params('kind=unverified&exam=x')).toString()).toBe('kind=questions&exam=x');
    expect(migrateKind(params('kind=flags'))).toBe(null);
    expect(migrateKind(params('kind=questions'))).toBe(null);
    expect(migrateKind(params(''))).toBe(null);
  });
});

describe('headProblems', () => {
  const problems = [
    { id: 'no_area', accepted: false },
    { id: 'reveal_only', accepted: true },
  ];
  it('lists only the open problems', () => {
    expect(headProblems(problems)).toEqual([problems[0]]);
  });
});
