import { describe, expect, it } from 'vitest';
import { emptyDraft } from '../../domain/question/draftConvert.js';
import { validateDraft } from './draftValidate.js';
import { draft } from '../../testing/draft.js';

describe('validateDraft', () => {
  it('requires area, stem and a correct choice', () => {
    const errors = validateDraft({ ...emptyDraft() });
    expect(errors.area_id && errors.stem && errors['payload.answers'] && errors['payload.choices.0.text']).toBeTruthy();
  });

  it('accepts a complete multiple choice question', () => {
    const choices = [
      { text: 'Yes', isCorrect: true },
      { text: 'No', isCorrect: false },
    ];
    expect(validateDraft(draft({ choices }))).toEqual({});
  });

  it('checks dropdown templates against their blanks', () => {
    const dropdown = {
      layout: 'code',
      template: 'az {{blank_2}}',
      blanks: [{ id: 'blank_1', label: '', options: ['a', 'b'], answerIndex: 0 }],
    };
    expect(Object.keys(validateDraft(draft({ type: 'dropdown', dropdown })))).toEqual(['payload.template']);
  });

  it('flags reused drag and drop items unless reuse is allowed', () => {
    const slots = [
      { id: 'target_1', label: 'A', answerIndex: 0 },
      { id: 'target_2', label: 'B', answerIndex: 0 },
    ];
    const dragDrop = { layout: 'rows', template: '', items: ['x', 'y'], slots, reuse: false };
    expect(Object.keys(validateDraft(draft({ type: 'drag_drop', dragDrop })))).toEqual(['payload.slots']);
    expect(validateDraft(draft({ type: 'drag_drop', dragDrop: { ...dragDrop, reuse: true } }))).toEqual({});
  });

  it('requires the new panel content and the hotspot answer', () => {
    const errors = validateDraft(draft({ type: 'answer_reveal', panelMode: 'new' }));
    expect(Object.keys(errors).sort()).toEqual(['answer_text', 'new_panel.markdown', 'new_panel.title']);
  });
});
