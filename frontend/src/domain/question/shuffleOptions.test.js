import { describe, expect, it } from 'vitest';
import { gradeQuestion } from '../../domain/question/grading.js';
import { fromStoredResponse, shuffleQuestion, toStoredResponse } from './shuffleOptions.js';

const choice = {
  id: 'x.1',
  type: 'multiple_choice',
  payload: {
    choices: ['One', 'Two', 'Three', 'Four', 'Five'].map((text, index) => ({ label: 'ABCDE'[index], text })),
    answers: ['B', 'D'],
  },
};

describe('shuffleQuestion', () => {
  it('keeps the correct choices correct after mixing and relabelling', () => {
    const mixed = shuffleQuestion(choice, 3).payload;
    expect(mixed.choices.map(item => item.label)).toEqual(['A', 'B', 'C', 'D', 'E']);
    expect(mixed.answers.map(label => mixed.choices.find(item => item.label === label).text).sort()).toEqual([
      'Four',
      'Two',
    ]);
  });

  it('is repeatable for one seed and differs between seeds', () => {
    expect(shuffleQuestion(choice, 3)).toEqual(shuffleQuestion(choice, 3));
    const orders = new Set(
      [1, 2, 3, 4, 5, 6].map(seed =>
        shuffleQuestion(choice, seed)
          .payload.choices.map(item => item.text)
          .join(),
      ),
    );
    expect(orders.size).toBeGreaterThan(1);
  });

  it('leaves choices alone when they point at each other', () => {
    const pointing = {
      ...choice,
      payload: {
        ...choice.payload,
        choices: [...choice.payload.choices.slice(0, 4), { label: 'E', text: 'All of the above' }],
      },
    };
    expect(shuffleQuestion(pointing, 3).payload).toBe(pointing.payload);
  });

  it('mixes dropdown options, drag items and statements but not blanks, slots or columns', () => {
    const dropdown = {
      id: 'x.2',
      type: 'dropdown',
      payload: { blanks: [{ id: 'b', options: ['a', 'b', 'c', 'd', 'e', 'f'], answer: 'c' }] },
    };
    const mixed = shuffleQuestion(dropdown, 1).payload.blanks[0];
    expect([...mixed.options].sort()).toEqual(['a', 'b', 'c', 'd', 'e', 'f']);
    expect(mixed.answer).toBe('c');
    const drag = {
      id: 'x.3',
      type: 'drag_drop',
      payload: { items: ['1', '2', '3', '4', '5'], slots: [{ id: 's', answer: '2' }] },
    };
    expect(shuffleQuestion(drag, 1).payload.slots).toBe(drag.payload.slots);
    const statements = {
      id: 'x.4',
      type: 'statements',
      payload: { columns: ['Yes', 'No'], statements: [1, 2, 3, 4, 5].map(n => ({ text: `s${n}`, answer: 'Yes' })) },
    };
    expect(shuffleQuestion(statements, 1).payload.columns).toBe(statements.payload.columns);
    expect(shuffleQuestion({ id: 'x.5', type: 'answer_reveal', payload: {} }, 1).payload).toEqual({});
  });
});

describe('mixing dropdown questions', () => {
  const blanks = ['a', 'b', 'c', 'd', 'e'].map(id => ({
    id,
    options: ['1', '2', '3', '4', '5'].map(n => `${id}${n}`),
    answer: `${id}2`,
  }));
  const dropdown = (extra = {}) => ({ id: 'x.6', type: 'dropdown', payload: { blanks, ...extra } });
  const idsOf = question => question.payload.blanks.map(blank => blank.id).join('');

  it('mixes the order of the dropdowns when there is no template', () => {
    const orders = new Set([1, 2, 3, 4, 5, 6].map(seed => idsOf(shuffleQuestion(dropdown(), seed))));
    expect(orders.size).toBeGreaterThan(1);
    const mixed = shuffleQuestion(dropdown(), 2).payload.blanks;
    for (const blank of mixed) {
      expect(blank.answer).toBe(`${blank.id}2`);
      expect([...blank.options].sort()).toEqual(blanks.find(item => item.id === blank.id).options);
    }
  });

  it('keeps the dropdowns of a text template in place but mixes their options', () => {
    const mixed = shuffleQuestion(dropdown({ template: 'x {{a}} y {{b}}', templateMode: 'prose' }), 3);
    expect(idsOf(mixed)).toBe('abcde');
    expect(mixed.payload.blanks[0].options).not.toEqual(blanks[0].options);
  });

  it('leaves code dropdowns as they are', () => {
    const code = dropdown({ template: 'x {{a}} y {{b}}', templateMode: 'code' });
    expect(shuffleQuestion(code, 3)).toBe(code);
  });

  it('grades a mixed dropdown by blank, whatever the row order', () => {
    const mixed = shuffleQuestion(dropdown(), 4);
    const response = Object.fromEntries(blanks.map(blank => [blank.id, blank.answer]));
    expect(gradeQuestion(mixed, response)).toEqual({ correct: 5, total: 5 });
  });
});

describe('saving answers while options are mixed', () => {
  const statements = {
    id: 'x.4',
    type: 'statements',
    payload: {
      columns: [],
      statements: ['a', 'b', 'c', 'd', 'e'].map((text, index) => ({ text, answer: index % 2 ? 'No' : 'Yes' })),
    },
  };

  it('stores a multiple choice answer by the original letters and shows it again under any mix', () => {
    for (const seed of [1, 2, 3, 4, 5]) {
      const mixed = shuffleQuestion(choice, seed);
      const shown = mixed.payload.answers;
      const stored = toStoredResponse(mixed, shown);
      expect([...stored].sort()).toEqual([...choice.payload.answers].sort());
      expect(fromStoredResponse(mixed, stored)).toEqual(shown);
      const other = shuffleQuestion(choice, seed + 10);
      expect(gradeQuestion(other, fromStoredResponse(other, stored))).toEqual({ correct: 1, total: 1 });
    }
  });

  it('keeps a wrong choice wrong when it is shown under another mix', () => {
    const mixed = shuffleQuestion(choice, 2);
    const wrongShown = mixed.payload.choices.find(item => !mixed.payload.answers.includes(item.label)).label;
    const stored = toStoredResponse(mixed, [wrongShown]);
    const other = shuffleQuestion(choice, 7);
    expect(gradeQuestion(other, fromStoredResponse(other, stored))).toEqual({ correct: 0, total: 1 });
  });

  it('stores statement answers by the original row', () => {
    for (const seed of [1, 2, 3]) {
      const mixed = shuffleQuestion(statements, seed);
      const answered = Object.fromEntries(
        mixed.payload.statements.map((statement, index) => [index, statement.answer]),
      );
      const stored = toStoredResponse(mixed, answered);
      expect(stored).toEqual({ 0: 'Yes', 1: 'No', 2: 'Yes', 3: 'No', 4: 'Yes' });
      expect(gradeQuestion(mixed, fromStoredResponse(mixed, stored))).toEqual({ correct: 5, total: 5 });
    }
  });

  it('leaves dropdown, drag and drop and unmixed answers as they are', () => {
    const dropdown = {
      id: 'x.2',
      type: 'dropdown',
      payload: { blanks: [{ id: 'b', options: ['a', 'b', 'c'], answer: 'c' }] },
    };
    const mixed = shuffleQuestion(dropdown, 1);
    expect(toStoredResponse(mixed, { b: 'c' })).toEqual({ b: 'c' });
    expect(fromStoredResponse(choice, ['A'])).toEqual(['A']);
    expect(toStoredResponse(mixed, undefined)).toBeUndefined();
  });

  it('keeps the original letters when choices point at each other and are not mixed', () => {
    const pointing = {
      ...choice,
      payload: {
        ...choice.payload,
        choices: [...choice.payload.choices.slice(0, 4), { label: 'E', text: 'All of the above' }],
      },
    };
    const mixed = shuffleQuestion(pointing, 3);
    expect(toStoredResponse(mixed, ['E'])).toEqual(['E']);
  });
});
