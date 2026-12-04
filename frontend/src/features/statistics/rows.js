import { pageCountOf } from '../../shared/lib/pagination.js';
import { memoryGroupOf } from '../../domain/study/leitner.js';
import { MODES, countsOf } from './summary.js';

export const PAGE_SIZE = 25;

/** How well a question is known (the Leitner box groups), as filter choices. */
export const STAGE_FILTERS = [
  { value: 'poor', label: 'Poor' },
  { value: 'medium', label: 'Medium' },
  { value: 'good', label: 'Good' },
];

export const NO_FILTER = { marked: false, stages: [], tags: [] };

const PREVIEW_LENGTH = 120;

/** The first line of a markdown stem as plain text, cut to a short preview. */
export function stemPreview(stem) {
  const plain = (stem ?? '')
    .split('\n')
    .map(plainLine)
    .find(text => text !== '');
  if (!plain) return '';
  return plain.length > PREVIEW_LENGTH ? `${plain.slice(0, PREVIEW_LENGTH - 1).trimEnd()}…` : plain;
}

const plainLine = line =>
  line
    .replace(/!\[[^\]]*\]\([^)]*\)/g, '')
    .replace(/\[([^\]]*)\]\([^)]*\)/g, '$1')
    .replace(/<[^>]+>/g, '')
    .replace(/^\s*(#{1,6}|>|[-*+]|\d+[.)])\s+/, '')
    .replace(/[`*_]/g, '')
    .replace(/\s+/g, ' ')
    .trim();

/** One row per question that has any trace in the record (results, a box, a tag or a mark). */
export function buildRows(questions, study) {
  const rows = [];
  for (const question of questions) {
    const key = String(question.number);
    const stats = study.stats[key];
    const box = study.boxes[key] ?? 0;
    const tags = Object.keys(study.tags)
      .filter(name => study.tags[name].includes(question.number))
      .sort((first, second) => first.localeCompare(second));
    const marked = study.marked.includes(question.number);
    if (!stats && box === 0 && !marked && tags.length === 0) continue;
    rows.push({
      number: question.number,
      preview: stemPreview(question.stem),
      area: question.area || '',
      cells: Object.fromEntries(MODES.map(({ value }) => [value, countsOf(stats, value)])),
      hasResults: Boolean(stats),
      box,
      group: memoryGroupOf(box),
      tags,
      marked,
    });
  }
  return rows;
}

const sum = (row, index) => MODES.reduce((total, { value }) => total + row.cells[value][index], 0);

/** Weakest first: most wrong answers over all modes, then most partial, then the lowest box. */
export const sortWeakestFirst = rows =>
  [...rows].sort((a, b) => sum(b, 2) - sum(a, 2) || sum(b, 1) - sum(a, 1) || a.box - b.box || a.number - b.number);

/** Rows that are marked (if asked), in any chosen stage and with any chosen tag; a group with nothing chosen lets every row through. */
export function filterRows(rows, { marked, stages, tags }) {
  return rows.filter(
    row =>
      (!marked || row.marked) &&
      (stages.length === 0 || stages.includes(row.group)) &&
      (tags.length === 0 || row.tags.some(tag => tags.includes(tag))),
  );
}

export const pageCount = (count, size = PAGE_SIZE) => pageCountOf(count, size);

export const pageOf = (rows, page, size = PAGE_SIZE) => rows.slice((page - 1) * size, page * size);

/** The practice page that shows one question alone, including one the person hid. */
export const viewUrl = (examUrl, number) => `${examUrl}/questions?question=${number}&verified=0`;
