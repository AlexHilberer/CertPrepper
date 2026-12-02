import { describe, expect, it } from 'vitest';
import { knownExamCode, rememberExamCodes } from './examCodes.js';

describe('exam codes', () => {
  it('remembers codes from lists and single exams and returns what it was given', () => {
    const list = [{ slug: 'ai-500', code: 'AI-500' }, { slug: 'no-code' }];
    expect(rememberExamCodes(list)).toBe(list);
    rememberExamCodes({ slug: 'cca-f', code: 'CCAR-F' });
    expect(knownExamCode('ai-500')).toBe('AI-500');
    expect(knownExamCode('cca-f')).toBe('CCAR-F');
    expect(knownExamCode('no-code')).toBeUndefined();
  });
});
