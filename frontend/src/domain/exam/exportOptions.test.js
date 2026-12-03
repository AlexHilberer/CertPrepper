import { describe, expect, it } from 'vitest';
import {
  countStates,
  findVariant,
  isBuilding,
  isBuiltOnRequest,
  onRequestAction,
  placementNotes,
  summaryStates,
  unverifiedQuery,
} from './exportOptions.js';

describe('placementNotes', () => {
  it('names the placement of each kind the exam has', () => {
    expect(placementNotes({ case_studies: 'inline', scenarios: 'appendix' })).toEqual([
      'Case studies with each question',
      'Scenarios in an appendix',
    ]);
  });

  it('leaves out kinds the exam does not have', () => {
    expect(placementNotes({ case_studies: null, scenarios: 'inline' })).toEqual(['Scenarios with each question']);
    expect(placementNotes({ case_studies: null, scenarios: null })).toEqual([]);
  });
});

describe('countStates', () => {
  it('counts the variants per state', () => {
    expect(countStates([{ state: 'ready' }, { state: 'outdated' }, { state: 'ready' }])).toEqual({
      ready: 2,
      outdated: 1,
      building: 0,
      missing: 0,
      failed: 0,
    });
  });
});

describe('findVariant', () => {
  const variants = [
    { key: 'a', content: 'questions', case_studies: 'appendix', scenarios: null },
    { key: 'b', content: 'questions', case_studies: 'inline', scenarios: null },
    { key: 'c', content: 'explained', case_studies: 'appendix', scenarios: null },
  ];
  const choice = { solutions: false, explanations: true, caseStudies: 'appendix', scenarios: 'inline' };

  it('maps the toggles to the content variant', () => {
    expect(findVariant(variants, choice).key).toBe('a');
    expect(findVariant(variants, { ...choice, solutions: true }).key).toBe('c');
    expect(findVariant(variants, { ...choice, solutions: true, explanations: false })).toBeUndefined();
  });

  it('matches only the placements the exam has', () => {
    expect(findVariant(variants, { ...choice, caseStudies: 'inline' }).key).toBe('b');
    expect(findVariant(variants, { ...choice, scenarios: 'appendix' }).key).toBe('a');
  });
});

describe('isBuilding', () => {
  it('is true while any variant builds', () => {
    expect(isBuilding([{ state: 'ready' }, { state: 'building' }])).toBe(true);
    expect(isBuilding([{ state: 'ready' }])).toBe(false);
    expect(isBuilding([])).toBe(false);
  });
});

describe('summaryStates', () => {
  it('lists the states that need attention with their counts, in display order', () => {
    const variants = [{ state: 'failed' }, { state: 'ready' }, { state: 'outdated' }, { state: 'outdated' }];
    expect(summaryStates(variants)).toEqual([
      ['outdated', 2],
      ['failed', 1],
    ]);
  });

  it('is empty when everything is up to date', () => {
    expect(summaryStates([{ state: 'ready' }])).toEqual([]);
  });
});

describe('unverified modes', () => {
  it('sends nothing for none, own for only mine and 1 for all', () => {
    expect(['none', 'own', 'all'].map(unverifiedQuery)).toEqual([undefined, 'own', '1']);
  });

  it('builds everything but none on request', () => {
    expect(['none', 'own', 'all'].map(isBuiltOnRequest)).toEqual([false, true, true]);
  });
});

describe('onRequestAction', () => {
  it('waits while building, downloads a current file, exports again when outdated and builds the first one', () => {
    expect(onRequestAction(undefined)).toBe('none');
    expect(onRequestAction({ state: 'building', url: '/x.pdf' })).toBe('building');
    expect(onRequestAction({ state: 'ready', url: '/x.pdf' })).toBe('download');
    expect(onRequestAction({ state: 'outdated', url: '/x.pdf' })).toBe('rebuild');
    expect(onRequestAction({ state: 'missing', url: null })).toBe('build');
    expect(onRequestAction({ state: 'failed', url: null })).toBe('build');
  });
});
