import { boxAfter, outcomeOf } from './leitner.js';

/** What the API sends for a person and an exam: `{ tracking, boxes, marked, tags, stats, totals }`; `tracking` says per mode whether results are kept. */
export const EMPTY_STUDY = {
  tracking: { practice: true, exam: true, cards: true },
  boxes: {},
  marked: [],
  hidden: [],
  tags: {},
  stats: {},
  totals: {},
};

export const tagsOf = (study, number) =>
  Object.keys(study.tags)
    .filter(name => study.tags[name].includes(number))
    .sort((first, second) => first.localeCompare(second));

/** The first `max` tags to show on a card and how many more there are. */
export const visibleTags = (tags, max) => ({ shown: tags.slice(0, max), more: Math.max(0, tags.length - max) });

/** True when the person has never answered the question in any remembered mode (it has no Leitner box yet). */
export const isUnseen = (study, number) => !(study.boxes[String(number)] > 0);

export const isMarked = (study, number) => study.marked.includes(number);

/** A tag as stored: exactly as typed, without the spaces around it. */
export const cleanTag = name => name.trim();

/** The record as the server will have it after `PUT study/tags/`, so the screen can change before the answer. */
export const withHidden = (study, number, hidden) => ({
  ...study,
  hidden: hidden ? [...new Set([...study.hidden, number])] : study.hidden.filter(item => item !== number),
});

export function withTags(study, number, tags, marked) {
  const spelled = [...new Set(tags.map(cleanTag).filter(Boolean))];
  const next = {};
  for (const [name, numbers] of Object.entries(study.tags)) {
    const kept = numbers.filter(item => item !== number);
    if (kept.length > 0) next[name] = kept;
  }
  for (const name of spelled) next[name] = [...new Set([...(next[name] ?? []), number])].sort((a, b) => a - b);
  const others = study.marked.filter(item => item !== number);
  const nextMarked = marked === undefined ? study.marked : marked ? [...others, number].sort((a, b) => a - b) : others;
  return { ...study, tags: next, marked: nextMarked };
}

/** The record after one checked result (`previousBox` replaces the box of an earlier result being corrected). */
export function withResult(study, number, result, previousBox, mode = 'cards') {
  if (!study.tracking?.[mode]) return study;
  const start = previousBox ?? study.boxes[String(number)] ?? 0;
  return { ...study, boxes: { ...study.boxes, [String(number)]: boxAfter(start, outcomeOf(result)) } };
}

/** The exam's tags to offer while typing: not yet on the question, those that start with the text before those that contain it. */
export function suggestTags(all, onQuestion, text, limit = 8) {
  const needle = cleanTag(text).toLowerCase();
  const free = all.filter(name => !onQuestion.includes(name));
  const starts = free.filter(name => name.toLowerCase().startsWith(needle));
  const contains = needle ? free.filter(name => !starts.includes(name) && name.toLowerCase().includes(needle)) : [];
  return [...starts, ...contains].slice(0, limit);
}

/** The tags used in the exam, for the tag picker. */
export const allTags = study => Object.keys(study.tags).sort((first, second) => first.localeCompare(second));
