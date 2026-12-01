import { describe, expect, it } from 'vitest';
import { formatDate, formatDateTime, formatNumber, formatShortDay, percentOf, pluralize } from './format.js';

describe('format', () => {
  it('groups thousands', () => {
    expect(formatNumber(1234567)).toBe('1,234,567');
  });

  it('formats dates in one locale', () => {
    expect(formatShortDay('2026-03-02')).toBe('2 Mar');
    expect(formatDate('2026-03-02T10:00:00Z')).toMatch(/2026/);
    expect(formatDateTime('2026-03-02T10:00:00Z')).toMatch(/Mar 2026/);
  });

  it('returns an empty text for missing or invalid input', () => {
    expect(formatDate(null)).toBe('');
    expect(formatDateTime('')).toBe('');
    expect(formatDateTime('nonsense')).toBe('');
    expect(formatShortDay('nonsense')).toBe('');
  });

  it('pluralizes a count with an optional verb', () => {
    expect(pluralize(1, 'question')).toBe('1 question');
    expect(pluralize(0, 'question')).toBe('0 questions');
    expect(pluralize(1, 'question', ['is', 'are'])).toBe('1 question is');
    expect(pluralize(3, 'question', ['has', 'have'])).toBe('3 questions have');
    expect(pluralize(2, 'entry', undefined, 'entries')).toBe('2 entries');
    expect(pluralize(1, 'entry', undefined, 'entries')).toBe('1 entry');
  });
});

describe('percentOf', () => {
  it('rounds a share and gives 0 without a total', () => {
    expect(percentOf(2, 3)).toBe(67);
    expect(percentOf(5, 0)).toBe(0);
    expect(percentOf(undefined, undefined)).toBe(0);
  });
});
