import { describe, expect, it } from 'vitest';
import { filterGroups, knownSelection, queryOfSelection, selectionFromParams, summarize } from './filterGroups.js';

const EXAM = {
  areas: [
    { id: 1, name: 'Compute', count: 5 },
    { id: 2, name: '', count: 2 },
  ],
  contexts: [
    { kind: 'none', count: 6 },
    { kind: 'scenario', count: 1 },
    { kind: 'case_study', count: 0 },
  ],
  type_counts: { statements: 2, multiple_choice: 5, dropdown: 0 },
};

describe('filterGroups', () => {
  it('offers areas and kinds with something to choose', () => {
    const groups = filterGroups(EXAM);
    expect(groups.map(group => group.key)).toEqual(['area', 'context', 'type']);
    expect(groups[0].options[1].label).toBe('No area');
    expect(groups[1].options.map(option => option.value)).toEqual(['none', 'scenario']);
    expect(groups[2].options.map(option => [option.value, option.label, option.count])).toEqual([
      ['multiple_choice', 'Multiple choice', 5],
      ['statements', 'Yes / No', 2],
    ]);
  });

  it('leaves out a group with a single choice', () => {
    expect(filterGroups({ areas: [{ id: 1, name: 'A', count: 1 }], contexts: [] })).toEqual([]);
  });
});

describe('summarize and knownSelection', () => {
  const groups = filterGroups(EXAM);

  it('names a single choice and counts several', () => {
    expect(summarize(groups, { area: ['1'], context: [] })).toBe('Compute');
    expect(summarize(groups, { area: ['1', '2'], context: ['scenario'] })).toBe('2 areas · Scenarios');
    expect(summarize(groups, { area: [], context: [] })).toBe('All questions');
  });

  it('does not throw on an unknown value', () => {
    expect(summarize(groups, { area: ['99'], context: ['bogus'] })).toBe('All questions');
    expect(summarize(groups, { area: ['1', '99'], context: [] })).toBe('Compute');
  });

  it('drops unknown values and missing keys', () => {
    expect(knownSelection(groups, { area: ['1', '99'] })).toEqual({ area: ['1'], context: [], type: [] });
  });
});

describe('filterGroups with a study record', () => {
  const exam = {
    areas: [
      { id: 1, name: 'Compute', count: 6 },
      { id: 2, name: 'Network', count: 4 },
    ],
    contexts: [],
  };

  it('adds nothing for an empty record', () => {
    expect(filterGroups(exam, { tags: {}, marked: [], boxes: {} }).map(group => group.key)).toEqual(['area']);
  });

  it('offers tags, the difficult mark and memory with counts', () => {
    const study = { tags: { vnet: [1, 2], alpha: [3] }, marked: [1, 4, 5], boxes: { 1: 1, 2: 3, 3: 5 } };
    const groups = filterGroups(exam, study);
    expect(groups.map(group => group.key)).toEqual(['area', 'tag', 'marked', 'memory']);
    expect(groups[1].options).toEqual([
      { value: 'alpha', label: 'alpha', count: 1 },
      { value: 'vnet', label: 'vnet', count: 2 },
    ]);
    expect(groups[2].options.map(option => option.count)).toEqual([3, 7]);
    expect(groups[3].options.map(option => [option.value, option.count])).toEqual([
      ['new', 7],
      ['poor', 1],
      ['medium', 1],
      ['good', 1],
    ]);
  });

  it('summarises and cleans selections of the study groups', () => {
    const groups = filterGroups(exam, { tags: { vnet: [1] }, marked: [], boxes: {} });
    expect(summarize(groups, { tag: ['vnet'] })).toBe('vnet');
    expect(knownSelection(groups, { tag: ['gone'] })).toEqual({ area: [], tag: [] });
  });
});

describe('selection and query string', () => {
  it('reads a selection from the query and writes it back', () => {
    const params = new URLSearchParams('tag=VNet&tag=vm&memory=poor&type=dropdown&page=3');
    const selection = selectionFromParams(params);
    expect(selection).toEqual({
      area: [],
      context: [],
      tag: ['VNet', 'vm'],
      marked: [],
      memory: ['poor'],
      type: ['dropdown'],
    });
    expect(queryOfSelection(selection)).toBe('type=dropdown&tag=VNet&tag=vm&memory=poor');
    expect(queryOfSelection({})).toBe('');
  });

  it('escapes a tag name', () => {
    expect(queryOfSelection({ tag: ['a-b&c'] })).toBe('tag=a-b%26c');
  });
});
