export const LETTERS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
const COLUMNS = ['Yes', 'No'];

export const newBlank = id => ({ id, label: '', options: ['', ''], answerIndex: null });
export const newSlot = id => ({ id, label: '', answerIndex: null });

/** Every payload field of a question with its empty value. */
export const EMPTY_PAYLOAD = {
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

export function emptyDraft() {
  return {
    type: 'multiple_choice',
    areaId: '',
    stem: '',
    explanation: '',
    answerText: '',
    panelMode: 'none',
    panelId: '',
    newPanel: { kind: 'case_study', title: '', markdown: '' },
    choices: [0, 1, 2, 3].map(() => ({ text: '', isCorrect: false })),
    dropdown: { layout: 'rows', template: '', blanks: [newBlank('blank_1')] },
    dragDrop: { layout: 'rows', template: '', items: ['', ''], slots: [newSlot('target_1')], reuse: false },
    statements: [{ text: '', answer: 'Yes' }],
    statementColumns: COLUMNS,
  };
}

function templateFields({ layout, template }) {
  return layout === 'rows' ? { template: '', templateMode: '' } : { template, templateMode: layout };
}

function draftPayload(draft) {
  switch (draft.type) {
    case 'multiple_choice':
      return {
        choices: draft.choices.map(choice => ({ text: choice.text })),
        answers: draft.choices.flatMap((choice, index) => (choice.isCorrect ? [LETTERS[index]] : [])),
      };
    case 'dropdown':
      return {
        ...templateFields(draft.dropdown),
        blanks: draft.dropdown.blanks.map(({ id, label, options, answerIndex }) => ({
          id,
          label,
          options,
          answer: options[answerIndex] ?? null,
        })),
      };
    case 'drag_drop':
      return {
        ...templateFields(draft.dragDrop),
        items: draft.dragDrop.items,
        reuse: draft.dragDrop.reuse,
        slots: draft.dragDrop.slots.map(({ id, label, answerIndex }) => ({
          id,
          label,
          answer: draft.dragDrop.items[answerIndex] ?? null,
        })),
      };
    case 'statements':
      return { statements: draft.statements, columns: draft.statementColumns };
    default:
      return {};
  }
}

export function draftToSubmission(draft) {
  return {
    type: draft.type,
    area_id: Number(draft.areaId) || null,
    stem: draft.stem,
    explanation: draft.explanation,
    answer_text: draft.type === 'answer_reveal' ? draft.answerText : '',
    payload: draftPayload(draft),
    panel_id: draft.panelMode === 'existing' ? draft.panelId || null : null,
    new_panel: draft.panelMode === 'new' ? draft.newPanel : null,
  };
}

function layoutOf({ template, templateMode }) {
  return template ? templateMode || 'prose' : 'rows';
}

function indexOrNull(list, value) {
  const index = list.indexOf(value);
  return index === -1 ? null : index;
}

/** Turn an API question back into editor state (the inverse of draftToSubmission). */
export function questionToDraft(question) {
  const { payload } = question;
  const draft = {
    ...emptyDraft(),
    type: question.type,
    areaId: question.area_id ? String(question.area_id) : '',
    stem: question.stem ?? '',
    explanation: question.explanation ?? '',
    answerText: question.answer_text ?? '',
    panelMode: question.panel ? 'existing' : 'none',
    panelId: question.panel ? String(question.panel.id) : '',
  };
  if (question.type === 'multiple_choice') {
    draft.choices = payload.choices.map(choice => ({
      text: choice.text,
      isCorrect: payload.answers.includes(choice.label),
    }));
  }
  if (question.type === 'dropdown') {
    draft.dropdown = {
      layout: layoutOf(payload),
      template: payload.template ?? '',
      blanks: payload.blanks.map(({ id, label, options, answer }) => ({
        id,
        label,
        options,
        answerIndex: indexOrNull(options, answer),
      })),
    };
  }
  if (question.type === 'drag_drop') {
    draft.dragDrop = {
      layout: layoutOf(payload),
      template: payload.template ?? '',
      items: payload.items,
      reuse: payload.reuse,
      slots: payload.slots.map(({ id, label, answer }) => ({
        id,
        label,
        answerIndex: indexOrNull(payload.items, answer),
      })),
    };
  }
  if (question.type === 'statements') {
    draft.statements = payload.statements.map(({ text, answer }) => ({ text, answer }));
    draft.statementColumns = payload.columns?.length ? payload.columns : COLUMNS;
  }
  return draft;
}

/** Build the same question shape the API returns, so QuestionCard can render a live preview. */
export function draftToQuestion(draft, exam) {
  const payload = { ...EMPTY_PAYLOAD, ...draftPayload(draft) };
  payload.choices = payload.choices.map((choice, index) => ({ label: LETTERS[index], text: choice.text }));
  payload.slots = payload.slots.map((slot, index) => ({ ...slot, group: '', index }));
  const existingPanel = exam?.panels.find(panel => String(panel.id) === String(draft.panelId));
  return {
    number: 'preview',
    type: draft.type,
    status: 'Unverified',
    area: exam?.areas.find(area => String(area.id) === String(draft.areaId))?.name ?? null,
    stem: draft.stem,
    explanation: draft.explanation,
    answer_text: draft.type === 'answer_reveal' ? draft.answerText : '',
    payload,
    flags: {},
    panel:
      draft.panelMode === 'new'
        ? { ...draft.newPanel, html: '' }
        : draft.panelMode === 'existing' && existingPanel
          ? { ...existingPanel, html: '', markdown: '' }
          : null,
  };
}
