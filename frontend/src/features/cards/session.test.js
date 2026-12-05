import { describe, expect, it } from 'vitest';
import {
  EMPTY_COUNTS,
  adjustments,
  correctedResult,
  mixedCard,
  savedCounts,
  stripCounts,
  countResult,
  poolDistribution,
  recountResult,
  resultLine,
  resultOf,
} from './session.js';

describe('counters', () => {
  it('counts a card once and moves a corrected one', () => {
    const counted = countResult(EMPTY_COUNTS, 'wrong');
    expect(counted).toEqual({ seen: 1, good: 0, partial: 0, wrong: 1 });
    expect(recountResult(counted, 'wrong', 'good')).toEqual({ seen: 1, good: 1, partial: 0, wrong: 0 });
    expect(recountResult(counted, 'wrong', 'wrong')).toBe(counted);
  });
});

describe('resultOf', () => {
  it('keeps the box before and after, and a correction starts from the old box', () => {
    const reported = resultOf({ 7: 3 }, 7, { correct: 1, total: 1 });
    expect(reported).toEqual({ number: 7, previousBox: 3, outcome: 'good', box: 4 });
    expect(correctedResult(reported, 'wrong')).toMatchObject({ outcome: 'wrong', box: 1, previousBox: 3 });
  });

  it('puts a new card in box 1 or 2', () => {
    expect(resultOf({}, 1, { correct: 1, total: 1 }).box).toBe(2);
    expect(resultOf({}, 1, { correct: 1, total: 2 }).box).toBe(1);
  });
});

describe('resultLine', () => {
  it('names the outcome and the box', () => {
    expect(resultLine({ outcome: 'partial', box: 2 })).toBe('Partly right · box 2 of 5');
    expect(resultLine({ outcome: 'good', box: 2 }, false)).toBe('Good');
  });
});

describe('adjustments', () => {
  it('offers the opposite of the outcome', () => {
    expect(adjustments('wrong').map(item => item.outcome)).toEqual(['good']);
    expect(adjustments('good').map(item => item.outcome)).toEqual(['wrong']);
    expect(adjustments('partial').map(item => item.outcome)).toEqual(['good', 'wrong']);
  });
});

describe('poolDistribution', () => {
  it('groups the boxes of the pool', () => {
    const boxes = { 1: 1, 2: 2, 3: 3, 4: 5, 9: 4 };
    const counts = poolDistribution([1, 2, 3, 4, 5], boxes).map(group => [group.label, group.count]);
    expect(counts).toEqual([
      ['New', 1],
      ['Poor', 2],
      ['Medium', 1],
      ['Good', 1],
    ]);
  });
});

describe('the saved strip', () => {
  const stats = { 1: { cards: [2, 1, 0] }, 2: { practice: [1, 0, 0] }, 3: { cards: [0, 0, 1] } };

  it('adds up the card results of the questions in scope', () => {
    const saved = savedCounts(stats, [1, 2, 3]);
    expect([saved.good, saved.partial, saved.wrong, saved.seen.size]).toEqual([2, 1, 1, 2]);
  });

  it('adds the session without counting a repeated card twice as seen', () => {
    const saved = savedCounts(stats, [1, 2, 3]);
    const strip = stripCounts(saved, new Set([1, 2]), { seen: 2, good: 1, partial: 0, wrong: 1 });
    expect(strip).toEqual({ seen: 3, good: 3, partial: 1, wrong: 2 });
  });

  it('leaves out what a resumed session already holds', () => {
    const saved = savedCounts(stats, [1]);
    const strip = stripCounts(
      saved,
      new Set(),
      { seen: 1, good: 1, partial: 0, wrong: 0 },
      { seen: 1, good: 1, partial: 0, wrong: 0 },
    );
    expect(strip.good).toBe(2);
  });
});

describe('mixedCard', () => {
  const choices = text => 'ABCDEF'.split('').map(label => ({ label, text: text(label) }));
  const question = {
    id: 'x.1',
    type: 'multiple_choice',
    payload: { choices: choices(l => `option ${l}`), answers: ['A'] },
  };
  const orderOf = card => card.payload.choices.map(choice => choice.text).join();

  it('leaves the card as it is without a seed', () => {
    expect(mixedCard(question, '', 3)).toBe(question);
    expect(mixedCard(undefined, '7', 3)).toBeUndefined();
  });

  it('gives the same order for the same draw and new orders for later draws', () => {
    expect(orderOf(mixedCard(question, '7', 4))).toBe(orderOf(mixedCard(question, '7', 4)));
    const orders = new Set(Array.from({ length: 30 }, (_, draw) => orderOf(mixedCard(question, '7', draw))));
    expect(orders.size).toBeGreaterThan(1);
  });

  it('keeps options that refer to each other in place', () => {
    const positional = {
      ...question,
      payload: { choices: choices(l => (l === 'F' ? 'All of the above' : l)), answers: ['F'] },
    };
    expect(orderOf(mixedCard(positional, '7', 1))).toBe(orderOf(positional));
  });
});
