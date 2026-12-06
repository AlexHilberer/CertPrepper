const POSITIONAL = /\b(all|none|both|neither)\b.{0,12}\b(above|these|them)\b|\b(a|b|c|d|e)\s+(and|or)\s+(a|b|c|d|e)\b/i;

function hash(text) {
  let value = 2166136261;
  for (const char of text) value = Math.imul(value ^ char.charCodeAt(0), 16777619);
  return value >>> 0;
}

function randomGenerator(seed) {
  let state = hash(String(seed)) || 1;
  return () => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return state / 4294967296;
  };
}

function shuffled(items, random) {
  const copy = [...items];
  for (let index = copy.length - 1; index > 0; index -= 1) {
    const other = Math.floor(random() * (index + 1));
    [copy[index], copy[other]] = [copy[other], copy[index]];
  }
  return copy;
}

function shuffleChoices(payload, random) {
  if (payload.choices.some(choice => POSITIONAL.test(choice.text))) return { payload, labels: null };
  const order = shuffled(payload.choices, random);
  const relabelled = new Map(order.map((choice, index) => [choice.label, String.fromCharCode(65 + index)]));
  return {
    payload: {
      ...payload,
      choices: order.map(choice => ({ ...choice, label: relabelled.get(choice.label) })),
      answers: payload.answers.map(label => relabelled.get(label)),
    },
    labels: Object.fromEntries(order.map((choice, index) => [String.fromCharCode(65 + index), choice.label])),
  };
}

/**
 * The question with its answer options in a random but repeatable order (by seed and question),
 * where order carries no meaning.
 * `mixMap` says which original option each shown one is: `labels` (shown letter to original letter)
 * and `statements` (shown row to original row).
 */
export function shuffleQuestion(question, seed) {
  const random = randomGenerator(`${seed}:${question.id}`);
  const payload = question.payload;
  if (question.type === 'multiple_choice') {
    const { payload: mixed, labels } = shuffleChoices(payload, random);
    return { ...question, payload: mixed, mixMap: { labels } };
  }
  if (question.type === 'dropdown') {
    // Code keeps its authored order; the blanks of a template sit at fixed places in the text.
    if (payload.templateMode === 'code') return question;
    const blanks = payload.blanks.map(blank => ({ ...blank, options: shuffled(blank.options, random) }));
    return { ...question, payload: { ...payload, blanks: payload.template ? blanks : shuffled(blanks, random) } };
  }
  if (question.type === 'drag_drop')
    return { ...question, payload: { ...payload, items: shuffled(payload.items, random) } };
  if (question.type === 'statements') {
    const order = shuffled(
      payload.statements.map((_, index) => index),
      random,
    );
    return {
      ...question,
      payload: { ...payload, statements: order.map(index => payload.statements[index]) },
      mixMap: { statements: order },
    };
  }
  return question;
}

const invert = map => Object.fromEntries(Object.entries(map).map(([shown, original]) => [original, shown]));

function remap(question, response, direction) {
  const { labels, statements } = question.mixMap ?? {};
  if (labels) {
    const map = direction === 'store' ? labels : invert(labels);
    return response.map(label => map[label] ?? label);
  }
  if (statements) {
    const toOriginal = Object.fromEntries(statements.map((original, shown) => [shown, original]));
    const map = direction === 'store' ? toOriginal : invert(toOriginal);
    return Object.fromEntries(Object.entries(response).map(([key, value]) => [map[key] ?? key, value]));
  }
  return response;
}

/**
 * An answer given to a mixed question, in the order of the original question (what is saved).
 * Dropdown and drag and drop answers hold the chosen text, so they are the same either way.
 */
export const toStoredResponse = (question, response) =>
  response == null ? response : remap(question, response, 'store');

/** A saved answer in the order the mixed question shows its options. */
export const fromStoredResponse = (question, stored) => (stored == null ? stored : remap(question, stored, 'show'));

/** A new seed for a shuffle: whole digits, as the practice URL carries it. */
export const newSeed = () => String(Math.floor(Math.random() * 1e9));
