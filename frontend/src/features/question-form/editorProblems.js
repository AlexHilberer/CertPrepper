import { pluralize } from '../../shared/lib/format.js';
import { LETTERS } from '../../domain/question/draftConvert.js';

const BLANK_FIELDS = {
  label: ['label', 'label'],
  options: ['options', 'option-0'],
  answer: ['correct option', 'answer-0'],
  id: ['label', 'label'],
};
const SLOT_FIELDS = { label: ['label', 'label'], answer: ['correct item', 'answer'], id: ['label', 'label'] };

const FIXED = {
  area_id: { label: 'Area', id: 'editor-area', section: 1 },
  stem: { label: 'Question text', id: 'editor-stem', section: 1 },
  answer_text: { label: 'Answer', id: 'editor-answer', section: 2 },
  explanation: { label: 'Explanation', id: 'editor-explanation', section: 3 },
  panel_id: { label: 'Case study or scenario', id: 'editor-panel-id', section: 4 },
  new_panel: { label: 'Case study or scenario', id: 'editor-panel-title', section: 4 },
  'new_panel.title': { label: 'Case study or scenario: title', id: 'editor-panel-title', section: 4 },
  'new_panel.markdown': { label: 'Case study or scenario: text', id: 'editor-panel-text', section: 4 },
  'payload.answers': { label: 'Choices: correct answer', id: 'editor-choice-0-correct', section: 2 },
  'payload.choices': { label: 'Choices', id: 'editor-choice-0', section: 2 },
  'payload.blanks': { label: 'Dropdowns', id: 'editor-blank-0-option-0', section: 2 },
  'payload.template': { label: 'Template', id: 'editor-template', section: 2 },
  'payload.items': { label: 'Items', id: 'editor-item-0', section: 2 },
  'payload.slots': { label: 'Targets', id: 'editor-slot-0-answer', section: 2 },
  'payload.statements': { label: 'Statements', id: 'editor-statement-0', section: 2 },
};

function indexed(key) {
  const match = /^payload\.(choices|blanks|slots|statements)\.(\d+)\.(\w+)$/.exec(key);
  if (!match) return null;
  const [, family, position, field] = [...match];
  const index = Number(position);
  const number = index + 1;
  if (family === 'choices') return { label: `Choice ${LETTERS[index]}: text`, id: `editor-choice-${index}` };
  if (family === 'statements') return { label: `Statement ${number}: ${field}`, id: `editor-statement-${index}` };
  const [name, target] = (family === 'blanks' ? BLANK_FIELDS : SLOT_FIELDS)[field] ?? [field, 'label'];
  const noun = family === 'blanks' ? 'Dropdown' : 'Target';
  return {
    label: `${noun} ${number}: ${name}`,
    id: `editor-${family === 'blanks' ? 'blank' : 'slot'}-${index}-${target}`,
  };
}

/**
 * Every error as `{key, label, message, id, section}`: a human name, the DOM id of the field to
 * focus (null if none) and the editor section it lives in (1-4).
 */
export function problemList(errors) {
  return Object.entries(errors)
    .map(([key, message]) => {
      if (key === 'form') return { key, label: message, message: '', id: null, section: null };
      const found = FIXED[key] ?? (indexed(key) && { ...indexed(key), section: 2 });
      return { key, message, label: found?.label ?? key, id: found?.id ?? null, section: found?.section ?? null };
    })
    .sort((a, b) => (a.section ?? 9) - (b.section ?? 9));
}

/** The chip on a section card: problems win, then done, then optional, then required. */
export function sectionStatus({ problemCount, isDone, isOptional }) {
  if (problemCount > 0) return { label: pluralize(problemCount, 'problem'), tone: 'danger' };
  if (isDone) return { label: 'Done', tone: 'success' };
  return isOptional ? { label: 'Optional', tone: 'neutral' } : { label: 'Required', tone: 'primary' };
}

export const problemsIn = (problems, section) => problems.filter(problem => problem.section === section);
