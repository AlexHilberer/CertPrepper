import { describe, expect, it } from 'vitest';
import { continueUrl } from './progress.js';

describe('continueUrl', () => {
  it('focuses the first unanswered question', () => {
    expect(continueUrl('/a/b/questions', { resume_page: 2, resume_number: 14 })).toBe('/a/b/questions?page=2&focus=14');
  });

  it('leaves focus out when everything is answered', () => {
    expect(continueUrl('/a/b/questions', { resume_page: 1, resume_number: null })).toBe('/a/b/questions?page=1');
  });

  it('keeps the random order the position was counted in', () => {
    expect(continueUrl('/a/b/questions', { resume_page: 3, resume_number: 9 }, '795578843')).toBe(
      '/a/b/questions?page=3&random=795578843&focus=9',
    );
  });
});
