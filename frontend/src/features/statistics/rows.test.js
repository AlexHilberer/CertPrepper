import { describe, expect, it } from 'vitest';
import { NO_FILTER, buildRows, filterRows, pageCount, pageOf, sortWeakestFirst, stemPreview, viewUrl } from './rows.js';

const study = {
  enabled: true,
  boxes: { 1: 4, 2: 1, 3: 2 },
  marked: [3],
  tags: { vpn: [2], net: [2, 4] },
  stats: { 1: { practice: [5, 0, 0] }, 2: { practice: [0, 1, 2], exam: [0, 0, 1] }, 3: { cards: [0, 2, 1] } },
  totals: {},
};
const questions = [1, 2, 3, 4, 5].map(number => ({ number, stem: `Q${number}`, area: 'Net' }));

describe('stemPreview', () => {
  it('takes the first real line without markdown', () => {
    expect(stemPreview('\n## **Which** [service](http://x) uses `ssh`?\nmore')).toBe('Which service uses ssh?');
    expect(stemPreview('![pic](a.png)\nText here')).toBe('Text here');
  });
  it('cuts long text', () => {
    expect(stemPreview('a'.repeat(300)).length).toBe(120);
  });
});

describe('rows', () => {
  const rows = buildRows(questions, study);

  it('keeps only questions with a trace', () => {
    expect(rows.map(row => row.number)).toEqual([1, 2, 3, 4]);
    expect(rows[1]).toMatchObject({ tags: ['net', 'vpn'], group: 'poor', hasResults: true });
    expect(rows[3]).toMatchObject({ hasResults: false, box: 0, group: 'new' });
  });

  it('sorts by wrong, then partial, then box', () => {
    expect(sortWeakestFirst(rows).map(row => row.number)).toEqual([2, 3, 4, 1]);
  });

  const numbers = filter => filterRows(rows, { ...NO_FILTER, ...filter }).map(row => row.number);

  it('shows every row when nothing is chosen', () => {
    expect(numbers({})).toEqual([1, 2, 3, 4]);
  });

  it('filters by stage (any of the chosen) and by the difficult mark', () => {
    expect(numbers({ stages: ['poor'] })).toEqual([2, 3]);
    expect(numbers({ stages: ['medium'] })).toEqual([]);
    expect(numbers({ stages: ['poor', 'good'] })).toEqual([1, 2, 3]);
    expect(numbers({ marked: true })).toEqual([3]);
  });

  it('keeps rows with any of the tags, and a tag alone shows all its questions', () => {
    expect(numbers({ tags: ['vpn'] })).toEqual([2]);
    expect(numbers({ tags: ['vpn', 'net'] })).toEqual([2, 4]);
    expect(numbers({ tags: ['NET'] })).toEqual([]);
  });

  it('combines the groups with and', () => {
    expect(numbers({ stages: ['poor'], tags: ['net'] })).toEqual([2]);
    expect(numbers({ marked: true, tags: ['net'] })).toEqual([]);
  });

  it('pages', () => {
    expect(pageCount(0)).toBe(1);
    expect(pageCount(26)).toBe(2);
    expect(
      pageOf(
        Array.from({ length: 30 }, (_, i) => i),
        2,
      ),
    ).toHaveLength(5);
  });
});

describe('viewUrl', () => {
  it('opens one question alone in the practice page', () => {
    expect(viewUrl('/microsoft/az-900', 21)).toBe('/microsoft/az-900/questions?question=21&verified=0');
  });
});
