import { withHidden, describe, expect, it } from 'vitest';
import {
  allTags,
  EMPTY_STUDY,
  isMarked,
  isUnseen,
  cleanTag,
  suggestTags,
  tagsOf,
  visibleTags,
  withResult,
  withHidden,
  withTags,
} from './studyRecord.js';

const study = { ...EMPTY_STUDY, tags: { net: [1, 2], vm: [2] }, marked: [2], boxes: { 1: 2 } };

describe('reading', () => {
  it("lists a question's tags sorted, its mark and all tags", () => {
    expect(tagsOf(study, 2)).toEqual(['net', 'vm']);
    expect(tagsOf(study, 9)).toEqual([]);
    expect(isMarked(study, 2)).toBe(true);
    expect(isMarked(study, 1)).toBe(false);
    expect(allTags(study)).toEqual(['net', 'vm']);
  });
});

describe('withTags', () => {
  it('replaces the tags of one question, keeping them as typed and dropping empty tags', () => {
    const next = withTags(study, 2, ['NET', ' New  Tag ', 'new_tag', '  '], undefined);
    expect(next.tags).toEqual({ net: [1], NET: [2], 'New  Tag': [2], new_tag: [2] });
    expect(next.marked).toEqual([2]);
    expect(study.tags.vm).toEqual([2]);
  });

  it('sets and clears the difficult mark only when told', () => {
    expect(withTags(study, 1, ['net'], true).marked).toEqual([1, 2]);
    expect(withTags(study, 2, ['net', 'vm'], false).marked).toEqual([]);
    expect(withTags(study, 2, ['net', 'vm']).marked).toEqual([2]);
  });
});

describe('withResult', () => {
  it('moves the box like the server and leaves the record alone when the mode is not kept', () => {
    expect(withResult(study, 1, { correct: 1, total: 1 }).boxes).toEqual({ 1: 3 });
    expect(withResult(study, 5, { correct: 0, total: 1 }).boxes).toEqual({ 1: 2, 5: 1 });
    const off = { ...study, tracking: { practice: true, exam: true, cards: false } };
    expect(withResult(off, 1, { correct: 1, total: 1 })).toEqual(off);
    expect(withResult(off, 1, { correct: 1, total: 1 }, undefined, 'practice').boxes).toEqual({ 1: 3 });
  });

  it('starts from the earlier box when a result is corrected', () => {
    expect(withResult(study, 1, { correct: 0, total: 1 }, 2).boxes).toEqual({ 1: 1 });
  });
});

describe('cleanTag', () => {
  it('keeps the tag as typed and only removes the spaces around it', () => {
    expect(cleanTag('  My Tag_1 ')).toBe('My Tag_1');
    expect(cleanTag('   ')).toBe('');
  });
});

describe('suggestTags', () => {
  const all = ['azure', 'Networking', 'vnet', 'subnet', 'storage'];
  it('offers every free tag for an empty field, up to the limit', () => {
    expect(suggestTags(all, ['vnet'], '')).toEqual(['azure', 'Networking', 'subnet', 'storage']);
    expect(suggestTags(all, [], '', 2)).toEqual(['azure', 'Networking']);
  });
  it('puts names that start with the text before names that contain it, ignoring case', () => {
    expect(suggestTags(all, [], 'NET')).toEqual(['Networking', 'vnet', 'subnet']);
    expect(suggestTags(all, [], ' st ')).toEqual(['storage']);
  });
  it('offers nothing for text that matches no tag', () => {
    expect(suggestTags(all, [], 'zzz')).toEqual([]);
  });
});

describe('isUnseen', () => {
  it('is true for a question without a box and false once it was answered', () => {
    expect(isUnseen({ boxes: { 1: 2 } }, 1)).toBe(false);
    expect(isUnseen({ boxes: { 1: 2 } }, 2)).toBe(true);
    expect(isUnseen({ boxes: { 3: 0 } }, 3)).toBe(true);
  });
});

describe('withHidden', () => {
  it('adds a question once and removes it again', () => {
    const hidden = withHidden(withHidden(EMPTY_STUDY, 4, true), 4, true);
    expect(hidden.hidden).toEqual([4]);
    expect(withHidden(hidden, 4, false).hidden).toEqual([]);
  });
});

describe('visibleTags', () => {
  it('caps the tags shown and counts the rest', () => {
    expect(visibleTags(['a', 'b', 'c', 'd', 'e'], 3)).toEqual({ shown: ['a', 'b', 'c'], more: 2 });
    expect(visibleTags(['a'], 3)).toEqual({ shown: ['a'], more: 0 });
    expect(visibleTags([], 3)).toEqual({ shown: [], more: 0 });
  });
});
