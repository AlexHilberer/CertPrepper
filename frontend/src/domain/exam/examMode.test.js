import { describe, expect, it } from 'vitest';
import {
  isScenario,
  scorePercent,
  stepBackTarget,
  answerState,
  defaultMinutes,
  formatClock,
  groupLabel,
  isPassed,
  lockAfterLeaving,
  maxPoints,
  needsSelfCheck,
  questionResults,
  reachableIndexes,
  remainingSeconds,
  scoreExam,
  scoreQuestion,
  weightsBody,
  weightsFromPreference,
  weightsPreference,
} from './examMode.js';

const dragDrop = {
  number: 1,
  type: 'drag_drop',
  area: 'Compute',
  payload: {
    slots: [
      { id: 'a', answer: 'x' },
      { id: 'b', answer: 'y' },
      { id: 'c', answer: 'z' },
    ],
  },
};
const choice = { number: 2, type: 'multiple_choice', area: 'Compute', payload: { answers: ['A', 'C'] } };
const statements = {
  number: 3,
  type: 'statements',
  area: 'Network',
  payload: { statements: [{ answer: true }, { answer: false }] },
};
const reveal = { number: 4, type: 'answer_reveal', area: 'Network', payload: {} };
const caseQuestion = {
  number: 5,
  type: 'multiple_choice',
  area: 'Compute',
  panel: { kind: 'case_study' },
  payload: { answers: ['B'] },
};

describe('scoring', () => {
  it('counts every solution as a point', () => {
    expect(maxPoints(dragDrop)).toBe(3);
    expect(maxPoints(choice)).toBe(2);
    expect(maxPoints(statements)).toBe(2);
    expect(maxPoints(reveal)).toBe(1);
  });

  it('gives a drag and drop with three targets up to three points', () => {
    expect(scoreQuestion(dragDrop, { a: 'x', b: 'y', c: 'z' })).toEqual({ points: 3, max: 3 });
    expect(scoreQuestion(dragDrop, { a: 'x', b: 'wrong' })).toEqual({ points: 1, max: 3 });
  });

  it('rewards correct ticks and subtracts wrong ones without going below zero', () => {
    expect(scoreQuestion(choice, ['A', 'C'])).toEqual({ points: 2, max: 2 });
    expect(scoreQuestion(choice, ['A'])).toEqual({ points: 1, max: 2 });
    expect(scoreQuestion(choice, ['A', 'B'])).toEqual({ points: 0, max: 2 });
    expect(scoreQuestion(choice, ['B', 'D'])).toEqual({ points: 0, max: 2 });
    expect(scoreQuestion(choice, [])).toEqual({ points: 0, max: 2 });
  });

  it("scores a reveal question by the user's own verdict", () => {
    expect(scoreQuestion(reveal, {}, true)).toEqual({ points: 1, max: 1 });
    expect(scoreQuestion(reveal, {}, false)).toEqual({ points: 0, max: 1 });
  });
});

describe('scoreExam', () => {
  const questions = [dragDrop, choice, statements, reveal, caseQuestion];
  const responses = { 1: { a: 'x', b: 'y', c: 'z' }, 2: ['A'], 5: ['B'] };

  it('totals the points and groups them by area, with case study and scenario as groups of their own', () => {
    const result = scoreExam(questions, responses, { 4: true });
    expect(result).toMatchObject({ points: 6, max: 9, percent: 66 });
    expect(result.groups.map(group => [group.label, group.points, group.max])).toEqual([
      ['Compute', 4, 5],
      ['Network', 1, 3],
      ['Case study', 1, 1],
    ]);
  });

  it('counts blank questions as zero', () => {
    expect(scoreExam(questions, {}, {}).points).toBe(0);
  });

  it('names the group of a question', () => {
    expect(groupLabel(caseQuestion)).toBe('Case study');
    expect(groupLabel({ panel: { kind: 'scenario' }, area: 'X' })).toBe('Scenario');
    expect(groupLabel({ area: null })).toBe('No area');
  });
});

describe('questionResults', () => {
  it('gives the points earned out of the points possible for each question, blank ones as zero', () => {
    const questions = [dragDrop, choice, reveal];
    expect(questionResults(questions, { 1: { a: 'x', b: 'y', c: 'q' }, 2: ['A'] }, { 4: true })).toEqual([
      { number: 1, correct: 2, total: 3 },
      { number: 2, correct: 1, total: 2 },
      { number: 4, correct: 1, total: 1 },
    ]);
    expect(questionResults([choice], {}, {})).toEqual([{ number: 2, correct: 0, total: 2 }]);
  });
});

describe('the pass mark', () => {
  it('needs the share of the total only', () => {
    expect(isPassed(7, 10, 70)).toBe(true);
    expect(isPassed(69, 100, 70)).toBe(false);
    expect(isPassed(0, 0, 70)).toBe(false);
  });
});

describe('time', () => {
  it('allows a minute and a half per question by default', () => {
    expect(defaultMinutes(60)).toBe(90);
    expect(defaultMinutes(1)).toBe(2);
  });

  it('counts down to zero and never below', () => {
    expect(remainingSeconds(10_500, 10_000)).toBe(1);
    expect(remainingSeconds(10_000, 20_000)).toBe(0);
  });

  it('formats the clock', () => {
    expect(formatClock(65)).toBe('01:05');
    expect(formatClock(5400)).toBe('1:30:00');
  });
});

describe('setup helpers', () => {
  it('turns typed weights into the wish, ignoring blanks and nonsense', () => {
    expect(weightsBody({ 1: '3', 2: '', 3: 'abc', none: '1' })).toEqual({ 1: 3, none: 1 });
    expect(weightsBody({ 1: '', 2: '0' })).toBeUndefined();
  });

  it('restores stored weights as text for the areas that still exist', () => {
    expect(weightsFromPreference({ 1: 3, 2: 0.5, 9: 1 }, [{ id: 1 }, { id: 2 }])).toEqual({ 1: '3', 2: '0.5' });
    expect(weightsFromPreference(undefined, [{ id: 1 }])).toEqual({});
  });

  it('puts only valid typed weights of this exam into the preference map', () => {
    const map = { 'dp-700': { 1: 2 } };
    expect(weightsPreference(map, 'az-900', { 1: '3', 2: '', 3: '-1', 4: 'x' })).toEqual({
      'dp-700': { 1: 2 },
      'az-900': { 1: 3 },
    });
    expect(weightsPreference({ ...map, 'az-900': { 1: 3 } }, 'az-900', { 1: '' })).toEqual(map);
  });

  it('asks for a self check only when reveal questions are in the exam', () => {
    expect(needsSelfCheck([choice, reveal])).toBe(true);
    expect(needsSelfCheck([choice])).toBe(false);
  });
});

describe('the scenario lock', () => {
  const ordinary = number => ({ number, type: 'multiple_choice', payload: { answers: ['A'] } });
  const scenario = number => ({
    number,
    type: 'multiple_choice',
    panel: { kind: 'scenario' },
    payload: { answers: ['A'] },
  });
  const questions = [ordinary(1), ordinary(2), scenario(10), scenario(11), scenario(12)];

  it('locks a scenario question once it is left, and only those', () => {
    expect(lockAfterLeaving([], questions[2])).toEqual([10]);
    expect(lockAfterLeaving([10], questions[2])).toEqual([10]);
    expect(lockAfterLeaving([], questions[0])).toEqual([]);
  });

  it('lets ordinary questions be revisited and opens scenario questions one at a time', () => {
    expect([...reachableIndexes(questions, [], 0)]).toEqual([0, 1, 2]);
    expect([...reachableIndexes(questions, [], 1)]).toEqual([0, 1, 2]);
  });

  it('never goes back to a scenario question that was left', () => {
    expect([...reachableIndexes(questions, [], 2)]).toEqual([0, 1, 2, 3]);
    expect([...reachableIndexes(questions, [10], 3)]).toEqual([0, 1, 3, 4]);
    expect([...reachableIndexes(questions, [10, 11], 4)]).toEqual([0, 1, 4]);
    expect([...reachableIndexes(questions, [10, 11, 12], 4)]).toEqual([0, 1]);
  });

  it('cannot skip ahead past an unanswered scenario question', () => {
    expect(reachableIndexes(questions, [], 0).has(4)).toBe(false);
    expect(reachableIndexes(questions, [], 0).has(3)).toBe(false);
  });

  it('describes each question for the overview', () => {
    expect(answerState(ordinary(1), [], false)).toBe('open');
    expect(answerState(ordinary(1), ['A'], false)).toBe('answered');
    expect(answerState({ type: 'answer_reveal' }, {}, false)).toBe('selfcheck');
    expect(answerState(scenario(10), ['A'], true)).toBe('locked');
  });

  it('does not lock a scenario question that was only announced, never shown', () => {
    expect(lockAfterLeaving([], questions[2], false)).toEqual([]);
    expect([...reachableIndexes(questions, [], 2, false)]).toEqual([0, 1, 2]);
  });

  it('steps back from the scenario warning to the closest ordinary question', () => {
    expect(stepBackTarget(questions, 2)).toBe(1);
    expect(stepBackTarget([scenario(1), scenario(2)], 1)).toBe(-1);
  });
});

describe('scorePercent and isScenario', () => {
  it('rounds the share down and treats an empty total as zero', () => {
    expect(scorePercent(1, 3)).toBe(33);
    expect(scorePercent(2, 3)).toBe(66);
    expect(scorePercent(0, 0)).toBe(0);
  });

  it('never shows the pass mark for a score that fails it', () => {
    expect(scorePercent(139, 200)).toBe(69);
    expect(isPassed(139, 200, 70)).toBe(false);
    expect(scorePercent(7, 10)).toBe(70);
    expect(isPassed(7, 10, 70)).toBe(true);
  });

  it('recognises scenario questions only', () => {
    expect(isScenario({ panel: { kind: 'scenario' } })).toBe(true);
    expect(isScenario({ panel: { kind: 'case_study' } })).toBe(false);
    expect(isScenario({})).toBe(false);
  });
});
