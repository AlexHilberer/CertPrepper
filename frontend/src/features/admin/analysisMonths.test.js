import { describe, expect, it } from 'vitest';
import { answerTotal, goodShare, monthLabel, sortPeople, trimmedMonths } from './analysisMonths.js';

describe('analysisMonths', () => {
  it('labels a month', () => {
    expect(monthLabel('2026-03')).toBe('Mar 2026');
    expect(monthLabel('nonsense')).toBe('nonsense');
  });

  it('totals answers and the good share', () => {
    expect(answerTotal([2, 1, 1])).toBe(4);
    expect(goodShare([2, 1, 1])).toBe(50);
    expect(goodShare([0, 0, 0])).toBeNull();
  });

  it('cuts empty months at the old end', () => {
    const month = (name, attempts) => ({ month: name, attempts, hidden: 0, last_active_exams: 0 });
    const list = [month('c', 0), month('b', 2), month('a', 0)];
    expect(trimmedMonths(list).map(item => item.month)).toEqual(['c', 'b']);
    expect(trimmedMonths([month('x', 0)])).toEqual([]);
  });

  it('sorts people by name, answers and last visit', () => {
    const people = [
      { name: 'Bo', answers: { practice: 1, exam: 0, cards: 3 }, last_seen_at: null },
      { name: 'Al', answers: { practice: 5, exam: 1, cards: 0 }, last_seen_at: '2026-01-02' },
    ];
    expect(sortPeople(people, 'name').map(p => p.name)).toEqual(['Al', 'Bo']);
    expect(sortPeople(people, 'answers').map(p => p.name)).toEqual(['Al', 'Bo']);
    expect(sortPeople(people, 'cards').map(p => p.name)).toEqual(['Bo', 'Al']);
    expect(sortPeople(people, 'last_seen_at').map(p => p.name)).toEqual(['Al', 'Bo']);
  });
});
