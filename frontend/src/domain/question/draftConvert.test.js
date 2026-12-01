import { describe, expect, it } from 'vitest';
import { draftToQuestion, draftToSubmission, questionToDraft } from './draftConvert.js';
import { draft } from '../../testing/draft.js';

describe('draftToSubmission', () => {
  it('turns ticked choices into answer labels', () => {
    const choices = [
      { text: 'Yes', isCorrect: false },
      { text: 'No', isCorrect: true },
      { text: 'Maybe', isCorrect: true },
    ];
    expect(draftToSubmission(draft({ choices }))).toEqual({
      type: 'multiple_choice',
      area_id: 7,
      stem: 'What?',
      explanation: '',
      answer_text: '',
      payload: { choices: [{ text: 'Yes' }, { text: 'No' }, { text: 'Maybe' }], answers: ['B', 'C'] },
      panel_id: null,
      new_panel: null,
    });
  });

  it('sends dropdown answers as option text and the template only for template layouts', () => {
    const dropdown = {
      layout: 'code',
      template: 'az {{blank_1}}',
      blanks: [{ id: 'blank_1', label: '', options: ['create', 'delete'], answerIndex: 1 }],
    };
    expect(draftToSubmission(draft({ type: 'dropdown', dropdown })).payload).toEqual({
      template: 'az {{blank_1}}',
      templateMode: 'code',
      blanks: [{ id: 'blank_1', label: '', options: ['create', 'delete'], answer: 'delete' }],
    });
    expect(
      draftToSubmission(draft({ type: 'dropdown', dropdown: { ...dropdown, layout: 'rows' } })).payload.template,
    ).toBe('');
  });

  it('sends drag and drop answers as item text', () => {
    const dragDrop = {
      layout: 'rows',
      template: 'ignored',
      items: ['A', 'B'],
      slots: [{ id: 'target_1', label: 'First', answerIndex: 1 }],
      reuse: true,
    };
    expect(draftToSubmission(draft({ type: 'drag_drop', dragDrop })).payload).toEqual({
      template: '',
      templateMode: '',
      items: ['A', 'B'],
      reuse: true,
      slots: [{ id: 'target_1', label: 'First', answer: 'B' }],
    });
  });

  it('only sends the answer text and panel that apply', () => {
    const body = draftToSubmission(
      draft({ type: 'answer_reveal', answerText: 'It is B', panelMode: 'existing', panelId: '3' }),
    );
    expect([body.answer_text, body.panel_id, body.new_panel, body.payload]).toEqual(['It is B', '3', null, {}]);
    const withNewPanel = draftToSubmission(
      draft({ answerText: 'unused', panelMode: 'new', newPanel: { kind: 'scenario', title: 'S', markdown: 'M' } }),
    );
    expect([withNewPanel.answer_text, withNewPanel.panel_id, withNewPanel.new_panel]).toEqual([
      '',
      null,
      { kind: 'scenario', title: 'S', markdown: 'M' },
    ]);
  });
});

describe('draftToQuestion', () => {
  const exam = { areas: [{ id: 7, name: 'Compute' }], panels: [{ id: 3, kind: 'case_study', title: 'Contoso' }] };

  it('builds a preview question with labels, columns and area name', () => {
    const question = draftToQuestion(
      draft({ type: 'statements', statements: [{ text: 'Sky is blue', answer: 'Yes' }] }),
      exam,
    );
    expect([question.area, question.status, question.payload.columns]).toEqual([
      'Compute',
      'Unverified',
      ['Yes', 'No'],
    ]);
    expect(draftToQuestion(draft({}), exam).payload.choices[1]).toEqual({ label: 'B', text: '' });
  });

  it('shows the chosen existing panel', () => {
    expect(draftToQuestion(draft({ panelMode: 'existing', panelId: '3' }), exam).panel.title).toBe('Contoso');
  });
});

describe('questionToDraft', () => {
  const base = { area_id: 7, stem: 'Q?', explanation: 'Because.', answer_text: '', panel: null };
  const empty = {
    choices: [],
    answers: [],
    blanks: [],
    statements: [],
    columns: [],
    slots: [],
    items: [],
    template: '',
    templateMode: '',
    reuse: false,
  };
  const roundTrip = question =>
    draftToSubmission(questionToDraft({ ...base, ...question, payload: { ...empty, ...question.payload } }));

  it('round-trips multiple choice', () => {
    const payload = {
      choices: [
        { label: 'A', text: 'Yes' },
        { label: 'B', text: 'No' },
      ],
      answers: ['B'],
    };
    expect(roundTrip({ type: 'multiple_choice', payload })).toMatchObject({
      area_id: 7,
      stem: 'Q?',
      explanation: 'Because.',
      payload: { choices: [{ text: 'Yes' }, { text: 'No' }], answers: ['B'] },
    });
  });

  it('round-trips a code template dropdown and treats a template without mode as prose', () => {
    const blanks = [{ id: 'verbName', label: '', options: ['create', 'delete'], answer: 'delete' }];
    expect(
      roundTrip({ type: 'dropdown', payload: { blanks, template: 'az {{verbName}}', templateMode: 'code' } }).payload,
    ).toEqual({ template: 'az {{verbName}}', templateMode: 'code', blanks });
    expect(roundTrip({ type: 'dropdown', payload: { blanks, template: 'az {{verbName}}' } }).payload.templateMode).toBe(
      'prose',
    );
  });

  it('round-trips drag and drop rows even when the source claims a code mode', () => {
    const payload = {
      items: ['A', 'B'],
      slots: [{ id: 'all-products', label: '', answer: 'B', group: '', index: 0 }],
      reuse: true,
      templateMode: 'code',
    };
    expect(roundTrip({ type: 'drag_drop', payload }).payload).toEqual({
      template: '',
      templateMode: '',
      items: ['A', 'B'],
      reuse: true,
      slots: [{ id: 'all-products', label: '', answer: 'B' }],
    });
  });

  it('keeps custom statement columns and the linked panel', () => {
    const payload = { statements: [{ text: 'S', answer: 'Configure' }], columns: ['Configure', 'Not configured'] };
    const body = roundTrip({ type: 'statements', payload, panel: { id: 3, kind: 'case_study', title: 'Contoso' } });
    expect([body.payload, body.panel_id]).toEqual([
      { statements: [{ text: 'S', answer: 'Configure' }], columns: ['Configure', 'Not configured'] },
      '3',
    ]);
  });

  it('round-trips the hotspot answer', () => {
    expect(roundTrip({ type: 'answer_reveal', answer_text: '![x](/media/a.png)' }).answer_text).toBe(
      '![x](/media/a.png)',
    );
  });

  it('tolerates null text fields and a null template', () => {
    const question = {
      type: 'dropdown',
      area_id: null,
      stem: null,
      explanation: null,
      answer_text: null,
      panel: null,
      payload: { template: null, blanks: [{ id: 'b', label: '', options: ['x', 'y'], answer: 'x' }] },
    };
    const result = questionToDraft(question);
    expect([
      result.stem,
      result.explanation,
      result.answerText,
      result.dropdown.template,
      result.dropdown.layout,
    ]).toEqual(['', '', '', '', 'rows']);
  });
});
